# -*- coding: utf-8 -*-
"""
化学实体统一查询 / 搜索 / 别名管理

    GET /api/chemicals/search?q=乙醇     搜索 name_zh/name_en/name/aliases/formula/code/smiles/cas
    GET /api/chemicals/<mid>             单个实体（注入 display_name / aliases 列表）
    PUT /api/chemicals/<mid>/names       更新 name_zh / name_en / name / aliases

API 返回内部 id/code 供关联使用；UI 默认只应显示 display_name。
在 app.py 末尾导入本模块以完成路由注册。
"""
import json

from flask import g, request

from app import app, ok, fail
from backend.core.db import get_db, now_str
from backend.domain.display import inject_display, inject_display_list, parse_aliases

_ENTITY_COLS = ('id, code, name, name_zh, name_en, aliases, formula, smiles, cas,'
                ' mol_weight, category, status')


def _fetch_entity(conn, mid):
    r = conn.execute('SELECT %s FROM molecules WHERE id=?' % _ENTITY_COLS, (mid,)).fetchone()
    return dict(r) if r else None


@app.get('/api/chemicals/search')
def chemicals_search():
    q = (request.args.get('q') or '').strip()
    category = (request.args.get('category') or '').strip()
    has_property = (request.args.get('has_property') or '').strip()
    prop_key = (request.args.get('prop_key') or '').strip()
    prop_min = (request.args.get('prop_min') or '').strip()
    prop_max = (request.args.get('prop_max') or '').strip()
    sort = (request.args.get('sort') or '').strip()  # mol_weight_asc/mol_weight_desc/newest
    if not q and not category and not has_property and not (prop_key and (prop_min or prop_max)):
        return ok({'items': [], 'total': 0})
    page = max(1, int(request.args.get('page', 1)))
    size = min(50, max(1, int(request.args.get('page_size', 20))))
    like = '%%%s%%' % q.replace('%', '').replace('_', '')
    conn = get_db(g.project_id)
    try:
        where, args = [], []
        if q:
            where.append('(name_zh LIKE ? OR name_en LIKE ? OR name LIKE ? OR aliases LIKE ?'
                         ' OR formula LIKE ? OR code LIKE ? OR smiles LIKE ? OR cas LIKE ?)')
            args += [like] * 8
        if category:
            where.append('category=?')
            args.append(category)
        if has_property:
            where.append('EXISTS(SELECT 1 FROM properties p WHERE p.molecule_id=molecules.id'
                         ' AND p.prop_key=?)')
            args.append(has_property)
        if prop_key and (prop_min or prop_max):
            cond = 'EXISTS(SELECT 1 FROM properties p WHERE p.molecule_id=molecules.id' \
                   ' AND p.prop_key=? AND CAST(p.prop_value AS REAL)'
            args.append(prop_key)
            if prop_min:
                cond += '>=?'
                args.append(float(prop_min))
            if prop_max:
                cond += '<=?'
                args.append(float(prop_max))
            where.append(cond + ')')
        wsql = ' AND '.join(where)
        # 精确命中（中文名/英文名/常用名/编号）排最前
        order = 'CASE WHEN name_zh=? OR name_en=? OR name=? OR code=? THEN 0 ELSE 1 END, id'
        order_args = (q, q, q, q)
        if sort == 'mol_weight_asc':
            order, order_args = 'mol_weight IS NULL, mol_weight, id', ()
        elif sort == 'mol_weight_desc':
            order, order_args = 'mol_weight IS NULL, mol_weight DESC, id', ()
        elif sort == 'newest':
            order, order_args = 'id DESC', ()
        total = conn.execute(
            'SELECT COUNT(*) c FROM molecules WHERE ' + wsql, args).fetchone()['c']
        rows = [dict(r) for r in conn.execute(
            'SELECT %s FROM molecules WHERE %s ORDER BY %s LIMIT ? OFFSET ?'
            % (_ENTITY_COLS, wsql, order),
            args + list(order_args) + [size, (page - 1) * size]).fetchall()]
        categories = [r['category'] for r in conn.execute(
            "SELECT DISTINCT category FROM molecules WHERE category IS NOT NULL"
            " AND category<>'' ORDER BY category").fetchall()]
    finally:
        conn.close()
    inject_display_list(rows)
    return ok({'items': rows, 'total': total, 'page': page, 'page_size': size,
               'categories': categories})


@app.get('/api/chemicals/<int:mid>')
def chemicals_get(mid):
    conn = get_db(g.project_id)
    try:
        row = _fetch_entity(conn, mid)
    finally:
        conn.close()
    if not row:
        return fail('化学实体不存在', 404)
    return ok(inject_display(row))


@app.put('/api/chemicals/<int:mid>/names')
def chemicals_update_names(mid):
    """更新中文名/英文名/常用名/别名。aliases 接受数组或逗号分隔字符串。"""
    body = request.json or {}
    conn = get_db(g.project_id)
    try:
        if not _fetch_entity(conn, mid):
            return _close_fail(conn)
        fields, args = [], []
        for key in ('name_zh', 'name_en', 'name'):
            if key in body:
                fields.append('%s=?' % key)
                args.append((body.get(key) or '').strip())
        if 'aliases' in body:
            fields.append('aliases=?')
            args.append(json.dumps(parse_aliases(body.get('aliases')), ensure_ascii=False))
        if not fields:
            conn.close()
            return fail('没有需要更新的字段')
        fields.append('updated_at=?')
        args.append(now_str())
        args.append(mid)
        conn.execute('UPDATE molecules SET %s WHERE id=?' % ', '.join(fields), args)
        conn.commit()
        row = _fetch_entity(conn, mid)
    finally:
        conn.close()
    return ok(inject_display(row))


def _close_fail(conn):
    conn.close()
    return fail('化学实体不存在', 404)

# -*- coding: utf-8 -*-
"""
反应查询路由（方案 B，从 app.py 拆出）

    GET /api/reactions                      列表（year/yield_min 筛选 + 分页）
    GET /api/reactions/<rid>                详情（links 分组的参与物 + 模板 + 来源 + 方程式结构）
    GET /api/molecules/<mid>/reactions      某分子参与的反应（带角色）
"""
import json
import sqlite3

from flask import g, request

from app import app, ok, fail, rows_to_list
from backend.core.db import get_db
from backend.domain.display import inject_display
from backend.domain.chem_equation import build_equation_struct


@app.get('/api/reactions')
def list_reactions():
    """反应列表，支持分页和筛选（方案 B）。"""
    conn = get_db(g.project_id)
    page = max(1, int(request.args.get('page', 1)))
    size = min(100, max(1, int(request.args.get('size', 20))))
    year_from = request.args.get('year_from', type=int)
    year_to = request.args.get('year_to', type=int)
    yield_min = request.args.get('yield_min', type=float)

    where, args = [], []
    if year_from:
        where.append('year >= ?'); args.append(year_from)
    if year_to:
        where.append('year <= ?'); args.append(year_to)
    if yield_min is not None:
        where.append('yield_value >= ?'); args.append(yield_min)
    sql_where = ('WHERE ' + ' AND '.join(where)) if where else ''

    try:
        total = conn.execute('SELECT COUNT(*) c FROM reactions ' + sql_where, args).fetchone()['c']
        rows = rows_to_list(conn.execute(
            'SELECT * FROM reactions ' + sql_where + ' ORDER BY year DESC, id DESC LIMIT ? OFFSET ?',
            args + [size, (page - 1) * size]))
    except sqlite3.OperationalError:
        total, rows = 0, []  # 库尚未执行方案 B 迁移
    conn.close()
    return ok({'items': rows, 'total': total, 'page': page, 'size': size})


@app.get('/api/reactions/<int:rid>')
def get_reaction(rid):
    """返回反应详情 + 关联的分子/模板/来源（方案 B）。"""
    conn = get_db(g.project_id)
    try:
        rxn = conn.execute('SELECT * FROM reactions WHERE id=?', (rid,)).fetchone()
    except sqlite3.OperationalError:
        conn.close()
        return fail('反应不存在', 404)
    if not rxn:
        conn.close()
        return fail('反应不存在', 404)
    rxn = dict(rxn)

    # 关联的分子，按 link_type_id 分组；props_json.coefficient 携带化学计量系数
    links = rows_to_list(conn.execute("""
        SELECT l.link_type_id AS role, l.props_json, m.id, m.code, m.name, m.name_zh, m.name_en,
               m.formula, m.smiles, m.category
        FROM links l
        JOIN molecules m ON m.id = l.to_id
        WHERE l.from_kind='reaction' AND l.from_id=? AND l.to_kind='molecule'
    """, (rid,)))
    by_role = {}
    for l in links:
        try:
            l['coefficient'] = (json.loads(l['props_json']) if l['props_json'] else {}).get('coefficient', 1)
        except Exception:
            l['coefficient'] = 1
        l.pop('props_json', None)
        inject_display(l)
        by_role.setdefault(l['role'], []).append(l)

    # 模板
    tpl = conn.execute("""
        SELECT t.* FROM links l JOIN templates t ON t.id = l.to_id
        WHERE l.from_kind='reaction' AND l.from_id=? AND l.to_kind='template'
    """, (rid,)).fetchone()

    # 来源
    src = conn.execute("""
        SELECT s.* FROM links l JOIN sources s ON s.id = l.to_id
        WHERE l.from_kind='reaction' AND l.from_id=? AND l.to_kind='source'
    """, (rid,)).fetchone()

    conn.close()
    rxn['molecules'] = by_role
    rxn['template'] = dict(tpl) if tpl else None
    rxn['source'] = dict(src) if src else None
    # 结构化方程式（参与物事实来源是 links；此处仅组装显示结构）
    conn2 = get_db(g.project_id)
    try:
        rxn['equation_struct'] = build_equation_struct(conn2, rxn)
    finally:
        conn2.close()
    if not rxn.get('original_equation'):
        rxn['original_equation'] = rxn.get('original_rxn') or ''
    return ok(rxn)


@app.get('/api/molecules/<int:mid>/reactions')
def molecule_reactions(mid):
    """查询某个分子参与的所有反应，附带该分子在反应中的角色（方案 B）。"""
    conn = get_db(g.project_id)
    try:
        rows = rows_to_list(conn.execute("""
            SELECT r.id, r.reaction_hash, r.original_rxn, r.canonical_rxn,
                   r.yield_value, r.year, r.confidence,
                   l.link_type_id AS role
            FROM reactions r
            JOIN links l ON l.from_kind='reaction' AND l.from_id=r.id
                        AND l.to_kind='molecule' AND l.to_id=?
            ORDER BY r.year DESC, r.id DESC
        """, (mid,)))
    except sqlite3.OperationalError:
        rows = []  # 库尚未执行方案 B 迁移
    conn.close()
    return ok(rows)

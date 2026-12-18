# -*- coding: utf-8 -*-
"""
分子 CRUD / 标签 / 分类路由（从 app.py 拆出）

    GET    /api/molecules                列表（q/tag/category/status + 分页排序）
    POST   /api/molecules                新建
    GET    /api/molecules/<mid>          详情（含属性/实验/关系，注入 display_name）
    PUT    /api/molecules/<mid>          更新
    DELETE /api/molecules/<mid>          删除
    POST   /api/molecules/<mid>/duplicate 复制（连属性/标签一起）
    GET    /api/tags                     标签列表
    GET    /api/categories               分类列表
"""
import json
import math
import sqlite3

from flask import g, request

import ontology as ONT
from app import app, ok, fail, rows_to_list, now_str, log_activity, next_code
from backend.core.db import get_db, ID_TO_REL_TYPE
from backend.domain.display import display_name, inject_display, inject_display_list, parse_aliases

MOL_FIELDS = ['code', 'name', 'name_zh', 'name_en', 'iupac_name', 'formula', 'smiles',
              'inchi', 'cas', 'mol_weight', 'category', 'description', 'status', 'owner']


def _attach_tag(conn, molecule_id, tag_name):
    tag_name = (tag_name or '').strip()
    if not tag_name:
        return
    row = conn.execute('SELECT id FROM tags WHERE name=?', (tag_name,)).fetchone()
    if row:
        tid = row['id']
    else:
        tid = conn.execute('INSERT INTO tags(name) VALUES(?)', (tag_name,)).lastrowid
    conn.execute('INSERT OR IGNORE INTO molecule_tags(molecule_id, tag_id) VALUES(?,?)', (molecule_id, tid))


@app.get('/api/molecules')
def list_molecules():
    conn = get_db(g.project_id)
    q = (request.args.get('q') or '').strip()
    tag = (request.args.get('tag') or '').strip()
    category = (request.args.get('category') or '').strip()
    status = (request.args.get('status') or '').strip()
    page = max(1, int(request.args.get('page', 1)))
    size = min(500, max(1, int(request.args.get('size', 50))))
    sort = request.args.get('sort', 'updated_at')
    order = 'DESC' if request.args.get('order', 'desc') == 'desc' else 'ASC'
    if sort not in ('updated_at', 'created_at', 'name', 'code', 'mol_weight'):
        sort = 'updated_at'

    where, args = [], []
    if q:
        where.append('(m.name LIKE ? OR m.name_zh LIKE ? OR m.name_en LIKE ? OR m.aliases LIKE ?'
                     ' OR m.code LIKE ? OR m.formula LIKE ? OR m.smiles LIKE ?'
                     ' OR m.cas LIKE ? OR m.category LIKE ? OR EXISTS('
                     '  SELECT 1 FROM properties p WHERE p.molecule_id=m.id AND p.prop_value LIKE ?))')
        args += ['%%%s%%' % q] * 10
    if tag:
        where.append('EXISTS(SELECT 1 FROM molecule_tags mt JOIN tags t ON t.id=mt.tag_id'
                     ' WHERE mt.molecule_id=m.id AND t.name=?)')
        args.append(tag)
    if category:
        where.append('m.category=?')
        args.append(category)
    if status:
        where.append('m.status=?')
        args.append(status)

    sql_where = ('WHERE ' + ' AND '.join(where)) if where else ''
    total = conn.execute('SELECT COUNT(*) c FROM molecules m ' + sql_where, args).fetchone()['c']
    rows = rows_to_list(conn.execute(
        'SELECT m.*, '
        ' (SELECT COUNT(*) FROM properties  p WHERE p.molecule_id=m.id) prop_count,'
        ' (SELECT COUNT(*) FROM experiments e WHERE e.molecule_id=m.id) exp_count '
        'FROM molecules m ' + sql_where +
        ' ORDER BY m.%s %s LIMIT ? OFFSET ?' % (sort, order),
        args + [size, (page - 1) * size]))

    ids = [r['id'] for r in rows]
    tags_map = {}
    if ids:
        marks = ','.join('?' * len(ids))
        for t in conn.execute(
                'SELECT mt.molecule_id mid, t.name FROM molecule_tags mt JOIN tags t ON t.id=mt.tag_id '
                'WHERE mt.molecule_id IN (%s)' % marks, ids):
            tags_map.setdefault(t['mid'], []).append(t['name'])
    for r in rows:
        r['tags'] = tags_map.get(r['id'], [])
    inject_display_list(rows)
    conn.close()
    return ok({'items': rows, 'total': total, 'page': page, 'size': size,
               'pages': max(1, math.ceil(total / size))})


@app.post('/api/molecules')
def create_molecule():
    body = request.json or {}
    # name 必填；未给时依次回落 name_zh / name_en，保证常用名不空
    name = (body.get('name') or body.get('name_zh') or body.get('name_en') or '').strip()
    if not name:
        return fail('分子名称不能为空', 400)
    conn = get_db(g.project_id)
    code = (body.get('code') or '').strip() or next_code(conn, 'MOL', 'molecules')
    ts = now_str()
    try:
        cur = conn.execute(
            'INSERT INTO molecules(code,name,name_zh,name_en,aliases,iupac_name,formula,smiles,inchi,cas,mol_weight,'
            ' category,description,status,owner,created_at,updated_at)'
            ' VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (code, name, (body.get('name_zh') or '').strip(), (body.get('name_en') or '').strip(),
             json.dumps(parse_aliases(body.get('aliases')), ensure_ascii=False),
             body.get('iupac_name') or '', body.get('formula') or '',
             body.get('smiles') or '', body.get('inchi') or '', body.get('cas') or '',
             body.get('mol_weight') or None, (body.get('category') or '未分类').strip(),
             body.get('description') or '', body.get('status') or 'active',
             body.get('owner') or '', ts, ts))
        conn.commit()
        mid = cur.lastrowid
        for t in body.get('tags') or []:
            _attach_tag(conn, mid, t)
        conn.commit()
        log_activity(conn, 'create', 'molecule', mid, '新增分子 %s (%s)' % (name, code))
        conn.commit()
    except sqlite3.IntegrityError as e:
        return fail('编号 %s 已存在' % code if 'code' in str(e) else '数据库约束冲突')
    finally:
        conn.close()
    return ok({'id': mid, 'code': code})


@app.get('/api/molecules/<int:mid>')
def get_molecule(mid):
    conn = get_db(g.project_id)
    row = conn.execute('SELECT * FROM molecules WHERE id=?', (mid,)).fetchone()
    if not row:
        conn.close()
        return fail('分子不存在', 404)
    mol = dict(row)
    mol['tags'] = [r['name'] for r in conn.execute(
        'SELECT t.name FROM molecule_tags mt JOIN tags t ON t.id=mt.tag_id WHERE mt.molecule_id=?', (mid,))]
    mol['properties'] = rows_to_list(conn.execute(
        'SELECT * FROM properties WHERE molecule_id=? ORDER BY group_name, sort_order, id', (mid,)))
    mol['experiments'] = rows_to_list(conn.execute(
        'SELECT * FROM experiments WHERE molecule_id=? ORDER BY id DESC', (mid,)))
    mol['relations'] = rows_to_list(conn.execute(
        'SELECT l.id, l.link_type_id, l.props_json, l.remark, m.id other_id, m.name other_name, m.code other_code,'
        ' m.name_zh other_name_zh, m.name_en other_name_en, m.formula other_formula'
        ' FROM links l JOIN molecules m ON m.id = (CASE WHEN l.from_id=? THEN l.to_id ELSE l.from_id END)'
        " WHERE (l.from_id=? OR l.to_id=?) AND l.from_kind='molecule' AND l.to_kind='molecule'",
        (mid, mid, mid)))
    # rel_type 保留为 link_type_id 的中文别名，老客户端不破
    for rel in mol['relations']:
        rel['rel_type'] = ID_TO_REL_TYPE.get(rel['link_type_id'], rel['link_type_id'])
        rel['other_display'] = display_name({
            'name_zh': rel.pop('other_name_zh'), 'name': rel['other_name'],
            'name_en': rel.pop('other_name_en'), 'formula': rel.pop('other_formula'),
            'code': rel['other_code']})
        try:
            rel['props'] = json.loads(rel['props_json']) if rel['props_json'] else {}
        except Exception:
            rel['props'] = {}
        rel.pop('props_json', None)
    conn.close()
    return ok(inject_display(mol))


@app.put('/api/molecules/<int:mid>')
def update_molecule(mid):
    body = request.json or {}
    conn = get_db(g.project_id)
    if not conn.execute('SELECT 1 FROM molecules WHERE id=?', (mid,)).fetchone():
        conn.close()
        return fail('分子不存在', 404)
    sets, args = [], []
    for f in MOL_FIELDS:
        if f in body:
            v = body[f]
            if f == 'mol_weight':
                v = None if v in ('', None) else v
            sets.append('%s=?' % f)
            args.append(v)
    if 'aliases' in body:
        sets.append('aliases=?')
        args.append(json.dumps(parse_aliases(body.get('aliases')), ensure_ascii=False))
    if sets:
        args.append(now_str())
        conn.execute('UPDATE molecules SET %s, updated_at=? WHERE id=?' % ','.join(sets), args + [mid])
    if 'tags' in body:
        conn.execute('DELETE FROM molecule_tags WHERE molecule_id=?', (mid,))
        for t in body['tags'] or []:
            _attach_tag(conn, mid, t)
    conn.commit()
    log_activity(conn, 'update', 'molecule', mid, '更新分子 #%d' % mid)
    conn.commit()
    conn.close()
    return ok(True)


@app.delete('/api/molecules/<int:mid>')
def delete_molecule(mid):
    conn = get_db(g.project_id)
    row = conn.execute('SELECT name FROM molecules WHERE id=?', (mid,)).fetchone()
    if not row:
        conn.close()
        return fail('分子不存在', 404)
    conn.execute('DELETE FROM molecules WHERE id=?', (mid,))
    conn.execute("DELETE FROM links WHERE (from_kind='molecule' AND from_id=?) OR (to_kind='molecule' AND to_id=?)", (mid, mid))
    # 清理无引用的标签
    conn.execute('DELETE FROM tags WHERE id NOT IN (SELECT tag_id FROM molecule_tags)')
    conn.commit()
    log_activity(conn, 'delete', 'molecule', mid, '删除分子 %s' % row['name'])
    conn.commit()
    conn.close()
    return ok(True)


@app.post('/api/molecules/<int:mid>/duplicate')
def duplicate_molecule(mid):
    conn = get_db(g.project_id)
    row = conn.execute('SELECT * FROM molecules WHERE id=?', (mid,)).fetchone()
    if not row:
        conn.close()
        return fail('分子不存在', 404)
    src = dict(row)
    ts = now_str()
    cur = conn.execute(
        'INSERT INTO molecules(code,name,iupac_name,formula,smiles,inchi,cas,mol_weight,'
        ' category,description,status,owner,created_at,updated_at)'
        ' VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
        (next_code(conn, 'MOL', 'molecules'), src['name'] + ' (副本)', src['iupac_name'],
         src['formula'], src['smiles'], src['inchi'], src['cas'], src['mol_weight'],
         src['category'], src['description'], src['status'], src['owner'], ts, ts))
    new_id = cur.lastrowid
    for p in conn.execute('SELECT * FROM properties WHERE molecule_id=?', (mid,)):
        conn.execute('INSERT INTO properties(molecule_id,prop_key,prop_value,group_name,data_type,unit,source,remark,sort_order,created_at,updated_at)'
                     ' VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                     (new_id, p['prop_key'], p['prop_value'], p['group_name'], p['data_type'],
                      p['unit'], p['source'], p['remark'], p['sort_order'], ts, ts))
    for t in conn.execute('SELECT tag_id FROM molecule_tags WHERE molecule_id=?', (mid,)):
        conn.execute('INSERT OR IGNORE INTO molecule_tags(molecule_id, tag_id) VALUES(?,?)', (new_id, t['tag_id']))
    conn.commit()
    conn.close()
    return ok({'id': new_id})

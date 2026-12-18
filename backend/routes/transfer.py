# -*- coding: utf-8 -*-
"""
JSON / CSV 导入导出路由（从 app.py 拆出）

    GET  /api/export          导出 JSON（可选 molecule_id 只导单个）
    POST /api/import          导入 JSON；mode=merge(按 code/name 去重更新) | append(全部新增)
    POST /api/import/csv      粘贴 CSV 文本批量建分子：name,formula,smiles,cas,category
"""
import csv
import io
import json

from flask import g, request, Response

from app import app, ok, fail, rows_to_list, now_str, log_activity, next_code
from backend.core.db import get_db
from backend.routes.molecules import _attach_tag


@app.get('/api/export')
def export_all():
    export_id = request.args.get('molecule_id', type=int)
    conn = get_db(g.project_id)
    where = ' WHERE id=?' if export_id else ''
    args = (export_id,) if export_id else ()
    mols = rows_to_list(conn.execute(
        'SELECT * FROM molecules' + where, args))
    for m in mols:
        m['tags'] = [r['name'] for r in conn.execute(
            'SELECT t.name FROM molecule_tags mt JOIN tags t ON t.id=mt.tag_id WHERE mt.molecule_id=?', (m['id'],))]
        m['properties'] = rows_to_list(conn.execute(
            'SELECT * FROM properties WHERE molecule_id=?', (m['id'],)))
        m['experiments'] = rows_to_list(conn.execute(
            'SELECT * FROM experiments WHERE molecule_id=?', (m['id'],)))
    relations = rows_to_list(conn.execute(
        "SELECT id,from_id,to_id,link_type_id AS rel_type,remark,created_at FROM links WHERE from_kind='molecule' AND to_kind='molecule'" + (' AND (from_id=? OR to_id=?)' if export_id else ''),
        (export_id, export_id) if export_id else ()))
    defs = rows_to_list(conn.execute('SELECT * FROM property_defs'))
    from backend.domain.snapshots import export_snapshot
    tables=export_snapshot(conn) if not export_id else None
    conn.close()
    payload = {
        'format': 'chem-ontology',
        'version': 2,
        'exported_at': now_str(),
        'molecules': mols,
        'relations': relations,
        'property_defs': defs,
    }
    if tables is not None:
        payload.update(snapshot_format='chem-ontology-3',tables=tables)
    resp = Response(json.dumps(payload, ensure_ascii=False, indent=2), mimetype='application/json')
    resp.headers['Content-Disposition'] = 'attachment; filename=chem_ontology_export.json'
    return resp


@app.post('/api/import')
def import_all():
    """导入 JSON；mode=merge(按 code/name 去重更新) | append(全部新增)"""
    body = request.json or {}
    mode = body.get('mode', 'merge')
    mols = body.get('molecules') or []
    conn = get_db(g.project_id)
    if body.get('snapshot_format')=='chem-ontology-3':
        from backend.domain.snapshots import restore_snapshot
        try: return ok(restore_snapshot(conn,body.get('tables') or {}))
        except ValueError as exc: return fail(str(exc),422)
        finally: conn.close()
    ts = now_str()
    created = updated = 0
    for m in mols:
        key_code = (m.get('code') or '').strip()
        name = (m.get('name') or '').strip()
        row = None
        if mode == 'merge':
            if key_code:
                row = conn.execute('SELECT id FROM molecules WHERE code=?', (key_code,)).fetchone()
            if not row and name:
                row = conn.execute('SELECT id FROM molecules WHERE name=?', (name,)).fetchone()
        if row:
            mid = row['id']
            conn.execute('UPDATE molecules SET name=?, iupac_name=?, formula=?, smiles=?, inchi=?, cas=?,'
                         ' mol_weight=?, category=?, description=?, updated_at=? WHERE id=?',
                         (name, m.get('iupac_name') or '', m.get('formula') or '', m.get('smiles') or '',
                          m.get('inchi') or '', m.get('cas') or '', m.get('mol_weight'),
                          m.get('category') or '未分类', m.get('description') or '', ts, mid))
            updated += 1
        else:
            cur = conn.execute(
                'INSERT INTO molecules(code,name,iupac_name,formula,smiles,inchi,cas,mol_weight,category,description,status,owner,created_at,updated_at)'
                ' VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (key_code or next_code(conn, 'MOL', 'molecules'), name, m.get('iupac_name') or '',
                 m.get('formula') or '', m.get('smiles') or '', m.get('inchi') or '', m.get('cas') or '',
                 m.get('mol_weight'), m.get('category') or '未分类', m.get('description') or '',
                 m.get('status') or 'active', m.get('owner') or '', ts, ts))
            mid = cur.lastrowid
            created += 1
        for t in m.get('tags') or []:
            _attach_tag(conn, mid, t)
        for p in m.get('properties') or []:
            if not p.get('prop_key'):
                continue
            conn.execute('INSERT INTO properties(molecule_id,prop_key,prop_value,group_name,data_type,unit,source,remark,sort_order,created_at,updated_at)'
                         ' VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                         (mid, p['prop_key'], p.get('prop_value') or '', p.get('group_name') or '通用属性',
                          p.get('data_type') or 'text', p.get('unit') or '', p.get('source') or '',
                          p.get('remark') or '', p.get('sort_order') or 0, ts, ts))
        for e in m.get('experiments') or []:
            if not e.get('title'):
                continue
            conn.execute('INSERT INTO experiments(molecule_id,exp_code,title,exp_type,operator,lab,started_at,ended_at,status,goal,materials,procedure,conditions,result,yield_value,conclusion,attachment,created_at,updated_at)'
                         ' VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                         (mid, e.get('exp_code') or '', e['title'], e.get('exp_type') or '合成',
                          e.get('operator') or '', e.get('lab') or '', e.get('started_at') or '',
                          e.get('ended_at') or '', e.get('status') or '计划', e.get('goal') or '',
                          e.get('materials') or '', e.get('procedure') or '', e.get('conditions') or '',
                          e.get('result') or '', e.get('yield_value'), e.get('conclusion') or '',
                          e.get('attachment') or '', ts, ts))
    conn.commit()
    log_activity(conn, 'import', 'dataset', 0, '导入：新增 %d，更新 %d' % (created, updated))
    conn.commit()
    conn.close()
    return ok({'created': created, 'updated': updated})


@app.post('/api/import/csv')
def import_csv():
    """粘贴 CSV 文本批量建分子：name,formula,smiles,cas,category（首行可含表头）"""
    body = request.json or {}
    text = body.get('text') or ''
    delim = body.get('delimiter') or ','
    reader = csv.reader(io.StringIO(text), delimiter=delim)
    conn = get_db(g.project_id)
    ts = now_str()
    n = 0
    for row in reader:
        if not row or not row[0].strip():
            continue
        if row[0].strip().lower() in ('name', '名称', '分子名称'):
            continue
        get = lambda i: (row[i].strip() if len(row) > i else '')
        conn.execute(
            'INSERT INTO molecules(code,name,formula,smiles,cas,category,created_at,updated_at)'
            ' VALUES(?,?,?,?,?,?,?,?)',
            (next_code(conn, 'MOL', 'molecules'), get(0), get(1), get(2), get(3),
             get(4) or '未分类', ts, ts))
        n += 1
    conn.commit()
    log_activity(conn, 'import', 'dataset', 0, 'CSV 导入 %d 个分子' % n)
    conn.commit()
    conn.close()
    return ok({'inserted': n})

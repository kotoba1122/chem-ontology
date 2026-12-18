# -*- coding: utf-8 -*-
"""
自定义属性 CRUD（挂在分子下，从 app.py 拆出）

    GET    /api/molecules/<mid>/properties        属性列表
    POST   /api/molecules/<mid>/properties        新增（含本体校验 warnings）
    POST   /api/molecules/<mid>/properties/bulk   批量写入「键=值」行
    PUT    /api/properties/<pid>                  更新（旧值留档 property_history）
    GET    /api/properties/<pid>/history          历史版本
    DELETE /api/properties/<pid>                  删除（留档）
"""
from flask import g, request

import ontology as ONT
from app import app, ok, fail, rows_to_list, now_str, log_activity, archive_property
from backend.core.db import get_db

PROP_FIELDS = ['prop_key', 'prop_value', 'group_name', 'data_type', 'unit', 'source', 'remark', 'sort_order']


@app.get('/api/molecules/<int:mid>/properties')
def list_properties(mid):
    conn = get_db(g.project_id)
    data = rows_to_list(conn.execute(
        'SELECT * FROM properties WHERE molecule_id=? ORDER BY group_name, sort_order, id', (mid,)))
    conn.close()
    return ok(data)


@app.post('/api/molecules/<int:mid>/properties')
def create_property(mid):
    body = request.json or {}
    key = (body.get('prop_key') or '').strip()
    if not key:
        return fail('属性名不能为空')
    conn = get_db(g.project_id)
    if not conn.execute('SELECT 1 FROM molecules WHERE id=?', (mid,)).fetchone():
        conn.close()
        return fail('分子不存在', 404)
    ts = now_str()
    warnings = ONT.validate_value(body.get('data_type') or 'text', body.get('prop_value'))
    from backend.domain.semantic import validate_property
    try:
        validate_property(conn,key,body.get('data_type') or 'text',body.get('prop_value'),body.get('unit') or '')
    except ValueError as exc:
        conn.close()
        return fail(str(exc),422)
    cur = conn.execute(
        'INSERT INTO properties(molecule_id,prop_key,prop_value,group_name,data_type,unit,source,remark,sort_order,created_at,updated_at)'
        ' VALUES(?,?,?,?,?,?,?,?,?,?,?)',
        (mid, key, body.get('prop_value') or '', (body.get('group_name') or '通用属性').strip(),
         body.get('data_type') or 'text', body.get('unit') or '', body.get('source') or '',
         body.get('remark') or '', int(body.get('sort_order') or 0), ts, ts))
    conn.execute('UPDATE molecules SET updated_at=? WHERE id=?', (ts, mid))
    conn.commit()
    log_activity(conn, 'create', 'property', cur.lastrowid, '分子 #%d 新增属性 %s' % (mid, key))
    conn.commit()
    conn.close()
    return ok({'id': cur.lastrowid}, warnings=warnings)


@app.post('/api/molecules/<int:mid>/properties/bulk')
def bulk_create_properties(mid):
    """批量写入：lines = ["键=值", ...]，group_name 统一"""
    body = request.json or {}
    lines = body.get('lines') or []
    group = (body.get('group_name') or '通用属性').strip()
    conn = get_db(g.project_id)
    ts = now_str()
    n = 0
    for line in lines:
        if not line.strip():
            continue
        seg = line.split('\t') if '\t' in line else (line.split('=', 1) if '=' in line else line.split(':', 1))
        if len(seg) == 2:
            k, v = seg[0].strip(), seg[1].strip()
        else:
            k, v = line.strip(), ''
        if not k:
            continue
        definition=conn.execute('SELECT data_type FROM property_defs WHERE prop_key=?',(k,)).fetchone()
        dt=body.get('data_type') or (definition['data_type'] if definition else 'text')
        from backend.domain.semantic import validate_property
        try: validate_property(conn,k,dt,v)
        except ValueError as exc:
            conn.rollback(); conn.close()
            return fail(str(exc),422)
        conn.execute(
            'INSERT INTO properties(molecule_id,prop_key,prop_value,group_name,data_type,created_at,updated_at)'
            ' VALUES(?,?,?,?,?,?,?)', (mid, k, v, group, dt, ts, ts))
        n += 1
    conn.commit()
    log_activity(conn, 'create', 'property', mid, '批量写入 %d 条属性' % n)
    conn.commit()
    conn.close()
    return ok({'inserted': n})


@app.put('/api/properties/<int:pid>')
def update_property(pid):
    body = request.json or {}
    conn = get_db(g.project_id)
    row = conn.execute('SELECT * FROM properties WHERE id=?', (pid,)).fetchone()
    if not row:
        conn.close()
        return fail('属性不存在', 404)
    sets, args = [], []
    for f in PROP_FIELDS:
        if f in body:
            sets.append('%s=?' % f)
            args.append(body[f])
    warnings = []
    if sets:
        from backend.domain.semantic import validate_property
        try:
            validate_property(conn,body.get('prop_key',row['prop_key']),body.get('data_type',row['data_type']),
                              body.get('prop_value',row['prop_value']),body.get('unit',row['unit']) or '')
        except ValueError as exc:
            conn.close()
            return fail(str(exc),422)
        archive_property(conn, row, 'update')  # 旧值留档，可回溯
        if 'prop_value' in body:
            dt = body.get('data_type', row['data_type'])
            warnings = ONT.validate_value(dt or 'text', body.get('prop_value'))
        args.append(now_str())
        conn.execute('UPDATE properties SET %s, updated_at=? WHERE id=?' % ','.join(sets), args + [pid])
        conn.execute('UPDATE molecules SET updated_at=? WHERE id=?', (now_str(), row['molecule_id']))
        conn.commit()
        log_activity(conn, 'update', 'property', pid, '更新属性 #%d' % pid)
        conn.commit()
    conn.close()
    return ok(True, warnings=warnings)


@app.get('/api/properties/<int:pid>/history')
def property_history(pid):
    conn = get_db(g.project_id)
    data = rows_to_list(conn.execute(
        'SELECT * FROM property_history WHERE property_id=? ORDER BY id DESC', (pid,)))
    conn.close()
    return ok(data)


@app.delete('/api/properties/<int:pid>')
def delete_property(pid):
    conn = get_db(g.project_id)
    row = conn.execute('SELECT * FROM properties WHERE id=?', (pid,)).fetchone()
    if not row:
        conn.close()
        return fail('属性不存在', 404)
    archive_property(conn, row, 'delete')  # 删除前留档
    conn.execute('DELETE FROM properties WHERE id=?', (pid,))
    conn.execute('UPDATE molecules SET updated_at=? WHERE id=?', (now_str(), row['molecule_id']))
    conn.commit()
    log_activity(conn, 'delete', 'property', pid, '删除属性 #%d' % pid)
    conn.commit()
    conn.close()
    return ok(True)

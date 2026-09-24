# -*- coding: utf-8 -*-
"""
电子实验记录 ELN CRUD（从 app.py 拆出）

    GET    /api/molecules/<mid>/experiments   实验列表
    POST   /api/molecules/<mid>/experiments   新增
    PUT    /api/experiments/<eid>             更新
    DELETE /api/experiments/<eid>             删除
"""
from flask import g, request

from app import app, ok, fail, rows_to_list, now_str, log_activity, next_code
from backend.core.db import get_db

EXP_FIELDS = ['exp_code', 'title', 'exp_type', 'operator', 'lab', 'started_at', 'ended_at',
              'status', 'goal', 'materials', 'procedure', 'conditions', 'result',
              'yield_value', 'conclusion', 'attachment']


@app.get('/api/molecules/<int:mid>/experiments')
def list_experiments(mid):
    conn = get_db(g.project_id)
    data = rows_to_list(conn.execute(
        'SELECT * FROM experiments WHERE molecule_id=? ORDER BY id DESC', (mid,)))
    conn.close()
    return ok(data)


@app.post('/api/molecules/<int:mid>/experiments')
def create_experiment(mid):
    body = request.json or {}
    title = (body.get('title') or '').strip()
    if not title:
        return fail('实验标题不能为空')
    conn = get_db(g.project_id)
    if not conn.execute('SELECT 1 FROM molecules WHERE id=?', (mid,)).fetchone():
        conn.close()
        return fail('分子不存在', 404)
    ts = now_str()
    code = (body.get('exp_code') or '').strip() or next_code(conn, 'EXP', 'experiments')
    cur = conn.execute(
        'INSERT INTO experiments(molecule_id,exp_code,title,exp_type,operator,lab,started_at,ended_at,'
        ' status,goal,materials,procedure,conditions,result,yield_value,conclusion,attachment,created_at,updated_at)'
        ' VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
        (mid, code, title, body.get('exp_type') or '合成', body.get('operator') or '',
         body.get('lab') or '', body.get('started_at') or '', body.get('ended_at') or '',
         body.get('status') or '计划', body.get('goal') or '', body.get('materials') or '',
         body.get('procedure') or '', body.get('conditions') or '', body.get('result') or '',
         None if body.get('yield_value') in ('', None) else body.get('yield_value'),
         body.get('conclusion') or '', body.get('attachment') or '', ts, ts))
    conn.execute('UPDATE molecules SET updated_at=? WHERE id=?', (ts, mid))
    conn.commit()
    log_activity(conn, 'create', 'experiment', cur.lastrowid, '新增实验记录 %s' % code)
    conn.commit()
    conn.close()
    return ok({'id': cur.lastrowid, 'exp_code': code})


@app.put('/api/experiments/<int:eid>')
def update_experiment(eid):
    body = request.json or {}
    conn = get_db(g.project_id)
    row = conn.execute('SELECT molecule_id FROM experiments WHERE id=?', (eid,)).fetchone()
    if not row:
        conn.close()
        return fail('实验记录不存在', 404)
    sets, args = [], []
    for f in EXP_FIELDS:
        if f in body:
            v = body[f]
            if f == 'yield_value':
                v = None if v in ('', None) else v
            sets.append('%s=?' % f)
            args.append(v)
    if sets:
        args.append(now_str())
        conn.execute('UPDATE experiments SET %s, updated_at=? WHERE id=?' % ','.join(sets), args + [eid])
        conn.execute('UPDATE molecules SET updated_at=? WHERE id=?', (now_str(), row['molecule_id']))
        conn.commit()
        log_activity(conn, 'update', 'experiment', eid, '更新实验记录 #%d' % eid)
        conn.commit()
    conn.close()
    return ok(True)


@app.delete('/api/experiments/<int:eid>')
def delete_experiment(eid):
    conn = get_db(g.project_id)
    row = conn.execute('SELECT exp_code, molecule_id FROM experiments WHERE id=?', (eid,)).fetchone()
    if not row:
        conn.close()
        return fail('实验记录不存在', 404)
    conn.execute('DELETE FROM experiments WHERE id=?', (eid,))
    conn.commit()
    log_activity(conn, 'delete', 'experiment', eid, '删除实验记录 %s' % row['exp_code'])
    conn.commit()
    conn.close()
    return ok(True)

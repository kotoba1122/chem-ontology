# -*- coding: utf-8 -*-
"""
统计 / 属性字典 / 操作日志路由（从 app.py 拆出）

    GET    /api/stats              全库计数（缺新表时计 0）
    GET    /api/property-defs      属性字典
    POST   /api/property-defs
    DELETE /api/property-defs/<pid>
    GET    /api/property-keys      已使用属性名联想
    GET    /api/activity           最近操作日志
"""
import json
import sqlite3

from flask import g, request

from app import app, ok, fail, rows_to_list, now_str
from backend.core.db import get_db


@app.get('/api/stats')
def api_stats():
    conn = get_db(g.project_id)
    one = lambda sql: conn.execute(sql).fetchone()['c']

    def safe(sql):
        # 方案 B 之前的项目库可能没有 reactions 等新表，缺表时计 0
        try:
            return one(sql)
        except sqlite3.OperationalError:
            return 0

    data = {
        'molecules': one('SELECT COUNT(*) c FROM molecules'),
        'properties': one('SELECT COUNT(*) c FROM properties'),
        'experiments': one('SELECT COUNT(*) c FROM experiments'),
        'experiments_done': one("SELECT COUNT(*) c FROM experiments WHERE status='完成'"),
        'relations': one('SELECT COUNT(*) c FROM relations'),
        'tags': one('SELECT COUNT(*) c FROM tags'),
        'reactions': safe('SELECT COUNT(*) c FROM reactions'),
        'templates': safe('SELECT COUNT(*) c FROM templates'),
        'sources': safe('SELECT COUNT(*) c FROM sources'),
        'links': safe('SELECT COUNT(*) c FROM links'),
        'reaction_links': safe("SELECT COUNT(*) c FROM links WHERE from_kind='reaction'"),
    }
    conn.close()
    return ok(data)


@app.get('/api/property-defs')
def list_property_defs():
    conn = get_db(g.project_id)
    data = rows_to_list(conn.execute(
        'SELECT * FROM property_defs ORDER BY group_name, prop_key'))
    for d in data:
        if d.get('options'):
            try:
                d['options'] = json.loads(d['options'])
            except Exception:
                pass
    conn.close()
    return ok(data)


@app.post('/api/property-defs')
def create_property_def():
    body = request.json or {}
    key = (body.get('prop_key') or '').strip()
    if not key:
        return fail('属性名不能为空')
    conn = get_db(g.project_id)
    try:
        opts = body.get('options')
        conn.execute(
            'INSERT INTO property_defs(prop_key, group_name, data_type, unit, options, remark, created_at)'
            ' VALUES(?,?,?,?,?,?,?)',
            (key, (body.get('group_name') or '通用属性').strip(),
             body.get('data_type') or 'text', body.get('unit') or '',
             json.dumps(opts, ensure_ascii=False) if isinstance(opts, list) else None,
             body.get('remark') or '', now_str()))
        conn.commit()
        pid = conn.execute('SELECT last_insert_rowid() id').fetchone()['id']
    except sqlite3.IntegrityError:
        return fail('该属性名已存在', 409)
    finally:
        conn.close()
    return ok({'id': pid})


@app.delete('/api/property-defs/<int:pid>')
def delete_property_def(pid):
    conn = get_db(g.project_id)
    conn.execute('DELETE FROM property_defs WHERE id=? AND built_in=0', (pid,))
    conn.commit()
    conn.close()
    return ok(True)


@app.get('/api/property-keys')
def used_property_keys():
    """已使用过的属性名，用于输入联想"""
    conn = get_db(g.project_id)
    data = rows_to_list(conn.execute(
        'SELECT prop_key, group_name, data_type, unit, COUNT(*) used '
        'FROM properties GROUP BY prop_key ORDER BY used DESC'))
    conn.close()
    return ok(data)


@app.get('/api/activity')
def list_activity():
    conn = get_db(g.project_id)
    data = rows_to_list(conn.execute(
        'SELECT * FROM activity ORDER BY id DESC LIMIT ?',
        (int(request.args.get('limit', 30)),)))
    conn.close()
    return ok(data)


# ============================================================
# 标签 / 分类（从 molecules.py 挪入，路由不变）
# ============================================================
@app.get('/api/tags')
def list_tags():
    conn = get_db(g.project_id)
    data = rows_to_list(conn.execute(
        'SELECT t.id, t.name, COUNT(mt.molecule_id) cnt FROM tags t'
        ' LEFT JOIN molecule_tags mt ON mt.tag_id=t.id'
        ' GROUP BY t.id ORDER BY cnt DESC, t.name'))
    conn.close()
    return ok(data)


@app.get('/api/categories')
def list_categories():
    conn = get_db(g.project_id)
    data = rows_to_list(conn.execute(
        'SELECT category name, COUNT(*) cnt FROM molecules GROUP BY category ORDER BY cnt DESC'))
    conn.close()
    return ok(data)

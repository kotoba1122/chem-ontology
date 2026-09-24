# -*- coding: utf-8 -*-
"""
分子关系（links 表）路由（从 app.py 拆出）

    POST   /api/relations          建链接（rel_type 中文别名 → link_type_id，去重兜底）
    DELETE /api/relations/<rid>    删链接
"""
import json
import sqlite3

from flask import g, request

from app import app, ok, fail, now_str
from backend.core.db import get_db, REL_TYPE_TO_ID, ID_TO_REL_TYPE


@app.post('/api/relations')
def create_relation():
    """新写入只走 links 表；rel_type 为中文别名，映射成 link_type_id；可选 props 挂到 link 上。"""
    body = request.json or {}
    a, b = body.get('from_id'), body.get('to_id')
    rt = (body.get('rel_type') or body.get('link_type_id') or '相关').strip()
    if not a or not b or a == b:
        return fail('需要两个不同的分子')
    link_type_id = rt if rt in ID_TO_REL_TYPE else REL_TYPE_TO_ID.get(rt, 'related')
    props = body.get('props')
    props_json = json.dumps(props, ensure_ascii=False) if isinstance(props, dict) else '{}'
    ts = now_str()
    conn = get_db(g.project_id)
    try:
        # 基本校验：两端分子必须存在
        cnt = conn.execute('SELECT COUNT(*) c FROM molecules WHERE id IN (?,?)', (a, b)).fetchone()['c']
        if cnt < 2:
            return fail('关联失败：分子不存在（from_id=%s, to_id=%s）' % (a, b), 400)
        # 链接类型必须已在元模型中定义（meta 表存在时）
        try:
            lt = conn.execute('SELECT 1 FROM link_type_defs WHERE id=?', (link_type_id,)).fetchone()
            if not lt:
                return fail('链接类型未定义：%s' % link_type_id, 400)
        except sqlite3.OperationalError:
            pass  # meta 表未建时不做类型校验
        # 重复链接不报错但也不制造重复数据（唯一索引兜底，这里给出明确提示）
        dup = conn.execute(
            "SELECT id FROM links WHERE from_id=? AND to_id=? AND link_type_id=?"
            " AND from_kind='molecule' AND to_kind='molecule'", (a, b, link_type_id)).fetchone()
        if dup:
            return ok({'id': dup['id'], 'duplicated': True})
        cur = conn.execute(
            'INSERT OR IGNORE INTO links(from_id,to_id,link_type_id,props_json,remark,created_at,updated_at)'
            ' VALUES(?,?,?,?,?,?,?)',
            (a, b, link_type_id, props_json, body.get('remark') or '', ts, ts))
        conn.commit()
        rid = cur.lastrowid
    finally:
        conn.close()
    return ok({'id': rid})


@app.delete('/api/relations/<int:rid>')
def delete_relation(rid):
    conn = get_db(g.project_id)
    conn.execute('DELETE FROM links WHERE id=?', (rid,))
    conn.commit()
    conn.close()
    return ok(True)

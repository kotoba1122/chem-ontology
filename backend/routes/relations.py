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
    if not a or not b:
        return fail('需要两个不同的分子')
    link_type_id = REL_TYPE_TO_ID.get(rt, rt)
    props = body.get('props')
    props_json = json.dumps(props, ensure_ascii=False) if isinstance(props, dict) else '{}'
    ts = now_str()
    conn = get_db(g.project_id)
    try:
        from backend.domain.semantic import create_link
        rid=create_link(conn,body.get('from_kind','molecule'),a,body.get('to_kind','molecule'),b,
                        link_type_id,props=props,remark=body.get('remark') or '')
        conn.commit()
        return ok({'id':rid})
    except ValueError as exc:
        conn.rollback()
        return fail(str(exc),400 if '不存在' in str(exc) else 422)
    finally:
        conn.close()


@app.delete('/api/relations/<int:rid>')
def delete_relation(rid):
    conn = get_db(g.project_id)
    conn.execute('DELETE FROM links WHERE id=?', (rid,))
    conn.commit()
    conn.close()
    return ok(True)

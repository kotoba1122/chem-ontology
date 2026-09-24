# -*- coding: utf-8 -*-
"""
项目管理路由（多项目隔离，每个项目一个 SQLite 文件）

    GET    /api/projects             项目列表
    POST   /api/projects             {id, name, template}  新建项目
    DELETE /api/projects/<pid>       删除项目（数据库移入 data/.trash 回收站）
    POST   /api/projects/<pid>/clone {new_id, with_data}   克隆项目

在 app.py 末尾导入本模块以完成路由注册。
"""

from flask import request

from app import app, ok, fail
from backend.core import db as DB


@app.get('/api/projects')
def list_projects():
    projects = DB.load_projects()
    data = [dict(info, id=pid) for pid, info in projects.items()]
    return ok(data)


@app.post('/api/projects')
def create_project():
    body = request.json or {}
    pid = (body.get('id') or '').strip()
    if not pid:
        return fail('项目 id 不能为空')
    try:
        info = DB.register_project(pid, (body.get('name') or '').strip(),
                                   (body.get('template') or '').strip() or None)
    except ValueError as e:
        code = 409 if '已存在' in str(e) else 422
        return fail(str(e), code)
    return ok(info)


@app.delete('/api/projects/<pid>')
def remove_project(pid):
    try:
        DB.delete_project(pid)
    except ValueError as e:
        code = 403 if '不可删除' in str(e) else 404
        return fail(str(e), code)
    return ok(True)


@app.post('/api/projects/<pid>/clone')
def clone_project(pid):
    body = request.json or {}
    new_id = (body.get('new_id') or '').strip()
    if not new_id:
        return fail('新项目 id 不能为空')
    try:
        info = DB.clone_project(pid, new_id, with_data=bool(body.get('with_data')))
    except ValueError as e:
        code = 409 if '已存在' in str(e) else 404
        return fail(str(e), code)
    return ok(info)

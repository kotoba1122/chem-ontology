# -*- coding: utf-8 -*-
"""
任务状态查询 API（轻量任务模型，仅用于真正耗时的批量操作）

    GET  /api/tasks                最近任务列表
    GET  /api/tasks/<task_id>      任务状态轮询
    POST /api/tasks/<task_id>/cancel   请求取消（queued/running）

在 app.py 末尾导入本模块以完成路由注册。
"""
from flask import g, request

from app import app, ok, fail
from backend.agent import tasks as task_engine


@app.get('/api/tasks')
def list_tasks():
    limit = min(100, max(1, int(request.args.get('limit', 20))))
    return ok(task_engine.list_tasks(g.project_id, limit))


@app.get('/api/tasks/<task_id>')
def get_task(task_id):
    t = task_engine.get_task(g.project_id, task_id)
    if not t:
        return fail('任务不存在', 404)
    return ok(t)


@app.post('/api/tasks/<task_id>/cancel')
def cancel_task(task_id):
    if not task_engine.get_task(g.project_id, task_id):
        return fail('任务不存在', 404)
    changed = task_engine.request_cancel(g.project_id, task_id)
    return ok({'cancelled': changed})

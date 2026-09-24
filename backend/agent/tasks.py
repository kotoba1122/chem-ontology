# -*- coding: utf-8 -*-
"""
轻量任务模型：仅用于真正耗时的批量操作（大批量导入、批量建 Link、LLM 分析等）。
普通 CRUD 不走这里。不引入 Redis/Celery，进程内线程 + SQLite 状态表。

状态机：queued → running → success / failed / cancelled
"""
import json
import threading
import traceback
import uuid

from backend.core.db import get_db, now_str

VALID_STATUS = ('queued', 'running', 'success', 'failed', 'cancelled')


class TaskCancelled(Exception):
    pass


def _row_to_dict(r):
    d = dict(r)
    if d.get('result_json'):
        try:
            d['result'] = json.loads(d['result_json'])
        except ValueError:
            d['result'] = None
    else:
        d['result'] = None
    d.pop('result_json', None)
    return d


def get_task(project_id, task_id):
    conn = get_db(project_id)
    try:
        r = conn.execute('SELECT * FROM tasks WHERE id=?', (task_id,)).fetchone()
        return _row_to_dict(r) if r else None
    finally:
        conn.close()


def list_tasks(project_id, limit=20):
    conn = get_db(project_id)
    try:
        rows = conn.execute(
            'SELECT * FROM tasks ORDER BY created_at DESC LIMIT ?', (limit,)).fetchall()
        return [_row_to_dict(r) for r in rows]
    finally:
        conn.close()


def request_cancel(project_id, task_id):
    """请求取消：仅 queued/running 可取消。worker 在下一个进度上报点停止。"""
    conn = get_db(project_id)
    try:
        cur = conn.execute(
            "UPDATE tasks SET status='cancelled', finished_at=? WHERE id=? AND status IN ('queued','running')",
            (now_str(), task_id))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def submit_task(project_id, kind, work):
    """
    提交后台任务。work(update, project_id) -> result(dict)。
    update(progress:int, stage:str=None, message:str=None) 由 worker 调用上报进度，
    同时充当取消检查点（任务已被取消时抛 TaskCancelled）。
    """
    task_id = uuid.uuid4().hex[:12]
    conn = get_db(project_id)
    try:
        conn.execute(
            'INSERT INTO tasks(id,kind,status,progress,stage,message,created_at)'
            ' VALUES(?,?,?,?,?,?,?)',
            (task_id, kind, 'queued', 0, '排队中', '', now_str()))
        conn.commit()
    finally:
        conn.close()

    def update(progress, stage=None, message=None):
        c = get_db(project_id)
        try:
            row = c.execute('SELECT status FROM tasks WHERE id=?', (task_id,)).fetchone()
            if row and row['status'] == 'cancelled':
                raise TaskCancelled()
            c.execute(
                'UPDATE tasks SET progress=?, stage=COALESCE(?,stage), message=COALESCE(?,message)'
                ' WHERE id=?',
                (max(0, min(100, int(progress))), stage, message, task_id))
            c.commit()
        finally:
            c.close()

    def runner():
        c = get_db(project_id)
        try:
            row = c.execute('SELECT status FROM tasks WHERE id=?', (task_id,)).fetchone()
            if row and row['status'] == 'cancelled':
                return
            c.execute("UPDATE tasks SET status='running', stage=? WHERE id=?",
                      ('开始执行', task_id))
            c.commit()
        finally:
            c.close()
        try:
            result = work(update, project_id) or {}
            c = get_db(project_id)
            try:
                c.execute(
                    "UPDATE tasks SET status='success', progress=100, stage='完成',"
                    " result_json=?, finished_at=? WHERE id=? AND status != 'cancelled'",
                    (json.dumps(result, ensure_ascii=False), now_str(), task_id))
                c.commit()
            finally:
                c.close()
        except TaskCancelled:
            pass  # 状态已是 cancelled
        except Exception as e:
            traceback.print_exc()
            c = get_db(project_id)
            try:
                c.execute(
                    "UPDATE tasks SET status='failed', stage='失败', error=?, finished_at=?"
                    ' WHERE id=?',
                    ('%s: %s' % (type(e).__name__, e), now_str(), task_id))
                c.commit()
            finally:
                c.close()

    threading.Thread(target=runner, daemon=True).start()
    return task_id

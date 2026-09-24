# -*- coding: utf-8 -*-
"""
反应级数据导入路由（方案 B，从 importers.py 拆出）

    POST /api/import/reactions/preview       {content, encoding?, limit?} → 列名+样例+干跑统计
    POST /api/import/reactions/commit        {content, encoding?, batch_size?, rdkit?} → 同步批量写入
    POST /api/import/reactions/commit_async  同上但任务化：返回 {task_id}，轮询 /api/tasks/<id>

val.csv 列名固定，无需 mapping；核心逻辑在 backend/reaction_import.py，
CLI import_reactions.py 复用同一实现。真实进度 = 已处理行数 / 总行数，无人为延迟。
"""
import base64

from flask import request, g

from app import app, ok, fail
from backend.core.db import get_db
from backend.importers import reaction_import as RI


def _read_body():
    """解出 (content, batch_size, rdkit_mode)；content 支持 base64。失败返回 (None, error_resp)。"""
    body = request.json or {}
    content = body.get('content') or ''
    if body.get('encoding') == 'base64':
        try:
            content = base64.b64decode(content).decode('utf-8', errors='replace')
        except Exception:
            return None, None, None, fail('base64 解码失败', 422)
    batch_size = body.get('batch_size') or 1000
    try:
        batch_size = min(10000, max(1, int(batch_size)))
    except (TypeError, ValueError):
        batch_size = 1000
    rdkit_mode = (body.get('rdkit') or 'auto').strip().lower()
    if rdkit_mode not in ('auto', 'on', 'off'):
        rdkit_mode = 'auto'
    return content, batch_size, rdkit_mode, None


@app.post('/api/import/reactions/preview')
def import_reactions_preview():
    """{content(csv 文本或 base64), limit?} → 列名 + 样例行 + 干跑统计（不写库）。"""
    body = request.json or {}
    content = body.get('content') or ''
    # 支持 base64 上传
    if body.get('encoding') == 'base64':
        try:
            content = base64.b64decode(content).decode('utf-8', errors='replace')
        except Exception:
            return fail('base64 解码失败', 422)
    limit = body.get('limit')
    try:
        limit = max(1, int(limit)) if limit else None
    except (TypeError, ValueError):
        limit = None
    columns, rows, parse_errors = RI.parse_reaction_csv(content, limit=limit)
    if not rows:
        return fail('未解析到数据行', 422)
    conn = get_db(g.project_id)
    try:
        stats = RI.commit_reaction_rows(conn, rows, dry_run=True)
    finally:
        conn.close()
    stats['errors'] = parse_errors + stats['errors']
    return ok({
        'columns': columns,
        'sample_rows': [{k: v for k, v in r.items() if k != '_row_no'} for r in rows[:10]],
        'total_rows': len(rows),
        'stats': stats,
    })


@app.post('/api/import/reactions/commit')
def import_reactions_commit():
    """{content, encoding?, batch_size?, rdkit?} → 批量写入反应数据。"""
    content, batch_size, rdkit_mode, err = _read_body()
    if err:
        return err
    columns, rows, parse_errors = RI.parse_reaction_csv(content)
    if not rows:
        return fail('未解析到数据行', 422)
    conn = get_db(g.project_id)
    try:
        stats = RI.commit_reaction_rows(
            conn, rows, rdkit_mode=rdkit_mode, batch_size=batch_size)
    except RuntimeError as e:  # --rdkit on 但无 RDKit
        return fail(str(e), 422)
    finally:
        conn.close()
    stats['errors'] = parse_errors + stats['errors']
    return ok(stats)


@app.post('/api/import/reactions/commit_async')
def import_reactions_commit_async():
    """大批量反应导入（任务化）：立即返回 {task_id}，前端轮询 GET /api/tasks/<id>。"""
    content, batch_size, rdkit_mode, err = _read_body()
    if err:
        return err

    from backend.agent import tasks as task_engine

    def work(update, project_id):
        update(2, '解析 CSV', None)
        columns, rows, parse_errors = RI.parse_reaction_csv(content)
        if not rows:
            raise ValueError('未解析到数据行')
        total = len(rows)
        update(5, '写入反应数据', '共 %d 行' % total)

        def on_progress(done, total_):
            pct = 5 + int(done * 93 / max(1, total_))
            update(pct, '写入反应数据', '已处理 %d / %d 行' % (done, total_))

        conn = get_db(project_id)
        try:
            stats = RI.commit_reaction_rows(
                conn, rows, rdkit_mode=rdkit_mode, batch_size=batch_size,
                progress_cb=on_progress)
        finally:
            conn.close()
        stats['errors'] = parse_errors + stats['errors']
        return stats

    task_id = task_engine.submit_task(g.project_id, 'reaction_import', work)
    return ok({'task_id': task_id})

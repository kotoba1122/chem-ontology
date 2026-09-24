# -*- coding: utf-8 -*-
"""
声明式执行体（从 action_handlers.py 拆出）：用户不写 Python，用 SQL / HTTP handler

    execute_sql_handler(conn, handler, args)  SQL 模板执行（? 占位 + params 顺序取值 + post 子语句）
    execute_http_handler(handler, args)       调外部接口 + result_map 点路径映射（只读外部，不写库）
"""
import os
import re

import requests

from app import now_str, log_activity


def _substitute(v, args):
    """递归替换 ${var}（取 args）与 ${ENV:XXX}（取环境变量）。"""
    if isinstance(v, str):
        def repl(m):
            key = m.group(1)
            if key.startswith('ENV:'):
                return os.environ.get(key[4:], '')
            return str(args.get(key, ''))
        return re.sub(r'\$\{([^}]+)\}', repl, v)
    if isinstance(v, dict):
        return {k: _substitute(x, args) for k, x in v.items()}
    if isinstance(v, list):
        return [_substitute(x, args) for x in v]
    return v


def _dot_get(obj, path):
    """按点路径从嵌套 dict 取值，如 'result.logp' → obj['result']['logp']。"""
    cur = obj
    for part in (path or '').split('.'):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def execute_sql_handler(conn, handler, args):
    """SQL handler：template 用 ? 占位，按 params 顺序取值；'now' 替换为当前时间。"""
    def resolve(name):
        if name == 'now':
            return now_str()
        return args.get(name)

    template = handler.get('template') or ''
    values = [resolve(p) for p in (handler.get('params') or [])]
    cur = conn.execute(template, values)
    last_id = cur.lastrowid
    affected = cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
    for sub in handler.get('post') or []:
        sub_values = [resolve(p) for p in (sub.get('params') or [])]
        c2 = conn.execute(sub['sql'], sub_values)
        if c2.rowcount and c2.rowcount > 0:
            affected += c2.rowcount
    log_activity(conn, 'action', 'sql', last_id or 0, '执行 SQL handler：%s' % template[:80])
    return {'rows_affected': affected, 'last_row_id': last_id}


def execute_http_handler(handler, args):
    """HTTP handler：调外部接口并按 result_map 做点路径映射。失败抛异常由上层 rollback。"""
    url = _substitute(handler.get('url') or '', args)
    method = (handler.get('method') or 'POST').upper()
    headers = _substitute(handler.get('headers') or {}, args)
    body = _substitute(handler.get('body') or {}, args)
    timeout = handler.get('timeout') or 10
    resp = requests.request(method, url, json=body, headers=headers, timeout=timeout)
    resp.raise_for_status()
    try:
        data = resp.json()
    except Exception:
        data = {'text': resp.text}
    result_map = handler.get('result_map') or {}
    if result_map:
        return {dst: _dot_get(data, src) for src, dst in result_map.items()}
    return data

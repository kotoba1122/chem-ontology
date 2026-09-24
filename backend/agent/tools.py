# -*- coding: utf-8 -*-
"""
工具层（Task 7）：把本体里的 action / function 暴露为 OpenAI tools schema，
并提供不经 HTTP 的直接执行入口（供 Agent 工具流调用）。

    build_tools_schema(conn)          从 load_ontology(conn) 生成 OpenAI tools schema
    execute_tool(name, args, conn)    执行工具，返回 {"ok": bool, "data": ..., "error": ...}

内置只读查询工具（search-molecules / get-molecule-detail / search-reactions）
在 backend/builtin_tools.py，此处 re-export。

危险动作二次确认：命中 DANGEROUS_ACTIONS 的工具调用不直接执行，
返回 requires_confirm + confirm_token；调用方带 token 重试才执行。
"""

import hashlib
import hmac
import json
import os

import ontology as ONT
from backend.agent.builtin_tools import (  # noqa: F401  re-export 保持旧引用路径
    BUILTIN_TOOLS, BUILTIN_TOOL_NAMES, BUILTIN_HANDLERS,
)
from backend.routes.legacy_ontology import (
    run_action_core, run_function_core, ActionError,
)

# 危险动作白名单：归档/删除语义的动作需要二次确认
DANGEROUS_ACTIONS = {'archive-molecule'}

# confirm_token 签名密钥：优先用 CHEM_TOKEN，其次固定开发默认值
_SECRET = (os.environ.get('CHEM_TOKEN') or 'chem-ontology-agent-confirm').encode('utf-8')


# ============================================================
# tools schema 生成
# ============================================================
_PARAM_TYPE_MAP = {
    'string': {'type': 'string'},
    'number': {'type': 'number'},
    'boolean': {'type': 'boolean'},
    'enum': {'type': 'string'},
    'list': {'type': 'array', 'items': {'type': 'string'}},
    'object:molecule': {'type': 'integer', 'description': '分子对象 id'},
    'object:property': {'type': 'integer', 'description': '属性对象 id'},
}


def _param_schema(p):
    """单个参数声明 → JSON Schema。"""
    s = dict(_PARAM_TYPE_MAP.get(p.get('type', 'string'), {'type': 'string'}))
    if p.get('label'):
        s['description'] = (s.get('description', '') + ' ' + p['label']).strip()
    if p.get('enum'):
        s['enum'] = p['enum']
    if p.get('hint'):
        s['description'] = (s.get('description', '') + '（%s）' % p['hint']).strip()
    return s


def build_tools_schema(conn):
    """从本体元模型生成 OpenAI tools schema（name/description/parameters），
    末尾追加内置只读查询工具（search-molecules / get-molecule-detail / search-reactions）。"""
    onto = ONT.load_ontology(conn)
    tools = []
    for item in list(onto['action_types']) + list(onto['functions']):
        params = item.get('params') or []
        tools.append({
            'type': 'function',
            'function': {
                'name': item['id'],
                'description': '%s | %s' % (item.get('label') or item['id'],
                                            item.get('description') or ''),
                'parameters': {
                    'type': 'object',
                    'properties': {p['name']: _param_schema(p) for p in params},
                    'required': [p['name'] for p in params if p.get('required')],
                },
            },
        })
    tools.extend(BUILTIN_TOOLS)
    return tools


# ============================================================
# 危险动作确认令牌
# ============================================================
def make_confirm_token(action, args):
    """对 action+args 做 HMAC 签名，生成无状态确认令牌。"""
    payload = json.dumps({'action': action, 'args': args}, ensure_ascii=False, sort_keys=True)
    return hmac.new(_SECRET, payload.encode('utf-8'), hashlib.sha256).hexdigest()


def verify_confirm_token(action, args, token):
    return bool(token) and hmac.compare_digest(make_confirm_token(action, args), token)


# ============================================================
# 工具执行
# ============================================================
def execute_tool(name, args, conn, confirm_token=None):
    """
    执行工具（不经 HTTP）：action → run_action_core；function → run_function_core。
    返回 {"ok": bool, "data": ..., "error": ...}；
    危险动作未带 confirm_token 时返回 {"ok": False, "requires_confirm": True, ...}。
    """
    args = args or {}
    # 内置只读查询工具优先（不依赖元模型表）
    if name in BUILTIN_HANDLERS:
        try:
            return BUILTIN_HANDLERS[name](args, conn)
        except Exception as e:
            return {'ok': False, 'error': '查询失败：%s' % e}
    onto = ONT.load_ontology(conn)
    action_ids = {a['id'] for a in onto['action_types']}
    function_ids = {f['id'] for f in onto['functions']}

    if name in action_ids:
        if name in DANGEROUS_ACTIONS and not verify_confirm_token(name, args, confirm_token):
            return {
                'ok': False,
                'requires_confirm': True,
                'action': name,
                'args': args,
                'confirm_token': make_confirm_token(name, args),
                'error': '危险动作需要用户二次确认',
            }
        try:
            result = run_action_core(name, args, conn)
            conn.commit()
            return {'ok': True, 'data': result}
        except ActionError as e:
            conn.rollback()
            return {'ok': False, 'error': str(e)}
        except Exception as e:
            conn.rollback()
            return {'ok': False, 'error': '动作执行失败：%s' % e}
    if name in function_ids:
        try:
            return {'ok': True, 'data': run_function_core(name, args, conn)}
        except ActionError as e:
            return {'ok': False, 'error': str(e)}
        except Exception as e:
            return {'ok': False, 'error': '函数执行失败：%s' % e}
    return {'ok': False, 'error': '未知工具：%s' % name}

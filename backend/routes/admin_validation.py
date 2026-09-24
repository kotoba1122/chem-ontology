# -*- coding: utf-8 -*-
"""
本体元模型校验层（从 ontology_admin.py 拆出）

    _TABLES            4 张定义表的 CRUD 配置
    validate_id        id 形态校验
    validate_handler   handler 三形态校验（builtin / sql / http）
    is_builtin         内置元模型判定（保护不被删/乱改）
    _row_out           DB 行 → API 输出（JSON 列反序列化）
"""
import json
import os
import re
from urllib.parse import urlparse

from backend.routes.legacy_ontology import FUNCTION_HANDLERS
from backend.agent.action_handlers import ACTION_HANDLERS
import ontology as ONT

_ID_RE = re.compile(r'^[a-z][a-z0-9_\-]{1,39}$')
_PROP_NAME_RE = re.compile(r'^[a-zA-Z_一-龥][\w一-龥]{0,39}$')
_SQL_START_RE = re.compile(r'^\s*(INSERT|UPDATE|SELECT)\b', re.I)
_SQL_FORBIDDEN_RE = re.compile(r'(;|--|/\*|\*/|\bDROP\b|\bALTER\b|\bCREATE\b|\bTRUNCATE\b)', re.I)
_PRIVATE_HOST_RE = re.compile(r'^(localhost|127\.|10\.|192\.168\.|169\.254\.)', re.I)


# ============================================================
# 通用 CRUD 配置（4 张定义表共用）
# ============================================================
_TABLES = {
    'object-types': {
        'table': 'object_type_defs',
        # 允许写入的列；props_json 由 props 字段序列化而来
        'cols': ['label', 'is_root', 'parent_id', 'description', 'table_name'],
        'json_cols': {'props': 'props_json'},
        'handler_kind': None,
    },
    'link-types': {
        'table': 'link_type_defs',
        'cols': ['label', 'from_type', 'to_type', 'description'],
        'json_cols': {'props': 'props_json'},
        'handler_kind': None,
    },
    'action-types': {
        'table': 'action_type_defs',
        'cols': ['label', 'target_type', 'description'],
        'json_cols': {'params': 'params_json', 'handler': 'handler_json'},
        'handler_kind': 'action',
    },
    'functions': {
        'table': 'function_defs',
        'cols': ['label', 'description', 'needs_rdkit'],
        'json_cols': {'params': 'params_json', 'handler': 'handler_json'},
        'handler_kind': 'function',
    },
}


# ============================================================
# 校验
# ============================================================
def validate_id(id_):
    if not id_ or not _ID_RE.match(id_ or ''):
        return 'id 必须匹配 ^[a-z][a-z0-9_\\-]{1,39}$'
    return None


def _check_sql(sql, errs, field='template'):
    """SQL 模板安全校验：限定语句类型，禁危险关键字。"""
    if not sql or not _SQL_START_RE.match(sql):
        errs.append('%s 只允许 INSERT/UPDATE/SELECT 开头' % field)
        return
    m = _SQL_FORBIDDEN_RE.search(sql)
    if m:
        errs.append('%s 含被禁止的内容：%s' % (field, m.group(0)))


def _check_http_url(url, errs):
    """URL 校验：必须 http(s)；默认禁止内网地址。"""
    u = urlparse(url or '')
    if u.scheme not in ('http', 'https') or not u.hostname:
        errs.append('http handler 的 url 必须是 http(s) 地址')
        return
    allow_private = os.environ.get('LLM_HTTP_ALLOW_PRIVATE', '0') == '1'
    if not allow_private and _PRIVATE_HOST_RE.match(u.hostname):
        errs.append('禁止访问内网地址：%s（可在 .env 设 LLM_HTTP_ALLOW_PRIVATE=1 放开）' % u.hostname)


def validate_handler(handler, kind, errs):
    """handler 三形态校验。kind: 'action' | 'function'（决定 builtin 注册表）。"""
    if not isinstance(handler, dict):
        errs.append('handler_json 必须是对象')
        return
    htype = handler.get('type')
    if htype not in ('builtin', 'sql', 'http'):
        errs.append('handler.type 必须是 builtin / sql / http 之一')
        return
    if htype == 'builtin':
        registry = ACTION_HANDLERS if kind == 'action' else FUNCTION_HANDLERS
        name = handler.get('name')
        if name not in registry:
            errs.append('builtin handler 的 name 必须是已注册执行体：%s' % '/'.join(sorted(registry)))
    elif htype == 'sql':
        _check_sql(handler.get('template'), errs)
        for i, sub in enumerate(handler.get('post') or []):
            _check_sql(sub.get('sql'), errs, 'post[%d].sql' % i)
    elif htype == 'http':
        _check_http_url(handler.get('url'), errs)


def _row_out(row, cfg):
    """DB 行 → API 输出：JSON 列反序列化回对象。"""
    d = dict(row)
    for api_field, col in cfg['json_cols'].items():
        try:
            d[api_field] = json.loads(d[col]) if d.get(col) else ([] if api_field == 'params' or api_field == 'props' else {})
        except Exception:
            d[api_field] = [] if api_field in ('params', 'props') else {}
        d.pop(col, None)
    return d


def _validate_props(props, errs):
    """object_type.props_json 字段校验：{name,label,data_type,required,default,enum?}。"""
    if not isinstance(props, list):
        errs.append('props 必须是数组')
        return
    for i, p in enumerate(props):
        if not isinstance(p, dict):
            errs.append('props[%d] 必须是对象' % i)
            continue
        name = p.get('name') or ''
        if not _PROP_NAME_RE.match(name):
            errs.append('props[%d].name「%s」不合法（字母/下划线/中文开头，≤40 字符）' % (i, name))
        if p.get('data_type') and p['data_type'] not in ONT.DATA_TYPES:
            errs.append('props[%d].data_type 必须是：%s' % (i, '/'.join(ONT.DATA_TYPES)))


def _existing_object_ids(conn):
    """已存在的 object_type id 集合（含内置 'molecule' 等）。"""
    return {o['id'] for o in ONT.load_ontology(conn)['object_types']}


_BUILTIN_SETS = {
    'object-types': lambda: {o['id'] for o in ONT.DEFAULT_OBJECT_TYPES},
    'link-types': lambda: {l['id'] for l in ONT.DEFAULT_LINK_TYPES},
    'action-types': lambda: {a['id'] for a in ONT.DEFAULT_ACTION_TYPES},
    'functions': lambda: {f['id'] for f in ONT.DEFAULT_FUNCTIONS},
}


def is_builtin(resource, pid):
    return pid in _BUILTIN_SETS[resource]()


def validate_body(resource, body, errs, is_create, conn=None):
    cfg = _TABLES[resource]
    if is_create:
        e = validate_id((body.get('id') or '').strip())
        if e:
            errs.append(e)
    if cfg['handler_kind'] and 'handler' in body:
        validate_handler(body.get('handler'), cfg['handler_kind'], errs)
    # Task 9 校验加强
    if resource == 'object-types' and 'props' in body:
        _validate_props(body.get('props'), errs)
    if conn is not None and resource == 'link-types':
        ids = _existing_object_ids(conn) | {'molecule'}
        for f in ('from_type', 'to_type'):
            if f in body and body[f] not in ids:
                errs.append('%s 必须引用已存在的 object_type.id：%s 不存在' % (f, body[f]))
    if conn is not None and resource == 'action-types' and 'target_type' in body:
        ids = _existing_object_ids(conn)
        if body['target_type'] and body['target_type'] not in ids:
            errs.append('target_type 必须引用已存在的 object_type.id：%s 不存在' % body['target_type'])

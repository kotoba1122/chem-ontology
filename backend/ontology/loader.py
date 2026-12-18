# -*- coding: utf-8 -*-
"""
元模型加载（从 ontology.py 拆出）：优先读 DB meta 表，表空回落到 DEFAULT_* 常量

    load_ontology(conn)     → {"object_types", "link_types", "action_types", "functions"}
    build_descriptor(conn)  组装机器可读的本体描述（供前端与外部 agent 发现）
"""
import json

from backend.ontology.defaults import (
    DATA_TYPES, DEFAULT_OBJECT_TYPES, DEFAULT_LINK_TYPES,
    DEFAULT_ACTION_TYPES, DEFAULT_FUNCTIONS,
)
from backend.ontology.rdkit import HAVE_RDKIT


def _loads(text, default):
    """JSON 反序列化，失败时返回默认值。"""
    if not text:
        return default
    try:
        return json.loads(text)
    except Exception:
        return default


def load_ontology(conn):
    """从 meta 表加载本体元模型；4 张表任一张为空则用对应的 DEFAULT_* 回落。"""
    def _fetch(table):
        try:
            return [dict(r) for r in conn.execute('SELECT * FROM %s' % table)]
        except Exception:
            return []  # 表不存在（旧库）时按空表处理

    # 对象类型：DB 列 is_root/parent_id/table_name 映射回 root/parent/table
    rows = _fetch('object_type_defs')
    if rows:
        object_types = [{
            'id': r['id'], 'label': r['label'], 'root': bool(r['is_root']),
            'parent': r['parent_id'], 'table': r['table_name'],
            'props': _loads(r['props_json'], []),
            'description': r['description'] or '',
            **{k:v for k,v in _loads(r.get('semantic_json'), {}).items() if k!='label'},
        } for r in rows]
    else:
        object_types = DEFAULT_OBJECT_TYPES

    # 链接类型：DB 列 from_type/to_type 映射回 from/to
    rows = _fetch('link_type_defs')
    if rows:
        link_types = [{
            'id': r['id'], 'label': r['label'], 'from': r['from_type'], 'to': r['to_type'],
            'props': _loads(r['props_json'], []),
            'description': r['description'] or '',
            **{k:v for k,v in _loads(r.get('semantic_json'), {}).items() if k!='label'},
        } for r in rows]
    else:
        link_types = DEFAULT_LINK_TYPES

    # 动作类型：params_json → list，handler_json → dict
    rows = _fetch('action_type_defs')
    if rows:
        action_types = [{
            'id': r['id'], 'label': r['label'], 'target': r['target_type'],
            'description': r['description'] or '',
            'params': _loads(r['params_json'], []),
            'handler': _loads(r['handler_json'], {'type': 'builtin', 'name': r['id']}),
            **{k:v for k,v in _loads(r.get('semantic_json'), {}).items() if k!='label'},
        } for r in rows]
    else:
        action_types = DEFAULT_ACTION_TYPES

    # 函数：params_json → list，handler_json → dict
    rows = _fetch('function_defs')
    if rows:
        functions = [{
            'id': r['id'], 'label': r['label'], 'description': r['description'] or '',
            'params': _loads(r['params_json'], []),
            'handler': _loads(r['handler_json'], {'type': 'builtin', 'name': r['id']}),
            'needs_rdkit': bool(r['needs_rdkit']),
            **{k:v for k,v in _loads(r.get('semantic_json'), {}).items() if k!='label'},
        } for r in rows]
    else:
        functions = DEFAULT_FUNCTIONS

    return {
        'object_types': object_types,
        'link_types': link_types,
        'action_types': action_types,
        'functions': functions,
    }


def build_descriptor(conn):
    """组装机器可读的本体描述（供前端「本体 Schema」与外部 agent 发现）。"""
    onto = load_ontology(conn)
    prop_defs = [dict(r) for r in conn.execute(
        'SELECT prop_key, group_name, data_type, unit, built_in, semantic_json FROM property_defs ORDER BY group_name, prop_key')]
    for prop in prop_defs: prop.update(_loads(prop.pop('semantic_json'),{}))
    from backend.ontology.semantic_defs import descriptors
    return {
        'name': 'chem-ontology',
        'version': 3,
        **descriptors(),
        'rdkit': HAVE_RDKIT,
        'object_types': onto['object_types'],
        'interfaces': [{'id': 'typed-property', 'label': '强类型属性',
                        'data_types': DATA_TYPES, 'applies_to': '所有对象'}],
        'link_types': onto['link_types'],
        'property_types': prop_defs,
        'action_types': onto['action_types'],
        'functions': [dict(f, available=(not f.get('needs_rdkit') or HAVE_RDKIT))
                      for f in onto['functions']],
    }

# -*- coding: utf-8 -*-
"""
本体元模型管理后台（Task 3）：4 类定义的 REST CRUD，用户全程不写 Python。

    GET/POST/PUT/DELETE  /api/admin/object-types
    GET/POST/PUT/DELETE  /api/admin/link-types
    GET/POST/PUT/DELETE  /api/admin/action-types
    GET/POST/PUT/DELETE  /api/admin/functions
    GET  /api/admin/ontology/full       一次性导出 4 类定义
    POST /api/admin/ontology/validate   试校验一份 ontology 定义（不落库）
    POST /api/admin/action-types/preview handler → OpenAI tools schema 预览

校验逻辑在 admin_validation.py；所有写操作落 log_activity。
"""
import json
import sqlite3

from flask import request, g

from app import app, ok, fail, now_str, log_activity
from backend.core.db import get_db
from backend.routes.admin_validation import (
    _TABLES, _row_out, _validate_props, _existing_object_ids, is_builtin,
    validate_id, validate_handler, validate_body,
)
from backend.agent.tools import _param_schema


def _list_view(resource):
    cfg = _TABLES[resource]
    conn = get_db(g.project_id)
    rows = [_row_out(r, cfg) for r in conn.execute('SELECT * FROM %s ORDER BY created_at, id' % cfg['table'])]
    for row in rows: row['is_builtin']=is_builtin(resource,row['id'])
    conn.close()
    return ok(rows)


def _create_view(resource):
    cfg = _TABLES[resource]
    body = request.json or {}
    if resource=='object-types': body.setdefault('table_name','semantic_objects')
    errs = []
    conn = get_db(g.project_id)
    try:
        validate_body(resource, body, errs, is_create=True, conn=conn)
        if errs:
            return fail('；'.join(errs), 422)
        pid = body['id'].strip()
        cols, vals = ['id', 'created_at'], [pid, now_str()]
        for c in cfg['cols']:
            if c in body:
                cols.append(c)
                vals.append(body[c])
        for api_field, col in cfg['json_cols'].items():
            cols.append(col)
            vals.append(json.dumps(body.get(api_field) or ([] if api_field in ('params', 'props') else {}),
                                   ensure_ascii=False))
        conn.execute('INSERT INTO %s(%s) VALUES(%s)' % (
            cfg['table'], ','.join(cols), ','.join('?' * len(cols))), vals)
        conn.commit()
        log_activity(conn, 'admin', cfg['table'], 0, '新建定义 %s/%s' % (cfg['table'], pid))
        conn.commit()
    except sqlite3.IntegrityError:
        return fail('id 已存在：%s' % pid, 409)
    finally:
        conn.close()
    return ok({'id': pid})


def _update_view(resource, pid):
    cfg = _TABLES[resource]
    body = request.json or {}
    conn = get_db(g.project_id)
    try:
        if not conn.execute('SELECT 1 FROM %s WHERE id=?' % cfg['table'], (pid,)).fetchone():
            return fail('定义不存在：%s' % pid, 404)
        # 内置元模型保护：只允许改 label / description
        if is_builtin(resource, pid):
            extra = set(body.keys()) - {'label', 'description', 'semantic'}
            if extra:
                return fail('内置元模型 %s 只允许修改 label/description（被拒字段：%s）'
                            % (pid, '/'.join(sorted(extra))), 403)
        errs = []
        validate_body(resource, dict(body,id=pid), errs, is_create=False, conn=conn)
        if errs:
            return fail('；'.join(errs), 422)
        sets, vals = [], []
        for c in cfg['cols']:
            if c in body:
                sets.append('%s=?' % c)
                vals.append(body[c])
        for api_field, col in cfg['json_cols'].items():
            if api_field in body:
                if api_field=='semantic':
                    old=conn.execute('SELECT semantic_json FROM %s WHERE id=?' % cfg['table'],(pid,)).fetchone()
                    body[api_field]={**json.loads(old['semantic_json'] or '{}'),**body[api_field]}
                sets.append('%s=?' % col)
                vals.append(json.dumps(body[api_field], ensure_ascii=False))
        if sets:
            conn.execute('UPDATE %s SET %s WHERE id=?' % (cfg['table'], ','.join(sets)), vals + [pid])
            conn.commit()
            log_activity(conn, 'admin', cfg['table'], 0, '更新定义 %s/%s' % (cfg['table'], pid))
            conn.commit()
    finally:
        conn.close()
    return ok(True)


def _delete_view(resource, pid):
    cfg = _TABLES[resource]
    # 内置元模型禁止删除
    if is_builtin(resource, pid):
        return fail('内置元模型 %s 禁止删除' % pid, 403)
    conn = get_db(g.project_id)
    try:
        if resource=='object-types':
            used=conn.execute('SELECT 1 FROM semantic_objects WHERE type_id=? LIMIT 1',(pid,)).fetchone()
            referenced=conn.execute('SELECT 1 FROM link_type_defs WHERE from_type=? OR to_type=? LIMIT 1',(pid,pid)).fetchone()
            if used or referenced: return fail('对象类型已被实例或关系定义引用，不能删除',409)
        if resource=='link-types' and conn.execute('SELECT 1 FROM links WHERE link_type_id=? LIMIT 1',(pid,)).fetchone():
            return fail('关系类型已被实例引用，不能删除',409)
        cur = conn.execute('DELETE FROM %s WHERE id=?' % cfg['table'], (pid,))
        if cur.rowcount == 0:
            return fail('定义不存在：%s' % pid, 404)
        conn.commit()
        log_activity(conn, 'admin', cfg['table'], 0, '删除定义 %s/%s' % (cfg['table'], pid))
        conn.commit()
    finally:
        conn.close()
    return ok(True)


# 用工厂函数批量注册 4 组路由，endpoint 名需唯一
for _resource in _TABLES:
    app.add_url_rule('/api/admin/%s' % _resource, 'admin_list_%s' % _resource,
                     (lambda res: lambda: _list_view(res))(_resource), methods=['GET'])
    app.add_url_rule('/api/admin/%s' % _resource, 'admin_create_%s' % _resource,
                     (lambda res: lambda: _create_view(res))(_resource), methods=['POST'])
    app.add_url_rule('/api/admin/%s/<pid>' % _resource, 'admin_update_%s' % _resource,
                     (lambda res: lambda pid: _update_view(res, pid))(_resource), methods=['PUT'])
    app.add_url_rule('/api/admin/%s/<pid>' % _resource, 'admin_delete_%s' % _resource,
                     (lambda res: lambda pid: _delete_view(res, pid))(_resource), methods=['DELETE'])


# ============================================================
# Task 9：全量导出 / 试校验 / handler 实时预览
# ============================================================
@app.get('/api/admin/ontology/full')
def admin_ontology_full():
    """一次性返回 4 类定义（JSON 列已反序列化，含字段 schema）。"""
    conn = get_db(g.project_id)
    try:
        data = {}
        for resource, cfg in _TABLES.items():
            key = resource.replace('-', '_')  # object-types → object_types
            data[key] = [_row_out(r, cfg) for r in conn.execute(
                'SELECT * FROM %s ORDER BY created_at, id' % cfg['table'])]
        return ok(data)
    finally:
        conn.close()


@app.post('/api/admin/ontology/validate')
def admin_ontology_validate():
    """试校验一份 ontology 定义（不落库），返回错误列表。"""
    body = request.json or {}
    errors = []
    conn = get_db(g.project_id)
    try:
        # 引用检查基于「既有类型 + 本次提交的类型」的并集
        submitted_ids = {o.get('id') for o in (body.get('object_types') or []) if o.get('id')}
        known_ids = _existing_object_ids(conn) | submitted_ids | {'molecule'}
        for o in body.get('object_types') or []:
            errs = []
            e = validate_id((o.get('id') or '').strip())
            if e:
                errs.append(e)
            if 'props' in o:
                _validate_props(o.get('props'), errs)
            errors.extend('[object_types:%s] %s' % (o.get('id') or '?', e2) for e2 in errs)
        for l in body.get('link_types') or []:
            errs = []
            e = validate_id((l.get('id') or '').strip())
            if e:
                errs.append(e)
            for f in ('from_type', 'to_type'):
                if l.get(f) and l[f] not in known_ids:
                    errs.append('%s 引用了不存在的 object_type：%s' % (f, l[f]))
            errors.extend('[link_types:%s] %s' % (l.get('id') or '?', e2) for e2 in errs)
        for a in body.get('action_types') or []:
            errs = []
            e = validate_id((a.get('id') or '').strip())
            if e:
                errs.append(e)
            if a.get('target_type') and a['target_type'] not in known_ids:
                errs.append('target_type 引用了不存在的 object_type：%s' % a['target_type'])
            if 'handler' in a:
                validate_handler(a.get('handler'), 'action', errs)
            errors.extend('[action_types:%s] %s' % (a.get('id') or '?', e2) for e2 in errs)
        for f_ in body.get('functions') or []:
            errs = []
            e = validate_id((f_.get('id') or '').strip())
            if e:
                errs.append(e)
            if 'handler' in f_:
                validate_handler(f_.get('handler'), 'function', errs)
            errors.extend('[functions:%s] %s' % (f_.get('id') or '?', e2) for e2 in errs)
    finally:
        conn.close()
    return ok({'valid': not errors, 'errors': errors})


@app.post('/api/admin/action-types/preview')
def admin_action_preview():
    """handler 实时预览：返回该动作转成 OpenAI tools schema 的 JSON 表示，供 UI 展示。"""
    body = request.json or {}
    handler = body.get('handler_json') or body.get('handler') or {}
    errs = []
    validate_handler(handler, 'action', errs)
    if errs:
        return fail('；'.join(errs), 422)
    params = body.get('params') or []
    schema = {
        'type': 'function',
        'function': {
            'name': body.get('id') or 'custom-action',
            'description': '%s | %s' % (body.get('label') or '', body.get('description') or ''),
            'parameters': {
                'type': 'object',
                'properties': {p['name']: _param_schema(p) for p in params if p.get('name')},
                'required': [p['name'] for p in params if p.get('required') and p.get('name')],
            },
        },
    }
    return ok(schema)

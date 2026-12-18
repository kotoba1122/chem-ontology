# -*- coding: utf-8 -*-
"""
本体校验逻辑（从 ontology.py 拆出）

    validate_value(data_type, value)  强类型属性值校验（Interfaces：TypedProperty）
    validate_params(spec, body)       动作类型入参校验（治理规则）
"""
import datetime
import json
import re
import math

_RE_DATE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
_RE_URL = re.compile(r'^https?://', re.I)


def validate_value(data_type, value):
    """按 data_type 校验属性值。返回错误列表，空列表 = 通过。"""
    errs = []
    v = '' if value is None else str(value).strip()
    if data_type not in (None, 'text', 'number', 'range', 'bool', 'date', 'json', 'url'):
        return ['未知数据类型：%s' % data_type]
    if not v or data_type in (None, 'text'):
        return errs
    if data_type == 'number':
        try:
            if not math.isfinite(float(v)):
                raise ValueError()
        except ValueError:
            errs.append('值「%s」不是合法数字（类型 number）' % v)
    elif data_type == 'range':
        ok = False
        seg = re.split(r'[-~–—～]', v)
        if len(seg) == 2:
            try:
                float(seg[0]); float(seg[1]); ok = True
            except ValueError:
                pass
        if not ok:
            try:
                float(v); ok = True  # 单点值也接受
            except ValueError:
                pass
        if not ok:
            errs.append('值「%s」不是合法区间（类型 range，应为 数字-数字）' % v)
    elif data_type == 'bool':
        if v.lower() not in ('true', 'false', '0', '1', '是', '否', 'yes', 'no'):
            errs.append('值「%s」不是合法布尔值（类型 bool）' % v)
    elif data_type == 'date':
        if not _RE_DATE.match(v):
            errs.append('值「%s」不是合法日期（类型 date，应为 YYYY-MM-DD）' % v)
        else:
            try:
                datetime.date.fromisoformat(v)
            except ValueError:
                errs.append('日期「%s」不存在' % v)
    elif data_type == 'json':
        try:
            json.loads(v)
        except ValueError:
            errs.append('值不是合法 JSON（类型 json）')
    elif data_type == 'url':
        if not _RE_URL.match(v):
            errs.append('值「%s」不是合法 URL（类型 url）' % v)
    return errs


def validate_params(spec, body):
    """按动作声明校验入参，返回错误列表（空 = 通过）。对象存在性在执行体里查库。"""
    errs = []
    body = body or {}
    for p in spec['params']:
        name = p['name']
        v = body.get(name)
        missing = v is None or (isinstance(v, str) and not v.strip())
        if p.get('required') and missing:
            errs.append('缺少必填参数「%s」' % p['label'])
            continue
        if missing:
            continue
        t = p.get('type', 'string')
        if t == 'number':
            try:
                float(v)
                if not math.isfinite(float(v)):
                    raise ValueError()
            except (TypeError, ValueError):
                errs.append('参数「%s」应为数字' % p['label'])
        elif t == 'enum':
            if str(v) not in (p.get('enum') or []):
                errs.append('参数「%s」取值必须是：%s' % (p['label'], '/'.join(p.get('enum') or [])))
        elif t == 'list':
            if not isinstance(v, list):
                errs.append('参数「%s」应为数组' % p['label'])
        elif t == 'object:molecule' or t == 'object:property':
            if not isinstance(v, int):
                errs.append('参数「%s」应为对象 id（整数）' % p['label'])
    return errs

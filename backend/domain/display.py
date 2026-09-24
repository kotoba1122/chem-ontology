# -*- coding: utf-8 -*-
"""
统一显示名解析：display_name 是派生字段，不入库。

优先级：name_zh → name → name_en → formula → code（内部 ID 兜底）

API 响应层注入 display_name；内部关联仍用 id/code。
"""
import json
import re

from backend.domain.chemcalc import looks_like_smiles

# 内部 ID 形式（MOL-0001 / OBJ-xxx / LINK-xxx 等），仅用于判断 name 是否实为内部编号
_ID_LIKE = re.compile(r'^[A-Z]{2,6}-\d+$')


def parse_aliases(raw):
    """aliases 字段统一为 list[str]。兼容 JSON 数组字符串 / 逗号分隔 / list。"""
    if not raw:
        return []
    if isinstance(raw, (list, tuple)):
        return [str(a).strip() for a in raw if str(a or '').strip()]
    s = str(raw).strip()
    if not s:
        return []
    if s.startswith('['):
        try:
            arr = json.loads(s)
            if isinstance(arr, list):
                return [str(a).strip() for a in arr if str(a or '').strip()]
        except ValueError:
            pass
    return [a.strip() for a in re.split(r'[,，;；]', s) if a.strip()]


def display_name(row):
    """从 molecule 行（dict 或 sqlite3.Row 转 dict）计算显示名。"""
    if row is None:
        return ''
    get = row.get if isinstance(row, dict) else lambda k, d=None: row[k] if k in row.keys() else d
    for key in ('name_zh', 'name', 'name_en', 'formula'):
        v = (get(key) or '').strip()
        # name 若恰好是内部编号或 SMILES 原串（历史导入数据），跳过，继续往下找
        if v and key == 'name' and (_ID_LIKE.match(v) or looks_like_smiles(v)):
            continue
        if v:
            return v
    # formula 为空但有 SMILES：现算分子式（CC(=O)NCCC… → C13H19N3），绝不显示 SMILES
    smi = (get('smiles') or '').strip()
    if smi:
        from backend.domain.chemcalc import calc_formula
        f = calc_formula(smi)
        if f:
            return f
    return (get('code') or '').strip()


def inject_display(row):
    """在 API 返回的 dict 上注入 display_name 与 aliases 列表。返回同一 dict。"""
    if row is None:
        return row
    row['display_name'] = display_name(row)
    if 'aliases' in row:
        row['aliases'] = parse_aliases(row.get('aliases'))
    return row


def inject_display_list(rows):
    for r in rows:
        inject_display(r)
    return rows

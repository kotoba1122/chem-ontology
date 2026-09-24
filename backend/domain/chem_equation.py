# -*- coding: utf-8 -*-
"""
结构化化学方程式构建。

事实来源：links 表（reaction → molecule，link_type_id 区分角色，
props_json.coefficient 存化学计量系数，缺省 1）。
reactions.equation / original_equation 只负责规范化显示与保留原始输入，
不参与物不在这里重复存储。

输出 equation_struct：
{
  reactants: [{mol_id, formula, name, coefficient}],
  products:  [...],
  catalysts: [...],
  reagents:  [...],   # 试剂 + 溶剂
  conditions: str,
  yield_value: float|None,
  equation: str       # 规范化纯文本方程式，如 "2H2 + O2 → 2H2O"
                      # 下标排版由前端 chemFormula.ts 渲染
}
"""
import json

from backend.domain.chemcalc import calc_formula, looks_like_smiles

ROLE_OF_LINK = {
    'has_reactant': 'reactants',
    'has_product': 'products',
    'has_catalyst': 'catalysts',
    'has_reagent': 'reagents',
    'has_solvent': 'reagents',
}


def _coef(props_json):
    try:
        c = (json.loads(props_json) if props_json else {}).get('coefficient')
        c = float(c) if c is not None else 1.0
        if c <= 0 or c != c:  # 非法/NaN
            return 1.0
        return int(c) if c == int(c) else c
    except (ValueError, TypeError):
        return 1.0


def _fmt_coef(c):
    return '' if c == 1 else ('%g' % c)


def build_equation_struct(conn, reaction_row):
    """按反应行 + links 参与物构建结构化方程式。conn 可外部持有（不关闭）。"""
    rid = reaction_row['id'] if not isinstance(reaction_row, dict) else reaction_row['id']
    rows = conn.execute("""
        SELECT l.link_type_id AS role, l.props_json,
               m.id AS mol_id, m.formula, m.name, m.name_zh, m.name_en, m.code, m.smiles
        FROM links l JOIN molecules m ON m.id = l.to_id
        WHERE l.from_kind='reaction' AND l.from_id=? AND l.to_kind='molecule'
        ORDER BY l.id
    """, (rid,)).fetchall()

    struct = {'reactants': [], 'products': [], 'catalysts': [], 'reagents': []}
    for r in rows:
        group = ROLE_OF_LINK.get(r['role'])
        if not group:
            continue
        d = dict(r)
        # 分子式缺失时从 SMILES 现算；名称是 SMILES 原串时不可用作显示
        formula = (d['formula'] or '').strip() or calc_formula(d['smiles'])
        name = d['name_zh'] or d['name_en'] or ''
        if not name and d['name'] and not looks_like_smiles(d['name']):
            name = d['name']
        struct[group].append({
            'mol_id': d['mol_id'],
            'formula': formula,
            'name': name or formula or d['code'],
            'coefficient': _coef(r['props_json']),
        })

    def side(items):
        parts = []
        for it in items:
            label = it['formula'] or it['name']
            parts.append('%s%s' % (_fmt_coef(it['coefficient']), label))
        return ' + '.join(parts)

    left = side(struct['reactants'])
    right = side(struct['products'])
    equation = ''
    if left or right:
        equation = '%s → %s' % (left or '—', right or '—')

    struct['conditions'] = (reaction_row['conditions']
                            if isinstance(reaction_row, dict) else '') or ''
    struct['yield_value'] = reaction_row['yield_value'] if isinstance(reaction_row, dict) else None
    struct['equation'] = equation
    return struct

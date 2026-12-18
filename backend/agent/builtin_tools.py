# -*- coding: utf-8 -*-
"""
内置只读查询工具（从 tools.py 拆出）：不进元模型表，供 Agent 工具流直接调用

    search-molecules     关键词搜分子（中文名/英文名/别名/分子式/编号/SMILES/CAS/属性值）
    get-molecule-detail  分子详情（含自定义属性、标签、参与反应数）
    search-reactions     按专利号/来源/年份/收率/参与分子搜反应
"""

# ============================================================
# tools schema 声明
# ============================================================
BUILTIN_TOOLS = [
    {
        'type': 'function',
        'function': {
            'name': 'search-molecules',
            'description': '搜索分子 | 按关键词搜索库内分子：中文名/英文名/别名/分子式/编号(CODE)/SMILES/CAS/属性值，返回 id、显示名、分子式、分子量、分类',
            'parameters': {
                'type': 'object',
                'properties': {
                    'q': {'type': 'string', 'description': '搜索关键词，如 乙醇 / Ethanol / C2H6O / CCO'},
                    'limit': {'type': 'integer', 'description': '返回条数，默认 10，最大 50'},
                },
                'required': ['q'],
            },
        },
    },
    {
        'type': 'function',
        'function': {
            'name': 'search-reactions',
            'description': '搜索反应 | 按专利号(patent_id)、文献来源(source)、年份(year)、最低收率(yield_min)、'
                           '参与分子关键词(q)筛选库内反应，返回反应 id、方程式、收率、专利/来源/年份',
            'parameters': {
                'type': 'object',
                'properties': {
                    'q': {'type': 'string', 'description': '参与分子关键词（中文名/英文名/分子式/SMILES）'},
                    'patent_id': {'type': 'string', 'description': '专利号，如 US20230123456'},
                    'source': {'type': 'string', 'description': '文献来源关键词（期刊/专利族）'},
                    'year': {'type': 'integer', 'description': '年份，如 2023'},
                    'year_from': {'type': 'integer', 'description': '起始年份'},
                    'year_to': {'type': 'integer', 'description': '截止年份'},
                    'yield_min': {'type': 'number', 'description': '最低收率(%)'},
                    'limit': {'type': 'integer', 'description': '返回条数，默认 10，最大 50'},
                },
            },
        },
    },
    {
        'type': 'function',
        'function': {
            'name': 'get-molecule-detail',
            'description': '分子详情 | 按 id 取分子的全部属性（含自定义属性、标签、参与反应数）',
            'parameters': {
                'type': 'object',
                'properties': {
                    'molecule_id': {'type': 'integer', 'description': '分子对象 id（search-molecules 返回的 id）'},
                },
                'required': ['molecule_id'],
            },
        },
    },
]

BUILTIN_TOOL_NAMES = {t['function']['name'] for t in BUILTIN_TOOLS}


# ============================================================
# 执行体
# ============================================================
def _exec_search_molecules(args, conn):
    from backend.domain.display import inject_display_list
    q = (args.get('q') or '').strip()
    limit = min(50, max(1, int(args.get('limit') or 10)))
    if not q:
        return {'ok': False, 'error': 'q 不能为空'}
    like = '%%%s%%' % q.replace('%', '').replace('_', '')
    where = ('name_zh LIKE ? OR name_en LIKE ? OR name LIKE ? OR aliases LIKE ?'
             ' OR formula LIKE ? OR code LIKE ? OR smiles LIKE ? OR cas LIKE ?'
             ' OR EXISTS(SELECT 1 FROM properties p WHERE p.molecule_id=m.id'
             '           AND (p.prop_key LIKE ? OR p.prop_value LIKE ?))')
    rows = [dict(r) for r in conn.execute(
        'SELECT m.id, m.code, m.name, m.name_zh, m.name_en, m.aliases, m.formula,'
        ' m.smiles, m.mol_weight, m.category FROM molecules m WHERE ' + where +
        ' ORDER BY CASE WHEN m.name_zh=? OR m.name_en=? OR m.name=? OR m.formula=?'
        '              OR m.code=? THEN 0 ELSE 1 END, m.id LIMIT ?',
        (like,) * 10 + (q, q, q, q, q, limit)).fetchall()]
    inject_display_list(rows)
    return {'ok': True, 'data': {'total': len(rows), 'items': rows}}


def _exec_get_molecule_detail(args, conn):
    from backend.domain.display import inject_display
    mid = args.get('molecule_id')
    r = conn.execute('SELECT * FROM molecules WHERE id=?', (mid,)).fetchone()
    if not r:
        return {'ok': False, 'error': '分子不存在：%s' % mid}
    mol = inject_display(dict(r))
    mol['aliases'] = mol.get('aliases') or []
    mol['tags'] = [t['name'] for t in conn.execute(
        'SELECT t.name FROM molecule_tags mt JOIN tags t ON t.id=mt.tag_id'
        ' WHERE mt.molecule_id=?', (mid,))]
    mol['properties'] = [dict(p) for p in conn.execute(
        'SELECT id, prop_key, prop_value, unit, group_name, source, data_type, updated_at FROM properties'
        ' WHERE molecule_id=? ORDER BY group_name, sort_order, id', (mid,))]
    try:
        mol['reaction_count'] = conn.execute(
            "SELECT COUNT(*) c FROM links WHERE to_kind='molecule' AND to_id=?"
            " AND from_kind='reaction'", (mid,)).fetchone()['c']
    except Exception:
        mol['reaction_count'] = 0
    return {'ok': True, 'data': mol}


def _exec_search_reactions(args, conn):
    """按专利号/来源/年份/收率/参与分子筛选反应（reactions ⨝ sources via links）。"""
    limit = min(50, max(1, int(args.get('limit') or 10)))
    where, args_l = [], []
    if args.get('patent_id'):
        where.append("EXISTS(SELECT 1 FROM links l JOIN sources s ON s.id=l.to_id"
                     " WHERE l.from_kind='reaction' AND l.to_kind='source'"
                     " AND l.from_id=r.id AND l.link_type_id='from_source'"
                     " AND s.patent_id LIKE ?)")
        args_l.append('%%%s%%' % args['patent_id'])
    if args.get('source'):
        where.append("EXISTS(SELECT 1 FROM links l JOIN sources s ON s.id=l.to_id"
                     " WHERE l.from_kind='reaction' AND l.to_kind='source'"
                     " AND l.from_id=r.id AND l.link_type_id='from_source'"
                     " AND s.source LIKE ?)")
        args_l.append('%%%s%%' % args['source'])
    if args.get('year'):
        where.append('r.year=?')
        args_l.append(int(args['year']))
    if args.get('year_from'):
        where.append('r.year>=?')
        args_l.append(int(args['year_from']))
    if args.get('year_to'):
        where.append('r.year<=?')
        args_l.append(int(args['year_to']))
    if args.get('yield_min') is not None:
        where.append('CAST(r.yield_value AS REAL)>=?')
        args_l.append(float(args['yield_min']))
    if (args.get('q') or '').strip():
        like = '%%%s%%' % args['q'].strip()
        where.append("EXISTS(SELECT 1 FROM links l JOIN molecules m ON m.id=l.to_id"
                     " WHERE l.from_kind='reaction' AND l.to_kind='molecule'"
                     " AND l.from_id=r.id AND (m.name_zh LIKE ? OR m.name_en LIKE ?"
                     " OR m.name LIKE ? OR m.formula LIKE ? OR m.smiles LIKE ?))")
        args_l += [like] * 5
    if not where:
        return {'ok': False, 'error': '请至少提供一个筛选条件（q/patent_id/source/year/yield_min）'}
    rows = [dict(x) for x in conn.execute(
        'SELECT r.id, r.equation, r.yield_value, r.year, r.confidence'
        ' FROM reactions r WHERE ' + ' AND '.join(where) +
        ' ORDER BY r.id DESC LIMIT ?', args_l + [limit]).fetchall()]
    for row in rows:
        src = conn.execute(
            "SELECT s.source, s.patent_id, s.year FROM links l"
            " JOIN sources s ON s.id=l.to_id"
            " WHERE l.from_kind='reaction' AND l.to_kind='source' AND l.from_id=?"
            " AND l.link_type_id='from_source' LIMIT 1", (row['id'],)).fetchone()
        if src:
            row['source'], row['patent_id'] = src['source'], src['patent_id']
            row['source_year'] = src['year']
    return {'ok': True, 'data': {'total': len(rows), 'items': rows}}


BUILTIN_HANDLERS = {
    'search-molecules': _exec_search_molecules,
    'get-molecule-detail': _exec_get_molecule_detail,
    'search-reactions': _exec_search_reactions,
}

# -*- coding: utf-8 -*-
"""
反应导入存储层（从 reaction_import.py 拆出）：分子/模板/来源的去重存取 + links 建立

去重规则：
  分子  —— 优先 RDKit canonical SMILES；无 RDKit 或解析失败用原始 SMILES 字符串
  模板  —— template_hash；来源 —— (source, patent_id)
分子索引一次性建在内存里，未命中走 O(1) 字典，避免逐行全表扫描（O(n²)）。
"""
from backend.core.db import now_str  # noqa: F401  兼容旧引用
from backend.importers.reaction_parse import canonical_smiles, md5_text


def _next_code(conn, prefix, table):
    """生成 MOL-0007 式编号（与 app.py next_code 同规则：用 MAX(id)，避免删除后撞号）。"""
    row = conn.execute('SELECT MAX(id) m FROM %s' % table).fetchone()
    return '%s-%04d' % (prefix, (row['m'] or 0) + 1)


def build_mol_index(conn, rdkit_mode):
    """启动时一次性建分子索引：raw SMILES→id 与 canonical SMILES→id。"""
    raw, canon = {}, {}
    for r in conn.execute("SELECT id, smiles FROM molecules WHERE smiles != ''"):
        raw.setdefault(r['smiles'], r['id'])
        c = canonical_smiles(r['smiles'], rdkit_mode)
        if c:
            canon.setdefault(c, r['id'])
    return {'raw': raw, 'canon': canon}


def get_or_create_molecule(conn, smiles, category, ts, cache, stats, rdkit_mode, index):
    """按 canonical SMILES 去重取分子 id；不存在则新建。cache: canonical→id。"""
    can = canonical_smiles(smiles, rdkit_mode)
    key = can or smiles
    if key in cache:
        stats['molecules_reused'] += 1
        return cache[key]
    # 库内查找：先精确 smiles 命中，再 canonical 比对（均走内存索引 O(1)）
    mid = index['raw'].get(key) or index['raw'].get(smiles)
    if mid is None and can:
        mid = index['canon'].get(can)
    if mid is not None:
        cache[key] = mid
        stats['molecules_reused'] += 1
        return mid
    code = _next_code(conn, 'MOL', 'molecules')
    # 名称/分子式：优先 RDKit 算出的分子式（如 C13H19N3），
    # 绝不把 SMILES 原串存成 name 让用户看到（历史数据由迁移回填修正）
    from backend.domain.chemcalc import calc_formula, calc_mol_weight
    formula = calc_formula(can or smiles)
    name = formula or ((smiles[:40] + '…') if len(smiles) > 40 else smiles)
    cur = conn.execute(
        'INSERT INTO molecules(code,name,formula,smiles,inchi,cas,mol_weight,category,status,created_at,updated_at)'
        ' VALUES(?,?,?,?,?,?,?,?,?,?,?)',
        (code, name, formula, smiles, '', '', calc_mol_weight(can or smiles),
         category, 'active', ts, ts))
    cache[key] = cur.lastrowid
    # 新分子同步进索引，后续行 O(1) 复用
    index['raw'][smiles] = cur.lastrowid
    index['raw'][key] = cur.lastrowid
    if can:
        index['canon'][can] = cur.lastrowid
    stats['molecules_new'] += 1
    return cur.lastrowid


def peek_molecule(conn, smiles, cache, stats, rdkit_mode, index):
    """dry_run 用：只探测分子是否已存在，不写入。"""
    can = canonical_smiles(smiles, rdkit_mode)
    key = can or smiles
    if key in cache:
        stats['molecules_reused'] += 1
        return
    if key in index['raw'] or smiles in index['raw'] or (can and can in index['canon']):
        cache[key] = 1
        stats['molecules_reused'] += 1
        return
    cache[key] = -1  # 占位：同一 canonical 的后续行计为复用
    stats['molecules_new'] += 1


def get_or_create_template(conn, retro_template, template_hash, ts, cache, stats, dry=False):
    if not retro_template and not template_hash:
        return None
    key = template_hash or retro_template
    if key in cache:
        # 干跑占位（负值）命中：这些行在真实提交时会复用同一个新建模板
        if cache[key] > 0 or cache[key] == -1:
            stats['templates_reused'] += 1
        else:
            stats['templates_new'] += 1
        return cache[key]
    row = None
    if template_hash:
        row = conn.execute('SELECT id FROM templates WHERE template_hash=?', (template_hash,)).fetchone()
    if row is None and retro_template:
        row = conn.execute('SELECT id FROM templates WHERE retro_template=?', (retro_template,)).fetchone()
    if row:
        cache[key] = row['id']
        stats['templates_reused'] += 1
        return row['id']
    if dry:
        cache[key] = -1  # 干跑占位
        stats['templates_new'] += 1
        return None
    cur = conn.execute(
        'INSERT INTO templates(retro_template, template_hash, created_at) VALUES(?,?,?)',
        (retro_template, template_hash or md5_text(retro_template), ts))
    cache[key] = cur.lastrowid
    stats['templates_new'] += 1
    return cur.lastrowid


def get_or_create_source(conn, source, patent_id, year, ts, cache, stats, dry=False):
    if not source and not patent_id:
        return None
    key = (source or '', patent_id or '')
    if key in cache:
        if cache[key] > 0 or cache[key] == -1:
            stats['sources_reused'] += 1
        else:
            stats['sources_new'] += 1
        return cache[key]
    row = conn.execute(
        'SELECT id FROM sources WHERE source=? AND patent_id=?', key).fetchone()
    if row:
        cache[key] = row['id']
        stats['sources_reused'] += 1
        return row['id']
    if dry:
        cache[key] = -1  # 干跑占位
        stats['sources_new'] += 1
        return None
    cur = conn.execute(
        'INSERT INTO sources(source, patent_id, year, created_at) VALUES(?,?,?,?)',
        (source or '', patent_id or '', year, ts))
    cache[key] = cur.lastrowid
    stats['sources_new'] += 1
    return cur.lastrowid


def link(conn, from_id, to_id, link_type_id, from_kind, to_kind, ts, stats):
    """建 links（幂等）；返回是否新增。"""
    cur = conn.execute(
        'INSERT OR IGNORE INTO links(from_id,to_id,link_type_id,props_json,remark,'
        ' from_kind,to_kind,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)',
        (from_id, to_id, link_type_id, '{}', '', from_kind, to_kind, ts, ts))
    if cur.rowcount:
        stats['links_new'] += 1
        return True
    return False

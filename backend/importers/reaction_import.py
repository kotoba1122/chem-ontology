# -*- coding: utf-8 -*-
"""
方案 B：反应级数据导入核心（val.csv 格式）——提交编排层。

本模块不依赖 Flask，供两处复用：
  - backend/routes/reaction_import_routes.py 的 /api/import/reactions/* 路由
  - 项目根目录 import_reactions.py 命令行脚本

字段映射（列名固定，无需用户 mapping）：
  reactants / products / reagents → 按 '.' 拆分成分子 SMILES 列表
      reagents 分类：含 Pd/Pt/Ni/Cu 等金属 → 催化剂（has_catalyst）
                     命中内置溶剂表 → 溶剂（has_solvent）；其余 → 试剂（has_reagent）
  source, ID, year               → sources 表（source + patent_id 去重）
  retro_template, template_hash  → templates 表（template_hash 去重）
  original_rxn / canonical_rxn / reaction_hash / Yield / year 等 → reactions 表

关系统一走 links 表（from_kind='reaction'），不重复存外键。
写操作按 batch_size（默认 1000）批量 commit；单行失败记入 errors 不中断。

解析在 reaction_parse.py，存取在 reaction_store.py；此处 re-export 常用函数保持旧调用不破。
"""
from backend.core.db import now_str
from backend.importers.reaction_parse import (  # noqa: F401  re-export（CLI / 路由层沿用旧路径）
    parse_reaction_csv, split_smiles_field, classify_reagent,
    canonical_smiles, md5_text, to_float, to_int,
)
from backend.importers.reaction_store import (
    build_mol_index, get_or_create_molecule, peek_molecule,
    get_or_create_template, get_or_create_source, link,
)

# 兼容旧私有名引用（如脚本或测试用了 RI._canonical）
_canonical = canonical_smiles


def commit_reaction_rows(conn, rows, rdkit_mode='auto', batch_size=1000, dry_run=False,
                         progress_cb=None):
    """
    逐行写入反应数据。单行失败记 errors 不中断；每 batch_size 行 commit 一次。
    dry_run=True 时只统计不写入（最后整体回滚）。
    progress_cb(done, total) 可选，批量 commit 点上报进度（供任务机制使用）。
    返回 stats dict。
    """
    stats = {
        'molecules_new': 0, 'molecules_reused': 0,
        'reactions_new': 0, 'reactions_dup': 0,
        'templates_new': 0, 'templates_reused': 0,
        'sources_new': 0, 'sources_reused': 0,
        'links_new': 0, 'errors': [],
    }
    mol_cache, tpl_cache, src_cache = {}, {}, {}
    rxn_cache = {}
    mol_index = build_mol_index(conn, rdkit_mode)
    ts = now_str()

    for i, row in enumerate(rows):
        row_no = row.get('_row_no', i + 2)
        # Per-row savepoint plus cache restoration: a failed row must not leak IDs
        # or counters into later rows and the enclosing batch commit.
        snapshot = ({k: v for k, v in stats.items() if k != 'errors'},
                    dict(mol_cache), dict(tpl_cache), dict(src_cache), dict(rxn_cache),
                    {k: dict(v) for k, v in mol_index.items()})
        if not conn.in_transaction:
            conn.execute('BEGIN')
        released = False
        conn.execute('SAVEPOINT import_row')
        try:
            if not row.get('reactants') or not row.get('products'):
                raise ValueError('反应物和生成物不能为空')
            rxn_hash = (row.get('reaction_hash') or '').strip()
            if not rxn_hash:
                raw_rxn = row.get('canonical_rxn') or row.get('original_rxn')
                if not raw_rxn:
                    raise ValueError('reaction_hash / canonical_rxn / original_rxn 均为空')
                rxn_hash = md5_text(raw_rxn)

            if rxn_hash in rxn_cache:
                rxn_id = rxn_cache[rxn_hash]
                stats['reactions_dup'] += 1
            else:
                exist = conn.execute(
                    'SELECT id FROM reactions WHERE reaction_hash=?', (rxn_hash,)).fetchone()
                if exist:
                    rxn_id = exist['id']
                    stats['reactions_dup'] += 1
                else:
                    if dry_run:
                        rxn_id = -1  # 干跑占位
                    else:
                        cur = conn.execute(
                            'INSERT INTO reactions(original_rxn,mapped_rxn,canonical_rxn,'
                            ' canonical_rxn_with_fragment_info,reaction_hash,confidence,'
                            ' yield_value,selectivity,outcomes,labels,year,created_at,updated_at)'
                            ' VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                            (row.get('original_rxn') or '', row.get('mapped_rxn') or '',
                             row.get('canonical_rxn') or '',
                             row.get('canonical_rxn_with_fragment_info') or '',
                             rxn_hash, to_float(row.get('confidence')),
                             to_float(row.get('Yield')),
                             row.get('selectivity') or '', row.get('outcomes') or '',
                             row.get('labels') or '', to_int(row.get('year')), ts, ts))
                        rxn_id = cur.lastrowid
                    stats['reactions_new'] += 1
                rxn_cache[rxn_hash] = rxn_id

            # 模板 / 来源
            tpl_id = get_or_create_template(
                conn, row.get('retro_template') or '', row.get('template_hash') or '',
                ts, tpl_cache, stats, dry=dry_run)
            src_id = get_or_create_source(
                conn, row.get('source') or '', row.get('ID') or '',
                to_int(row.get('year')), ts, src_cache, stats, dry=dry_run)

            if dry_run:
                # 干跑：分子只做去重探测（不写入），链接依赖真实 rxn_id 故跳过
                for field in ('reactants', 'products', 'reagents'):
                    for smi in split_smiles_field(row.get(field)):
                        peek_molecule(conn, smi, mol_cache, stats, rdkit_mode, mol_index)
                conn.execute('RELEASE import_row')
                continue

            if tpl_id:
                link(conn, rxn_id, tpl_id, 'uses_template', 'reaction', 'template', ts, stats)
            if src_id:
                link(conn, rxn_id, src_id, 'from_source', 'reaction', 'source', ts, stats)

            # 反应物 / 产物 / 试剂（试剂再分催化剂/溶剂）
            for smi in split_smiles_field(row.get('reactants')):
                mid = get_or_create_molecule(conn, smi, '原料', ts, mol_cache, stats, rdkit_mode, mol_index)
                link(conn, rxn_id, mid, 'has_reactant', 'reaction', 'molecule', ts, stats)
            for smi in split_smiles_field(row.get('products')):
                mid = get_or_create_molecule(conn, smi, '产物', ts, mol_cache, stats, rdkit_mode, mol_index)
                link(conn, rxn_id, mid, 'has_product', 'reaction', 'molecule', ts, stats)
            for smi in split_smiles_field(row.get('reagents')):
                can = canonical_smiles(smi, rdkit_mode)
                role = classify_reagent(smi, can)
                if role == 'catalyst':
                    cat, lt = '催化剂', 'has_catalyst'
                elif role == 'solvent':
                    cat, lt = '溶剂', 'has_solvent'
                else:
                    cat, lt = '试剂', 'has_reagent'
                mid = get_or_create_molecule(conn, smi, cat, ts, mol_cache, stats, rdkit_mode, mol_index)
                link(conn, rxn_id, mid, lt, 'reaction', 'molecule', ts, stats)

            conn.execute('RELEASE import_row')
            released = True
            if not dry_run and batch_size and (i + 1) % batch_size == 0:
                conn.commit()
                if progress_cb:
                    progress_cb(i + 1, len(rows))
        except Exception as e:
            if released:
                raise
            conn.execute('ROLLBACK TO import_row')
            conn.execute('RELEASE import_row')
            counters, mol_cache, tpl_cache, src_cache, rxn_cache, mol_index = snapshot
            stats.update(counters)
            stats['errors'].append({'row': row_no, 'reason': str(e)})

    if dry_run:
        conn.rollback()
    else:
        conn.execute(
            'INSERT INTO activity(ts,action,target_type,target_id,summary) VALUES(?,?,?,?,?)',
            (now_str(), 'import', 'reaction_dataset', 0,
             '反应导入：新增反应 %d（复用 %d），新增分子 %d（复用 %d），模板 +%d，来源 +%d，链接 +%d，失败 %d'
             % (stats['reactions_new'], stats['reactions_dup'], stats['molecules_new'],
                stats['molecules_reused'], stats['templates_new'], stats['sources_new'],
                stats['links_new'], len(stats['errors']))))
        conn.commit()
    return stats

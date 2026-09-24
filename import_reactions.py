# -*- coding: utf-8 -*-
"""
方案 B：反应级数据导入命令行脚本（复用 backend/reaction_import.py 核心逻辑）。

用法：
    python import_reactions.py --csv val.csv --project lab-b
    python import_reactions.py --csv val.csv --project default --limit 100 --dry-run
    python import_reactions.py --csv val.csv --rdkit off --batch 500

输出统计：新增/复用分子、新增/复用反应、新增模板、新增来源、新增链接、失败行数。
"""
import argparse
import sys

from backend.core.db import get_db, load_projects, DEFAULT_PROJECT_ID
from backend.importers import reaction_import as RI


def main():
    ap = argparse.ArgumentParser(description='导入反应级专利数据（val.csv）')
    ap.add_argument('--csv', required=True, help='CSV 文件路径')
    ap.add_argument('--project', default=DEFAULT_PROJECT_ID, help='目标项目 id')
    ap.add_argument('--limit', type=int, default=None, help='只导入前 N 行')
    ap.add_argument('--dry-run', action='store_true', help='只统计去重结果，不写库')
    ap.add_argument('--rdkit', choices=['auto', 'on', 'off'], default='auto',
                    help='SMILES 规范化：auto 装了就用 / on 强制 / off 禁用')
    ap.add_argument('--batch', type=int, default=1000, help='每 N 行批量提交（默认 1000）')
    args = ap.parse_args()

    projects = load_projects()
    if args.project not in projects:
        print('[错误] 项目不存在：%s（已注册：%s）' % (args.project, ', '.join(projects)))
        return 1

    try:
        with open(args.csv, 'r', encoding='utf-8-sig') as f:
            text = f.read()
    except OSError as e:
        print('[错误] 读不到 CSV：%s' % e)
        return 1

    columns, rows, parse_errors = RI.parse_reaction_csv(text, limit=args.limit)
    print('解析：%d 列，%d 行数据%s' % (len(columns), len(rows), '（dry-run）' if args.dry_run else ''))
    for e in parse_errors:
        print('  [解析警告] 行 %s：%s' % (e['row'], e['reason']))
    if not rows:
        return 1

    conn = get_db(args.project)
    try:
        stats = RI.commit_reaction_rows(
            conn, rows, rdkit_mode=args.rdkit,
            batch_size=max(1, args.batch), dry_run=args.dry_run)
    except RuntimeError as e:
        print('[错误] %s' % e)
        return 1
    finally:
        conn.close()

    print('结果：')
    print('  新增分子   %d（复用 %d）' % (stats['molecules_new'], stats['molecules_reused']))
    print('  新增反应   %d（去重命中 %d）' % (stats['reactions_new'], stats['reactions_dup']))
    print('  新增模板   %d（复用 %d）' % (stats['templates_new'], stats['templates_reused']))
    print('  新增来源   %d（复用 %d）' % (stats['sources_new'], stats['sources_reused']))
    print('  新增关系   %d' % stats['links_new'])
    print('  失败行数   %d' % len(stats['errors']))
    for e in stats['errors'][:10]:
        print('    行 %s：%s' % (e['row'], e['reason']))
    return 0 if not stats['errors'] else 2


if __name__ == '__main__':
    sys.exit(main())

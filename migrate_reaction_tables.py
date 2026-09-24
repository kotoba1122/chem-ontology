# -*- coding: utf-8 -*-
"""
方案 B 迁移脚本：reactions / templates / sources 新表 + links 表 kind 扩展。

用法：
    python migrate_reaction_tables.py --project default
    python migrate_reaction_tables.py --project lab-b
    python migrate_reaction_tables.py --project all        # 所有已注册项目
    python migrate_reaction_tables.py --project default --rollback

要点：
  - ALTER TABLE 前一律用 PRAGMA table_info 判断列是否存在，幂等可重复执行；
  - links 唯一索引需要包含 kind，旧索引不含，采用整表重建（links_new → 搬数据 →
    drop → rename），不依赖 SQLite 版本的 DROP COLUMN / ALTER INDEX 能力；
  - --rollback 只撤销本脚本新增的内容：drop 三张新表、links 重建回无 kind 结构
    （会丢弃 from_kind/to_kind 非 molecule 的链接数据，执行前会打印计数提示）。
"""
import argparse
import sqlite3
import sys

from backend.core.config import BASE_DIR  # noqa: F401  (确保包路径就绪)
from backend.core.db import (
    load_projects, get_db, init_project_db, DEFAULT_PROJECT_ID, now_str,
)

# 新表 DDL（与 backend/schema/base.sql 第 8 节保持一致）
_NEW_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS reactions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    original_rxn    TEXT,
    mapped_rxn      TEXT,
    canonical_rxn   TEXT,
    canonical_rxn_with_fragment_info TEXT,
    reaction_hash   TEXT UNIQUE,
    confidence      REAL,
    yield_value     REAL,
    selectivity     TEXT,
    outcomes        TEXT,
    labels          TEXT,
    year            INTEGER,
    created_at      TEXT,
    updated_at      TEXT
);
CREATE INDEX IF NOT EXISTS idx_rxn_hash ON reactions(reaction_hash);

CREATE TABLE IF NOT EXISTS templates (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    retro_template TEXT NOT NULL,
    template_hash  TEXT UNIQUE NOT NULL,
    created_at     TEXT
);

CREATE TABLE IF NOT EXISTS sources (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    source     TEXT,
    patent_id  TEXT,
    year       INTEGER,
    created_at TEXT,
    UNIQUE (source, patent_id)
);
"""

# links 新结构（含 kind；唯一索引含 kind）
_LINKS_NEW_SQL = """
CREATE TABLE links_new (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  from_id INTEGER NOT NULL,
  to_id INTEGER NOT NULL,
  link_type_id TEXT NOT NULL,
  props_json TEXT DEFAULT '{}',
  remark TEXT,
  from_kind TEXT NOT NULL DEFAULT 'molecule',
  to_kind TEXT NOT NULL DEFAULT 'molecule',
  created_at TEXT, updated_at TEXT,
  CHECK (from_id <> to_id OR from_kind <> to_kind)
);
"""

# links 旧结构（回滚用，与 Task 4 的 meta.sql 一致）
_LINKS_OLD_SQL = """
CREATE TABLE links_old (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  from_id INTEGER NOT NULL,
  to_id INTEGER NOT NULL,
  link_type_id TEXT NOT NULL,
  props_json TEXT DEFAULT '{}',
  remark TEXT,
  created_at TEXT, updated_at TEXT,
  CHECK (from_id <> to_id)
);
"""


def _columns(conn, table):
    """PRAGMA table_info 取列名集合。"""
    return {r['name'] for r in conn.execute('PRAGMA table_info(%s)' % table)}


def _table_exists(conn, table):
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None


def migrate_project(project_id):
    """对单个项目库执行迁移。返回步骤日志列表。"""
    logs = []
    # init_project_db 幂等：补 base.sql/meta.sql 新表、灌方案 B 元模型、relations→links
    init_project_db(project_id)
    logs.append('init_project_db 完成（新表 CREATE IF NOT EXISTS + 方案 B 元模型合入）')

    conn = get_db(project_id)
    try:
        conn.executescript(_NEW_TABLES_SQL)
        logs.append('reactions / templates / sources 三张表就绪')

        cols = _columns(conn, 'links')
        if 'from_kind' in cols and 'to_kind' in cols:
            # 列已存在，只需确认唯一索引是否含 kind
            idx = conn.execute(
                "SELECT sql FROM sqlite_master WHERE type='index' AND name='idx_links_uniq'"
            ).fetchone()
            if idx and 'from_kind' in (idx['sql'] or ''):
                logs.append('links 已含 kind 列与含 kind 的唯一索引，无需重建')
            else:
                _rebuild_links(conn, logs)
        else:
            _rebuild_links(conn, logs)
        conn.commit()
    finally:
        conn.close()
    return logs


def _rebuild_links(conn, logs):
    """整表重建 links：加 kind 列 + 含 kind 的唯一索引。旧数据 kind 默认 molecule。"""
    n = conn.execute('SELECT COUNT(*) c FROM links').fetchone()['c']
    conn.execute('DROP TABLE IF EXISTS links_new')
    conn.execute(_LINKS_NEW_SQL)
    cols = _columns(conn, 'links')
    # 按旧库实际列集合显式列出，避免列顺序差异
    base_cols = ['id', 'from_id', 'to_id', 'link_type_id', 'props_json', 'remark',
                 'created_at', 'updated_at']
    use_cols = [c for c in base_cols if c in cols]
    kind_select = ''
    kind_cols = ''
    if 'from_kind' in cols:
        kind_cols = ', from_kind, to_kind'
        kind_select = ', from_kind, to_kind'
    conn.execute(
        'INSERT INTO links_new(%s%s) SELECT %s%s FROM links'
        % (', '.join(use_cols), kind_cols, ', '.join(use_cols), kind_select))
    conn.execute('DROP TABLE links')
    conn.execute('ALTER TABLE links_new RENAME TO links')
    conn.execute(
        'CREATE UNIQUE INDEX IF NOT EXISTS idx_links_uniq'
        ' ON links(from_id, to_id, link_type_id, from_kind, to_kind)')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_links_from ON links(from_id, from_kind)')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_links_to   ON links(to_id, to_kind)')
    logs.append('links 重建完成（%d 行迁入，kind 默认 molecule，唯一索引含 kind）' % n)


def rollback_project(project_id):
    """回滚：drop 新表；links 重建回无 kind 结构（丢弃反应级链接）。"""
    logs = []
    conn = get_db(project_id)
    try:
        # 统计将被丢弃的反应级链接，提示调用方
        cols = _columns(conn, 'links')
        if 'from_kind' in cols:
            n = conn.execute(
                "SELECT COUNT(*) c FROM links WHERE from_kind<>'molecule' OR to_kind<>'molecule'"
            ).fetchone()['c']
            logs.append('将丢弃 %d 条反应级链接（from_kind/to_kind 非 molecule）' % n)
        for t in ('reactions', 'templates', 'sources'):
            if _table_exists(conn, t):
                conn.execute('DROP TABLE %s' % t)
                logs.append('已删除表 %s' % t)
        if 'from_kind' in cols:
            conn.execute('DROP TABLE IF EXISTS links_old')
            conn.execute(_LINKS_OLD_SQL)
            conn.execute(
                'INSERT INTO links_old(id,from_id,to_id,link_type_id,props_json,remark,created_at,updated_at)'
                " SELECT id,from_id,to_id,link_type_id,props_json,remark,created_at,updated_at"
                " FROM links WHERE from_kind='molecule' AND to_kind='molecule'")
            conn.execute('DROP TABLE links')
            conn.execute('ALTER TABLE links_old RENAME TO links')
            conn.execute(
                'CREATE UNIQUE INDEX IF NOT EXISTS idx_links_uniq ON links(from_id, to_id, link_type_id)')
            conn.execute('CREATE INDEX IF NOT EXISTS idx_links_from ON links(from_id)')
            conn.execute('CREATE INDEX IF NOT EXISTS idx_links_to   ON links(to_id)')
            logs.append('links 已回滚为无 kind 结构')
        conn.commit()
    finally:
        conn.close()
    return logs


def main():
    ap = argparse.ArgumentParser(description='方案 B：反应级表迁移')
    ap.add_argument('--project', default=DEFAULT_PROJECT_ID,
                    help='项目 id，或 all 表示所有已注册项目')
    ap.add_argument('--rollback', action='store_true', help='回滚本迁移')
    args = ap.parse_args()

    projects = load_projects()
    if args.project == 'all':
        ids = list(projects.keys())
    else:
        if args.project not in projects:
            print('[错误] 项目不存在：%s（已注册：%s）' % (args.project, ', '.join(projects)))
            return 1
        ids = [args.project]

    for pid in ids:
        print('== 项目 %s ==' % pid)
        try:
            logs = rollback_project(pid) if args.rollback else migrate_project(pid)
        except Exception as e:
            print('  [失败] %s' % e)
            return 1
        for line in logs:
            print('  - %s' % line)
    print('完成。')
    return 0


if __name__ == '__main__':
    sys.exit(main())

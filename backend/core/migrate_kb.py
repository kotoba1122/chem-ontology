# -*- coding: utf-8 -*-
"""
知识库改造迁移（幂等）：
  - molecules 增加 name_zh / name_en / aliases（JSON 数组字符串）
  - reactions 增加 equation / original_equation / conditions
  - 新建 tasks 表（轻量任务状态）与 schema_version 表
  - 开启 WAL 模式
不修改任何已有 code / id，不删除任何字段。旧库启动时自动升级。

SCHEMA_VERSION 历史：
  1 = 方案 B 之前/之初的库（无版本表，视为 1）
  2 = 本次知识库改造
"""
import os
import sqlite3

SCHEMA_VERSION = 3


def _has_column(conn, table, column):
    rows = conn.execute('PRAGMA table_info(%s)' % table).fetchall()
    return any(r['name'] == column if isinstance(r, sqlite3.Row) else r[1] == column
               for r in rows)


def _has_table(conn, table):
    r = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
    return r is not None


def _add_column(conn, table, column, ddl):
    if not _has_column(conn, table, column):
        conn.execute('ALTER TABLE %s ADD COLUMN %s %s' % (table, column, ddl))


def current_version(conn):
    if not _has_table(conn, 'schema_version'):
        return 1
    r = conn.execute('SELECT MAX(version) v FROM schema_version').fetchone()
    v = r['v'] if isinstance(r, sqlite3.Row) else r[0]
    return v or 1


def migrate_kb_conn(conn):
    """对打开的连接执行幂等迁移。可重复调用。"""
    if current_version(conn) >= SCHEMA_VERSION:
        return
    # Snapshot committed old data once before additive migration. New DBs are empty.
    path=conn.execute('PRAGMA database_list').fetchone()[2]
    if path and not conn.in_transaction and _has_table(conn,'molecules') and conn.execute('SELECT COUNT(*) FROM molecules').fetchone()[0]:
        backup=path+'.pre-v3.db'
        if not os.path.exists(backup):
            with sqlite3.connect(backup) as target: conn.backup(target)
    from pathlib import Path
    schema_dir=Path(__file__).resolve().parents[1]/'schema'
    conn.executescript((schema_dir/'base.sql').read_text())
    if _has_table(conn,'links'):
        _add_column(conn,'links','from_kind',"TEXT NOT NULL DEFAULT 'molecule'")
        _add_column(conn,'links','to_kind',"TEXT NOT NULL DEFAULT 'molecule'")
    conn.executescript((schema_dir/'meta.sql').read_text())
    from backend.core.db_init import _seed_meta_model, _merge_plan_b_types, _migrate_relations_to_links
    _seed_meta_model(conn)
    _merge_plan_b_types(conn)
    _migrate_relations_to_links(conn)
    # schema_version 表先建（记录迁移历史）
    conn.execute("""
        CREATE TABLE IF NOT EXISTS schema_version (
          version INTEGER PRIMARY KEY,
          applied_at TEXT,
          note TEXT
        )""")

    # 1. molecules 中文字段
    _add_column(conn, 'molecules', 'name_zh', 'TEXT')
    _add_column(conn, 'molecules', 'name_en', 'TEXT')
    _add_column(conn, 'molecules', 'aliases', "TEXT DEFAULT '[]'")

    # 2. reactions 方程式与条件
    if _has_table(conn, 'reactions'):
        _add_column(conn, 'reactions', 'equation', 'TEXT')
        _add_column(conn, 'reactions', 'original_equation', 'TEXT')
        _add_column(conn, 'reactions', 'conditions', 'TEXT')

    # 3. tasks 轻量任务表
    conn.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
          id TEXT PRIMARY KEY,
          kind TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'queued',
          progress INTEGER DEFAULT 0,
          stage TEXT,
          message TEXT,
          result_json TEXT,
          error TEXT,
          created_at TEXT,
          finished_at TEXT
        )""")
    conn.execute('CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status)')

    # 4. WAL（对库文件持久生效，幂等）
    try:
        conn.execute('PRAGMA journal_mode=WAL')
    except sqlite3.OperationalError:
        pass

    # 5. 存量数据回填（幂等）：formula 为空但有 SMILES 的分子，用 RDKit 计算
    #    分子式/分子量；name 是 SMILES 原串的一并改为分子式。算不出的保持原样。
    try:
        import ontology as ONT
        if ONT.HAVE_RDKIT:
            from backend.domain.chemcalc import calc_formula, calc_mol_weight, looks_like_smiles
            rows = conn.execute(
                "SELECT id, name, smiles FROM molecules"
                " WHERE (formula IS NULL OR formula='') AND smiles IS NOT NULL AND smiles<>''"
            ).fetchall()
            for r in rows:
                smi = r['smiles'] if isinstance(r, sqlite3.Row) else r[2]
                nm = r['name'] if isinstance(r, sqlite3.Row) else r[1]
                rid = r['id'] if isinstance(r, sqlite3.Row) else r[0]
                f = calc_formula(smi)
                if not f:
                    continue
                if nm and looks_like_smiles(nm.replace('…', '')):
                    conn.execute('UPDATE molecules SET formula=?, mol_weight=?, name=? WHERE id=?',
                                 (f, calc_mol_weight(smi), f, rid))
                else:
                    conn.execute('UPDATE molecules SET formula=?, mol_weight=? WHERE id=?',
                                 (f, calc_mol_weight(smi), rid))
    except Exception:
        pass  # 回填失败不影响迁移主流程

    # 6. SMILES 名称清理（幂等）：name 是 SMILES 原串且 formula 已有值的，
    #    name 改为分子式。formula 回填前的历史行靠第 5 步先补 formula，两步互补。
    try:
        import ontology as ONT
        if ONT.HAVE_RDKIT:
            from backend.domain.chemcalc import looks_like_smiles
            rows = conn.execute(
                "SELECT id, name, formula FROM molecules"
                " WHERE name IS NOT NULL AND name<>'' AND formula IS NOT NULL AND formula<>''"
            ).fetchall()
            for r in rows:
                nm = r['name'] if isinstance(r, sqlite3.Row) else r[1]
                f = r['formula'] if isinstance(r, sqlite3.Row) else r[2]
                rid = r['id'] if isinstance(r, sqlite3.Row) else r[0]
                if looks_like_smiles(nm.replace('…', '')) and nm != f:
                    conn.execute('UPDATE molecules SET name=? WHERE id=?', (f, rid))
    except Exception:
        pass

    from backend.ontology.semantic_defs import migrate_semantics
    migrate_semantics(conn)
    if current_version(conn) < SCHEMA_VERSION:
        import datetime
        conn.execute(
            'INSERT OR REPLACE INTO schema_version(version, applied_at, note) VALUES(?,?,?)',
            (SCHEMA_VERSION,
             datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
             '知识库改造：中文字段/方程式/tasks/WAL'))
    conn.commit()


def migrate_db_file(path):
    """按库文件路径迁移（供启动时批量升级所有项目库）。"""
    if not os.path.exists(path):
        return False
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        migrate_kb_conn(conn)
        return True
    finally:
        conn.close()

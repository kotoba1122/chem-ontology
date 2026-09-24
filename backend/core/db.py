# -*- coding: utf-8 -*-
"""
多项目数据库管理——门面模块（保持旧 import 路径不变）

    data/projects.json        项目注册表（id -> {name, db, template, created_at}）
    data/proj_<id>.db         各项目的数据库文件
    data/.trash/              删除项目时的回收站（不物理删除，可人工恢复）
    data/templates/*.yaml     项目模板（灌元模型用）

实现已拆分：
    backend/projects_registry.py  项目注册表读写与生命周期
    backend/db_init.py            库初始化 / 灌库 / 增量迁移
只使用 sqlite3 原生接口，不引入 ORM。
"""
import os
import sqlite3

from backend.core.db_init import (  # noqa: F401  re-export 保持兼容
    now_str, init_project_db, REL_TYPE_TO_ID, ID_TO_REL_TYPE,
    DEFAULT_PROPERTY_DEFS, SCHEMA_BASE, SCHEMA_META, _migrate_relations_to_links,
)
from backend.core.projects_registry import (  # noqa: F401  re-export 保持兼容
    load_projects, save_projects, register_project, delete_project, clone_project,
    db_abspath, validate_id, PROJECTS_JSON, DEFAULT_PROJECT_ID,
)


def get_db(project_id=None):
    """按项目取 SQLite 连接；project_id 为 None 时用 default。库文件不存在则自动初始化。"""
    project_id = project_id or DEFAULT_PROJECT_ID
    projects = load_projects()
    info = projects.get(project_id)
    if not info:
        raise ValueError('项目不存在：%s' % project_id)
    path = db_abspath(info)
    if not os.path.exists(path):
        init_project_db(project_id, db_info=info)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    # WAL 持久于库文件，幂等；失败（如只读）不阻断
    try:
        conn.execute('PRAGMA journal_mode=WAL')
    except sqlite3.OperationalError:
        pass
    # 知识库迁移（幂等）：旧库首次访问时自动升级
    from backend.core.migrate_kb import migrate_kb_conn
    migrate_kb_conn(conn)
    return conn

# -*- coding: utf-8 -*-
"""
项目注册表（从 db.py 拆出）：data/projects.json 的读写与项目生命周期

    load_projects / save_projects      注册表读写
    register_project / delete_project / clone_project
    validate_id / db_abspath           id 白名单校验（防路径穿越）与库路径解析

删除项目只移入 data/.trash/ 回收站，不物理删除。
"""
import datetime
import io
import json
import os
import re
import shutil

from backend.core.config import BASE_DIR, DATA_DIR, TRASH_DIR

PROJECTS_JSON = os.path.join(DATA_DIR, 'projects.json')
DEFAULT_PROJECT_ID = 'default'

# 项目 id 白名单，防止路径穿越
_ID_RE = re.compile(r'^[a-zA-Z][a-zA-Z0-9_\-]{0,39}$')


def validate_id(project_id):
    """校验项目 id 合法性，防路径穿越。"""
    if not project_id or not _ID_RE.match(project_id):
        raise ValueError('非法项目 id：%r（需匹配 ^[a-zA-Z][a-zA-Z0-9_\\-]{0,39}$）' % (project_id,))


def _now():
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def load_projects():
    """读 data/projects.json；不存在则返回内置 default 项目（不落盘）。"""
    if not os.path.exists(PROJECTS_JSON):
        return {DEFAULT_PROJECT_ID: {
            'name': '默认项目',
            'db': os.path.join(DATA_DIR, 'proj_default.db'),
            'template': 'chem-basic',
            'created_at': None,
        }}
    with io.open(PROJECTS_JSON, 'r', encoding='utf-8') as f:
        return json.load(f)


def save_projects(d):
    """写 data/projects.json（整体覆盖）。"""
    os.makedirs(DATA_DIR, exist_ok=True)
    with io.open(PROJECTS_JSON, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=2)


def db_abspath(info):
    """projects.json 里存相对路径，这里转绝对路径。"""
    rel = info['db']
    return rel if os.path.isabs(rel) else os.path.join(BASE_DIR, rel)


def register_project(project_id, name, template=None):
    """注册新项目并初始化其数据库。已存在则抛 ValueError。"""
    from backend.core.db_init import init_project_db  # 惰性 import 避免环
    validate_id(project_id)
    projects = load_projects()
    if project_id in projects:
        raise ValueError('项目 id 已存在：%s' % project_id)
    info = {
        'name': name or project_id,
        'db': os.path.join(DATA_DIR, 'proj_%s.db' % project_id),
        'template': template or 'chem-basic',
        'created_at': _now(),
    }
    init_project_db(project_id, template=info['template'], db_info=info)
    projects[project_id] = info
    save_projects(projects)
    return dict(info, id=project_id)


def delete_project(project_id):
    """删除项目：数据库文件移入回收站 data/.trash/<id>_<ts>.db，不物理删除。"""
    validate_id(project_id)
    if project_id == DEFAULT_PROJECT_ID:
        raise ValueError('默认项目 default 不可删除')
    projects = load_projects()
    info = projects.get(project_id)
    if not info:
        raise ValueError('项目不存在：%s' % project_id)
    src = db_abspath(info)
    if os.path.exists(src):
        ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
        os.makedirs(TRASH_DIR, exist_ok=True)
        shutil.move(src, os.path.join(TRASH_DIR, '%s_%s.db' % (project_id, ts)))
    del projects[project_id]
    save_projects(projects)


def clone_project(src_id, dst_id, with_data=False):
    """克隆项目。with_data=True 时连数据一起复制，否则只复制 schema 与元模型。"""
    from backend.core.db_init import init_project_db  # 惰性 import 避免环
    validate_id(dst_id)
    projects = load_projects()
    src = projects.get(src_id)
    if not src:
        raise ValueError('源项目不存在：%s' % src_id)
    if dst_id in projects:
        raise ValueError('项目 id 已存在：%s' % dst_id)
    info = {
        'name': (src.get('name') or src_id) + ' (副本)',
        'db': os.path.join(DATA_DIR, 'proj_%s.db' % dst_id),
        'template': src.get('template'),
        'created_at': _now(),
    }
    dst_path = db_abspath(info)
    if with_data and os.path.exists(db_abspath(src)):
        # 整库复制，再补齐可能缺失的表
        import sqlite3
        with sqlite3.connect(db_abspath(src)) as source, sqlite3.connect(dst_path) as target:
            source.backup(target)
        init_project_db(dst_id, db_info=info)
    else:
        init_project_db(dst_id, template=src.get('template'), db_info=info)
    projects[dst_id] = info
    save_projects(projects)
    return dict(info, id=dst_id)

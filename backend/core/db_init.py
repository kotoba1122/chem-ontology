# -*- coding: utf-8 -*-
"""
项目库初始化（从 db.py 拆出，幂等）：

    init_project_db()  建 schema → 灌属性字典 → 灌元模型 → 方案 B 增量合入 →
                       relations→links 迁移 → 知识库迁移（migrate_kb）
    get_db 在 db.py 门面里；项目注册表在 projects_registry.py。
"""
import io
import json
import os
import sqlite3
import datetime

from backend.core.config import BASE_DIR, DATA_DIR, TEMPLATES_DIR

SCHEMA_BASE = os.path.join(BASE_DIR, 'backend', 'schema', 'base.sql')
SCHEMA_META = os.path.join(BASE_DIR, 'backend', 'schema', 'meta.sql')
DEFAULT_PROJECT_ID = 'default'

# Task 4：relations.rel_type（中文）→ links.link_type_id 映射
REL_TYPE_TO_ID = {
    '前体': 'precursor', '产物': 'product', '副产物': 'byproduct', '类似物': 'analog',
    '衍生物': 'derivative', '同系物': 'homolog', '催化剂': 'catalyst', '相关': 'related',
}
# 反向映射：links.link_type_id → 中文别名（rel_type 字段保留，老客户端不破）
ID_TO_REL_TYPE = {v: k for k, v in REL_TYPE_TO_ID.items()}

# 内置属性字典（原 app.py 的 DEFAULT_PROPERTY_DEFS，随库初始化灌入）
DEFAULT_PROPERTY_DEFS = [
    # prop_key, group, data_type, unit
    ('熔点', '理化性质', 'range', '°C'),
    ('沸点', '理化性质', 'range', '°C'),
    ('密度', '理化性质', 'number', 'g/cm³'),
    ('分子量计算值', '理化性质', 'number', 'g/mol'),
    ('LogP', '理化性质', 'number', ''),
    ('pKa', '理化性质', 'number', ''),
    ('溶解度', '理化性质', 'text', ''),
    ('外观', '理化性质', 'text', ''),
    ('储存条件', '安全信息', 'text', ''),
    ('危险性说明', '安全信息', 'text', ''),
    ('GHS分类', '安全信息', 'text', ''),
    ('纯度', '质量指标', 'number', '%'),
    ('批号', '质量指标', 'text', ''),
    ('供应商', '质量指标', 'text', ''),
    ('库存位置', '质量指标', 'text', ''),
    ('合成路线', '合成信息', 'text', ''),
    ('收率', '合成信息', 'number', '%'),
    ('核磁氢谱', '表征数据', 'text', ''),
    ('质谱', '表征数据', 'text', ''),
    ('红外', '表征数据', 'text', ''),
    ('文献DOI', '文献', 'text', ''),
    ('靶点', '生物活性', 'text', ''),
    ('IC50', '生物活性', 'number', 'nM'),
]


def now_str():
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def _exec_script(conn, path):
    with io.open(path, 'r', encoding='utf-8') as f:
        conn.executescript(f.read())


def init_project_db(project_id, template=None, db_info=None):
    """初始化项目库（幂等）：schema → 属性字典 → 元模型 → 增量迁移。"""
    from backend.core.projects_registry import validate_id, load_projects, db_abspath
    validate_id(project_id)
    projects = load_projects()
    info = db_info or projects.get(project_id) or {
        'db': os.path.join(DATA_DIR, 'proj_%s.db' % project_id),
        'template': template or 'chem-basic',
    }
    path = db_abspath(info)
    os.makedirs(os.path.dirname(path), exist_ok=True)

    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    try:
        _exec_script(conn, SCHEMA_BASE)
        if os.path.exists(SCHEMA_META):
            _exec_script(conn, SCHEMA_META)

        # 内置属性字典（空表才灌，幂等）；模板里的 property_defs 追加灌入
        cnt = conn.execute('SELECT COUNT(*) c FROM property_defs').fetchone()['c']
        if cnt == 0:
            for key, grp, dt, unit in DEFAULT_PROPERTY_DEFS:
                conn.execute(
                    'INSERT OR IGNORE INTO property_defs(prop_key, group_name, data_type, unit, built_in, created_at)'
                    ' VALUES(?,?,?,?,1,?)', (key, grp, dt, unit, now_str()))
            tpl = _load_template(template or info.get('template')) or {}
            for pd in tpl.get('property_defs') or []:
                conn.execute(
                    'INSERT OR IGNORE INTO property_defs(prop_key, group_name, data_type, unit, built_in, created_at)'
                    ' VALUES(?,?,?,?,1,?)',
                    (pd.get('name'), pd.get('group') or '通用属性',
                     pd.get('data_type') or 'text', pd.get('unit') or '', now_str()))

        # 本体元模型灌库（meta.sql 不存在时自动跳过）
        _seed_meta_model(conn, template or info.get('template'))
        # 方案 B：反应级类型增量合入（既有库 meta 表非空时只补新类型，不影响用户删改）
        _merge_plan_b_types(conn)
        # relations → links 数据迁移（links 空且 relations 有数据时全量搬移）
        _migrate_relations_to_links(conn)
        # 知识库迁移（幂等）：新库建表后同样走一遍，保证 schema_version/WAL/新列齐全
        from backend.core.migrate_kb import migrate_kb_conn
        migrate_kb_conn(conn)
        conn.commit()
    finally:
        conn.close()


def _merge_plan_b_types(conn):
    """方案 B：reaction/template/source 与 7 条反应链接类型 INSERT OR IGNORE 进 meta 表。
    只补不删不覆盖：用户通过管理 API 改过 label/description 的行不受影响。"""
    try:
        conn.execute('SELECT 1 FROM object_type_defs LIMIT 1')
    except sqlite3.OperationalError:
        return  # meta.sql 未建，跳过
    import ontology as ONT
    ts = now_str()
    for o in ONT.DEFAULT_OBJECT_TYPES:
        if o['id'] not in ONT.PLAN_B_OBJECT_IDS:
            continue
        conn.execute(
            'INSERT OR IGNORE INTO object_type_defs(id,label,is_root,parent_id,props_json,description,table_name,created_at)'
            ' VALUES(?,?,?,?,?,?,?,?)',
            (o['id'], o.get('label') or o['id'], 1 if o.get('root') else 0,
             o.get('parent'), json.dumps(o.get('props') or [], ensure_ascii=False),
             o.get('description') or '', o.get('table') or '', ts))
    for l in ONT.DEFAULT_LINK_TYPES:
        if l['id'] not in ONT.PLAN_B_LINK_IDS:
            continue
        conn.execute(
            'INSERT OR IGNORE INTO link_type_defs(id,label,from_type,to_type,props_json,description,created_at)'
            ' VALUES(?,?,?,?,?,?,?)',
            (l['id'], l.get('label') or l['id'], l.get('from'), l.get('to'),
             json.dumps(l.get('props') or [], ensure_ascii=False),
             l.get('description') or '', ts))


def _migrate_relations_to_links(conn):
    """relations 老数据一次性搬到 links；rel_type 中文映射到 link_type_id，映射不到挂 'related'。"""
    try:
        links_cnt = conn.execute('SELECT COUNT(*) c FROM links').fetchone()['c']
        rel_cnt = conn.execute('SELECT COUNT(*) c FROM relations').fetchone()['c']
    except sqlite3.OperationalError:
        return  # links 表不存在（meta.sql 未建）时跳过
    if links_cnt or not rel_cnt:
        return
    for r in conn.execute('SELECT * FROM relations'):
        conn.execute(
            'INSERT OR IGNORE INTO links(from_id,to_id,link_type_id,props_json,remark,created_at,updated_at)'
            ' VALUES(?,?,?,?,?,?,?)',
            (r['from_id'], r['to_id'], REL_TYPE_TO_ID.get(r['rel_type'], 'related'),
             '{}', r['remark'], r['created_at'], r['created_at']))


def _load_template(template):
    """读 data/templates/<name>.yaml，返回 dict；不存在返回 None。"""
    if not template:
        return None
    path = os.path.join(TEMPLATES_DIR, '%s.yaml' % template)
    if not os.path.exists(path):
        return None
    import yaml
    with io.open(path, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)


def _table_empty(conn, table):
    try:
        return conn.execute('SELECT COUNT(*) c FROM %s' % table).fetchone()['c'] == 0
    except sqlite3.OperationalError:
        return False  # 表不存在（meta.sql 未建）时视为无需灌库


def _seed_meta_model(conn, template=None):
    """把元模型灌进 4 张 meta 表（均为空才灌；模板优先，回落 DEFAULT_*）。表不存在则跳过。"""
    try:
        conn.execute('SELECT 1 FROM object_type_defs LIMIT 1')
    except sqlite3.OperationalError:
        return  # meta.sql 还没建，跳过

    tpl = _load_template(template) or {}
    import ontology as ONT
    ts = now_str()
    # 兼容两种常量命名（DEFAULT_* / 旧 OBJECT_TYPES 等）
    def _d(new_name, old_name):
        return getattr(ONT, new_name, None) or getattr(ONT, old_name)

    if _table_empty(conn, 'object_type_defs'):
        for o in tpl.get('object_types') or _d('DEFAULT_OBJECT_TYPES', 'OBJECT_TYPES'):
            conn.execute(
                'INSERT OR IGNORE INTO object_type_defs(id,label,is_root,parent_id,props_json,description,table_name,created_at)'
                ' VALUES(?,?,?,?,?,?,?,?)',
                (o['id'], o.get('label') or o['id'], 1 if o.get('root') else 0,
                 o.get('parent'), json.dumps(o.get('props') or [], ensure_ascii=False),
                 o.get('description') or '', o.get('table') or '', ts))
    if _table_empty(conn, 'link_type_defs'):
        for l in tpl.get('link_types') or _d('DEFAULT_LINK_TYPES', 'LINK_TYPES'):
            conn.execute(
                'INSERT OR IGNORE INTO link_type_defs(id,label,from_type,to_type,props_json,description,created_at)'
                ' VALUES(?,?,?,?,?,?,?)',
                (l['id'], l.get('label') or l['id'], l.get('from'), l.get('to'),
                 json.dumps(l.get('props') or [], ensure_ascii=False),
                 l.get('description') or '', ts))
    if _table_empty(conn, 'action_type_defs'):
        for a in tpl.get('action_types') or _d('DEFAULT_ACTION_TYPES', 'ACTION_TYPES'):
            conn.execute(
                'INSERT OR IGNORE INTO action_type_defs(id,label,target_type,description,params_json,handler_json,created_at)'
                ' VALUES(?,?,?,?,?,?,?)',
                (a['id'], a.get('label') or a['id'], a.get('target') or '',
                 a.get('description') or '',
                 json.dumps(a.get('params') or [], ensure_ascii=False),
                 json.dumps(a.get('handler') or {'type': 'builtin', 'name': a['id']}, ensure_ascii=False),
                 ts))
    if _table_empty(conn, 'function_defs'):
        for f in tpl.get('functions') or _d('DEFAULT_FUNCTIONS', 'FUNCTIONS'):
            conn.execute(
                'INSERT OR IGNORE INTO function_defs(id,label,description,params_json,handler_json,needs_rdkit,created_at)'
                ' VALUES(?,?,?,?,?,?,?)',
                (f['id'], f.get('label') or f['id'], f.get('description') or '',
                 json.dumps(f.get('params') or [], ensure_ascii=False),
                 json.dumps(f.get('handler') or {'type': 'builtin', 'name': f['id']}, ensure_ascii=False),
                 1 if f.get('needs_rdkit') else 0, ts))

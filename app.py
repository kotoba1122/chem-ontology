# -*- coding: utf-8 -*-
"""
化学本体平台 (Chemical Ontology Platform) —— Flask 应用入口

本文件只保留：Flask 实例、请求钩子（Token 鉴权 / 项目解析）、
共享辅助函数（ok/fail/rows_to_list/log_activity/next_code 等）、
Vue 前端静态托管。所有业务路由已拆到 backend/routes/ 下：

    stats.py       统计 / 属性字典 / 日志
    molecules.py   分子 CRUD / 标签 / 分类
    reactions.py   反应查询（方案 B）
    properties.py  自定义属性 CRUD + 历史留档
    experiments.py 电子实验记录 ELN
    relations.py   分子关系（links 表）
    graph.py       图谱数据 /api/graph
    search.py      全库搜索 /api/search
    transfer.py    JSON/CSV 导入导出
    chemicals.py / catalysts.py / legacy_ontology.py / ontology_admin.py /
    importers.py / llm_routes.py / projects.py / tasks.py（此前已有）

启动：
    python app.py            # 开发模式
    python wsgi.py           # 生产模式（waitress）
默认监听 http://127.0.0.1:5000
"""
import sys
if __name__ == '__main__':
    sys.modules['app'] = sys.modules['__main__']
import os
import datetime

from flask import Flask, request, jsonify, send_from_directory, g, redirect

from backend.core.config import BASE_DIR
from backend.core.db import get_db, init_project_db  # noqa: F401  get_db 供旧代码兼容 import

# 前端构建产物目录（Vue 3 打包输出；旧 static/ 已废弃）
VUE_DIST = os.path.join(BASE_DIR, 'backend', 'static_vue')

app = Flask(__name__, static_folder=None)
app.config['MAX_CONTENT_LENGTH'] = 20 * 1024 * 1024
try:  # Flask >= 2.3 中文不被转义
    app.json.ensure_ascii = False
except Exception:
    app.config['JSON_AS_ASCII'] = False


# ============================================================
# 基础设施
# ============================================================
WRITE_TOKEN = os.environ.get('CHEM_TOKEN', '')  # 设置后，所有写接口要求 X-API-Token 头


@app.before_request
def check_write_token():
    """可选 Token 鉴权：仅约束写操作（POST/PUT/DELETE），读接口始终开放。"""
    if not WRITE_TOKEN:
        return None
    if request.method in ('POST', 'PUT', 'DELETE') and request.path.startswith('/api/'):
        if request.headers.get('X-API-Token', '') != WRITE_TOKEN:
            return fail('未授权：缺少或错误的 X-API-Token', 401)
    return None


@app.before_request
def resolve_project():
    """多项目隔离：从 X-Project-Id 头或 ?project= 参数解析项目 id，默认 default。"""
    g.project_id = (request.headers.get('X-Project-Id')
                    or request.args.get('project')
                    or 'default')
    return None


# ============================================================
# 共享辅助（routes 子模块统一从这里 import）
# ============================================================
def now_str():
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def rows_to_list(cur):
    return [dict(r) for r in cur.fetchall()]


def ok(data=None, **extra):
    payload = {'ok': True, 'data': data}
    payload.update(extra)
    return jsonify(payload)


def fail(msg, code=400):
    return jsonify({'ok': False, 'error': msg}), code


def log_activity(conn, action, target_type, target_id, summary):
    try:
        conn.execute(
            'INSERT INTO activity(ts, action, target_type, target_id, summary) VALUES(?,?,?,?,?)',
            (now_str(), action, target_type, target_id, summary)
        )
    except Exception:
        pass


def archive_property(conn, prop_row, change_type='update'):
    """属性被覆盖/删除前，把旧版本整体留档到 property_history（数据血缘）。"""
    conn.execute(
        'INSERT INTO property_history(property_id,molecule_id,prop_key,prop_value,group_name,'
        'data_type,unit,source,remark,change_type,superseded_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
        (prop_row['id'], prop_row['molecule_id'], prop_row['prop_key'], prop_row['prop_value'],
         prop_row['group_name'], prop_row['data_type'], prop_row['unit'], prop_row['source'],
         prop_row['remark'], change_type, now_str()))


def next_code(conn, prefix, table):
    """生成 MOL-0001 / EXP-0001 形式的编号（用 MAX(id) 而非 COUNT，避免删除后撞号）"""
    row = conn.execute('SELECT MAX(id) m FROM %s' % table).fetchone()
    return '%s-%04d' % (prefix, (row['m'] or 0) + 1)


def fetch_json(field, default=None):
    v = request.json.get(field) if request.is_json else request.form.get(field)
    return default if v is None else v


def init_db():
    """向后兼容包装：初始化 default 项目库（实现见 backend.db.init_project_db）。"""
    init_project_db('default')


# ============================================================
# 页面（Vue 3 前端托管：/ 重定向到 /app/，SPA 路由回退到 index.html）
# ============================================================
@app.route('/')
def index():
    return redirect('/app/')


@app.route('/app/')
def vue_index():
    return send_from_directory(VUE_DIST, 'index.html')


@app.route('/app/<path:path>')
def vue_app(path):
    full = os.path.join(VUE_DIST, path)
    if os.path.isfile(full):
        return send_from_directory(VUE_DIST, path)
    # 前端 history 路由回退
    return send_from_directory(VUE_DIST, 'index.html')


# ============================================================
# 业务路由注册（import 即注册；必须在辅助函数定义之后）
# ============================================================
import backend.routes.stats  # noqa: E402,F401  统计 / 属性字典 / 日志
import backend.routes.molecules  # noqa: E402,F401  分子 CRUD / 标签 / 分类
import backend.routes.reactions  # noqa: E402,F401  反应查询
import backend.routes.properties  # noqa: E402,F401  自定义属性
import backend.routes.experiments  # noqa: E402,F401  实验记录
import backend.routes.relations  # noqa: E402,F401  分子关系
import backend.routes.graph  # noqa: E402,F401  图谱数据
import backend.routes.search  # noqa: E402,F401  全库搜索
import backend.routes.transfer  # noqa: E402,F401  导入 / 导出
import backend.routes.legacy_ontology  # noqa: E402,F401  本体层路由 / depict.svg
import backend.routes.ontology_admin  # noqa: E402,F401  本体元模型管理后台
import backend.routes.importers  # noqa: E402,F401  多格式分子数据导入
import backend.routes.reaction_import_routes  # noqa: E402,F401  反应级数据导入
import backend.routes.llm_routes  # noqa: E402,F401  LLM 接入层路由
import backend.routes.llm_understand  # noqa: E402,F401  本体理解评判
import backend.routes.catalysts  # noqa: E402,F401  催化剂专区聚合接口
import backend.routes.projects  # noqa: E402,F401  多项目管理路由
import backend.routes.tasks  # noqa: E402,F401  轻量任务状态查询
import backend.routes.chemicals  # noqa: E402,F401  化学实体统一搜索/别名管理
import backend.routes.research_workspace  # noqa: E402,F401
import backend.routes.mcp_adapter  # noqa: E402,F401

# ============================================================
if __name__ == '__main__':
    init_db()  # 幂等：补齐缺失表与内置属性字典
    port = int(os.environ.get('PORT', 5001))
    app.run(host=os.environ.get('HOST','127.0.0.1'), port=port, debug=False)

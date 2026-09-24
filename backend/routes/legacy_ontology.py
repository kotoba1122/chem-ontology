# -*- coding: utf-8 -*-
"""
本体层路由（对照 Palantir Foundry Ontology 的动力学层）

    GET  /api/ontology                    机器可读的本体描述（对象/链接/动作/函数/属性类型）
    GET  /api/actions                     动作类型目录（供 UI / Agent 发现）
    POST /api/actions/<action_id>/execute 执行受控动作：声明式参数校验 → 执行 → 审计留痕
    GET  /api/functions                   函数目录
    POST /api/functions/<function_id>     执行函数（validate-smiles / compute-descriptors / depict）
    GET  /api/molecules/<id>/depict.svg   分子二维结构图（需 RDKit）
    GET  /api/health                      健康检查

元模型每次请求时从 DB 加载（load_ontology），表空回落到 ontology.DEFAULT_*。
在 app.py 末尾导入本模块以完成路由注册。
"""
from flask import request, Response, g

from app import app, ok, fail, now_str
from backend.core.db import get_db
from backend.agent.action_handlers import ActionError, run_action_core
import ontology as ONT

# builtin 函数执行体注册表（ontology_admin 校验 handler 时引用）
FUNCTION_HANDLERS = {
    'validate-smiles': ONT.validate_smiles,
    'compute-descriptors': ONT.compute_descriptors,
    'depict': ONT.depict_svg,
}


# ============================================================
# 健康检查 / 本体描述 / 目录
# ============================================================
@app.get('/api/health')
def health():
    return ok({'status': 'up', 'rdkit': ONT.HAVE_RDKIT, 'time': now_str()})


@app.get('/api/ontology')
def ontology_descriptor():
    conn = get_db(g.project_id)
    desc = ONT.build_descriptor(conn)
    conn.close()
    return ok(desc)


@app.get('/api/actions')
def list_actions():
    conn = get_db(g.project_id)
    data = ONT.load_ontology(conn)['action_types']
    conn.close()
    return ok(data)


@app.get('/api/functions')
def list_functions():
    conn = get_db(g.project_id)
    funcs = ONT.load_ontology(conn)['functions']
    conn.close()
    return ok([dict(f, available=(not f.get('needs_rdkit') or ONT.HAVE_RDKIT)) for f in funcs])


# ============================================================
# Functions 执行
# ============================================================
def run_function_core(fid, body, conn):
    """函数执行核心：路由 /api/functions/<fid> 与工具流 execute_tool 共用。"""
    funcs = {f['id']: f for f in ONT.load_ontology(conn)['functions']}
    if fid not in funcs:
        raise ActionError('未知函数：%s' % fid, 404)
    smiles = (body.get('smiles') or '').strip()
    if fid == 'validate-smiles':
        if not smiles:
            raise ActionError('缺少参数 smiles')
        return ONT.validate_smiles(smiles)
    if fid == 'compute-descriptors':
        if not smiles:
            raise ActionError('缺少参数 smiles')
        return ONT.compute_descriptors(smiles)
    if fid == 'depict':
        svg = ONT.depict_svg(smiles) if smiles else None
        if not svg:
            raise ActionError('无法生成结构图（SMILES 非法或 RDKit 未安装）', 422)
        return {'svg': svg}
    raise ActionError('函数 %s 没有可用的 builtin 执行体' % fid, 501)


@app.post('/api/functions/<fid>')
def run_function(fid):
    conn = get_db(g.project_id)
    try:
        return ok(run_function_core(fid, request.json or {}, conn))
    except ActionError as e:
        return fail(str(e), e.code)
    finally:
        conn.close()


@app.get('/api/molecules/<int:mid>/depict.svg')
def depict_molecule(mid):
    conn = get_db(g.project_id)
    row = conn.execute('SELECT smiles FROM molecules WHERE id=?', (mid,)).fetchone()
    conn.close()
    svg = ONT.depict_svg(row['smiles']) if row and row['smiles'] else None
    if not svg:
        return Response('<!-- depiction unavailable -->', status=404, mimetype='image/svg+xml')
    return Response(svg, mimetype='image/svg+xml')


# ============================================================
# Action Types 执行
# ============================================================
@app.post('/api/actions/<aid>/execute')
def execute_action(aid):
    """受控动作执行：声明式参数校验 → 对象存在性校验 → 事务执行 → 审计留痕。"""
    conn = get_db(g.project_id)
    try:
        result = run_action_core(aid, request.json or {}, conn)
        conn.commit()
        return ok(result, action=aid)
    except ActionError as e:
        conn.rollback()
        return fail(str(e), e.code)
    except ValueError as e:
        conn.rollback()
        return fail(str(e), 422)
    except Exception as e:
        conn.rollback()
        return fail('动作执行失败：%s' % e, 500)
    finally:
        conn.close()

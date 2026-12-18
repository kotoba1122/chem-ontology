# -*- coding: utf-8 -*-
"""
动作类型执行体（从 legacy_ontology.py 拆出，路由与工具流共用）

    ACTION_HANDLERS     builtin 执行体注册表（create-molecule / mount-property ...）
    run_action_core()   动作执行核心：参数校验 → 对象存在性校验 → handler 分发
                        handler 三类：builtin（Python 函数）/ sql / http（声明式，见 declarative_handlers.py）
    ActionError         带 HTTP 状态码的执行错误
"""

# 该文件主要操作老核心表
import ontology as ONT
from app import now_str, next_code, log_activity, archive_property
from backend.core.db import REL_TYPE_TO_ID
from backend.agent.declarative_handlers import execute_sql_handler, execute_http_handler
from backend.routes.molecules import _attach_tag


class ActionError(Exception):
    """动作/函数执行错误，带 HTTP 状态码（路由与工具流共用）。"""
    def __init__(self, message, code=400):
        super().__init__(message)
        self.code = code


def _load_actions(conn):
    """惰性加载动作类型索引：每次请求从 DB 读，保证管理后台改动即时生效。"""
    return {a['id']: a for a in ONT.load_ontology(conn)['action_types']}


# ============================================================
# builtin 执行体
# ============================================================
def _act_create_molecule(conn, p):
    """创建分子；SMILES 合法时自动回填分子式与分子量。"""
    smiles = (p.get('smiles') or '').strip()
    auto = {}
    if smiles and ONT.HAVE_RDKIT:
        d = ONT.compute_descriptors(smiles)
        if d.get('ok'):
            auto['formula'] = d['descriptors']['分子式']
            from backend.domain.chemcalc import calc_mol_weight
            auto['mol_weight'] = calc_mol_weight(smiles)
    ts = now_str()
    cur = conn.execute(
        'INSERT INTO molecules(code,name,iupac_name,formula,smiles,inchi,cas,mol_weight,'
        ' category,description,status,owner,created_at,updated_at)'
        ' VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
        (next_code(conn, 'MOL', 'molecules'), p['name'].strip(), '',
         (p.get('formula') or auto.get('formula') or ''), smiles, '', p.get('cas') or '',
         auto.get('mol_weight'), p.get('category') or '未分类', '', 'active',
         p.get('owner') or '', ts, ts))
    mid = cur.lastrowid
    for t in p.get('tags') or []:
        _attach_tag(conn, mid, t)
    log_activity(conn, 'action', 'molecule', mid, '动作[create-molecule] 创建分子 %s' % p['name'])
    return {'molecule_id': mid, 'auto_filled': auto}


def _act_archive_molecule(conn, p):
    conn.execute("UPDATE molecules SET status='archived', updated_at=? WHERE id=?",
                 (now_str(), p['molecule_id']))
    log_activity(conn, 'action', 'molecule', p['molecule_id'], '动作[archive-molecule] 归档分子 #%d' % p['molecule_id'])
    return {'molecule_id': p['molecule_id'], 'status': 'archived'}


def _act_mount_property(conn, p):
    from backend.domain.semantic import validate_property
    validate_property(conn,p['prop_key'],p.get('data_type') or 'text',p.get('prop_value'),p.get('unit') or '')
    errs = ONT.validate_value(p.get('data_type') or 'text', p.get('prop_value'))
    if errs:
        raise ValueError('属性值校验失败：' + '；'.join(errs))
    ts = now_str()
    cur = conn.execute(
        'INSERT INTO properties(molecule_id,prop_key,prop_value,group_name,data_type,unit,source,created_at,updated_at)'
        ' VALUES(?,?,?,?,?,?,?,?,?)',
        (p['molecule_id'], p['prop_key'].strip(), p['prop_value'],
         (p.get('group_name') or '通用属性').strip(), p.get('data_type') or 'text',
         p.get('unit') or '', p.get('source') or '', ts, ts))
    conn.execute('UPDATE molecules SET updated_at=? WHERE id=?', (ts, p['molecule_id']))
    log_activity(conn, 'action', 'property', cur.lastrowid,
                 '动作[mount-property] 分子 #%d 挂载属性 %s' % (p['molecule_id'], p['prop_key']))
    return {'property_id': cur.lastrowid}


def _act_update_property(conn, p):
    row = conn.execute('SELECT * FROM properties WHERE id=?', (p['property_id'],)).fetchone()
    from backend.domain.semantic import validate_property
    validate_property(conn,row['prop_key'],row['data_type'],p['prop_value'],row['unit'] or '')
    errs = ONT.validate_value(row['data_type'] or 'text', p['prop_value'])
    if errs:
        raise ValueError('属性值校验失败：' + '；'.join(errs))
    archive_property(conn, row, 'update')
    conn.execute('UPDATE properties SET prop_value=?, source=COALESCE(?, source), updated_at=? WHERE id=?',
                 (p['prop_value'], p.get('source'), now_str(), p['property_id']))
    log_activity(conn, 'action', 'property', p['property_id'],
                 '动作[update-property] 属性 #%d 值更新（旧值已留档）' % p['property_id'])
    return {'property_id': p['property_id']}


def _act_log_experiment(conn, p):
    y = p.get('yield_value')
    if y is not None:
        y = float(y)
        if not (0 <= y <= 100):
            raise ValueError('产率应在 0-100 之间')
    ts = now_str()
    code = next_code(conn, 'EXP', 'experiments')
    cur = conn.execute(
        'INSERT INTO experiments(molecule_id,exp_code,title,exp_type,operator,lab,started_at,ended_at,'
        ' status,goal,materials,procedure,conditions,result,yield_value,conclusion,attachment,created_at,updated_at)'
        ' VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
        (p['molecule_id'], code, p['title'].strip(), p.get('exp_type') or '合成',
         p.get('operator') or '', '', '', '', p.get('status') or '计划',
         p.get('goal') or '', '', p.get('procedure') or '', '', p.get('result') or '',
         y, p.get('conclusion') or '', '', ts, ts))
    conn.execute('UPDATE molecules SET updated_at=? WHERE id=?', (ts, p['molecule_id']))
    log_activity(conn, 'action', 'experiment', cur.lastrowid, '动作[log-experiment] 登记实验 %s' % code)
    return {'experiment_id': cur.lastrowid, 'exp_code': code}


def _act_link_molecules(conn, p):
    # 新写入只走 links 表，rel_type 中文别名映射为 link_type_id
    link_type_id = REL_TYPE_TO_ID.get(p['rel_type'], p['rel_type'])
    ts = now_str()
    from backend.domain.semantic import create_link
    rid = create_link(conn, 'molecule', p['from_id'], 'molecule', p['to_id'],
                      link_type_id, remark=p.get('remark') or '')
    log_activity(conn, 'action', 'relation', rid,
                 '动作[link-molecules] #%d -[%s]-> #%d' % (p['from_id'], p['rel_type'], p['to_id']))
    return {'relation_id': rid}


def _act_compute_and_mount(conn, p):
    row = conn.execute('SELECT smiles, name FROM molecules WHERE id=?', (p['molecule_id'],)).fetchone()
    if not row['smiles']:
        raise ValueError('该分子未填写 SMILES，无法计算描述符')
    d = ONT.compute_descriptors(row['smiles'])
    if not d.get('ok'):
        raise ValueError(d.get('error') or '描述符计算失败')
    ts = now_str()
    mounted = []
    for k, v in d['descriptors'].items():
        # 同名计算属性已存在则更新（并留档），否则新建
        old = conn.execute(
            "SELECT * FROM properties WHERE molecule_id=? AND prop_key=? AND group_name='计算描述符'",
            (p['molecule_id'], k)).fetchone()
        if old:
            archive_property(conn, old, 'update')
            conn.execute('UPDATE properties SET prop_value=?, source=?, data_type=?, updated_at=? WHERE id=?',
                         (str(v), 'RDKit计算', 'text' if k == '分子式' else 'number', ts, old['id']))
        else:
            conn.execute(
                "INSERT INTO properties(molecule_id,prop_key,prop_value,group_name,data_type,source,created_at,updated_at)"
                ' VALUES(?,?,?,?,?,?,?,?)',
                (p['molecule_id'], k, str(v), '计算描述符', 'text' if k == '分子式' else 'number', 'RDKit计算', ts, ts))
        mounted.append(k)
    conn.execute('UPDATE molecules SET updated_at=? WHERE id=?', (ts, p['molecule_id']))
    log_activity(conn, 'action', 'molecule', p['molecule_id'],
                 '动作[compute-and-mount-descriptors] 挂载 %d 项描述符' % len(mounted))
    return {'molecule_id': p['molecule_id'], 'mounted': mounted}


ACTION_HANDLERS = {
    'create-molecule': _act_create_molecule,
    'archive-molecule': _act_archive_molecule,
    'mount-property': _act_mount_property,
    'update-property': _act_update_property,
    'log-experiment': _act_log_experiment,
    'link-molecules': _act_link_molecules,
    'compute-and-mount-descriptors': _act_compute_and_mount,
}
from backend.domain.reaction_workspace import save_comparison, review_object
ACTION_HANDLERS.update({'save-comparison':save_comparison,'review-semantic-object':review_object})


def _execute_action(aid, body, conn):
    """
    动作执行核心（路由与工具流共用）：声明式参数校验 → 对象存在性校验 → handler 分发。
    成功返回 result dict；失败抛 ActionError / ValueError，由调用方决定 commit/rollback。
    """
    spec = _load_actions(conn).get(aid)
    if not spec:
        raise ActionError('未知动作类型：%s' % aid, 404)

    errs = ONT.validate_params(spec, body)
    if errs:
        raise ActionError('参数校验失败：' + '；'.join(errs), 422)

    # 对象存在性校验
    for pdef in spec['params']:
        t, name = pdef.get('type'), pdef['name']
        if t == 'object:molecule' and isinstance(body.get(name), int):
            if not conn.execute('SELECT 1 FROM molecules WHERE id=?', (body[name],)).fetchone():
                raise ActionError('分子 #%d 不存在' % body[name], 404)
        if t == 'object:property' and isinstance(body.get(name), int):
            if not conn.execute('SELECT 1 FROM properties WHERE id=?', (body[name],)).fetchone():
                raise ActionError('属性 #%d 不存在' % body[name], 404)
    if aid == 'link-molecules' and body.get('from_id') == body.get('to_id'):
        raise ActionError('源分子与目标分子不能相同', 422)
    if aid == 'compute-and-mount-descriptors' and not ONT.HAVE_RDKIT:
        raise ActionError('RDKit 未安装，无法执行该动作（pip install rdkit）', 422)

    # 按 handler 分发执行体（builtin / sql / http 三类）
    handler = spec.get('handler') or {'type': 'builtin', 'name': aid}
    htype = handler.get('type', 'builtin')
    if htype == 'builtin':
        hname = handler.get('name') or aid
        fn = ACTION_HANDLERS.get(hname)
        if not fn:
            raise ActionError('动作 %s 没有名为 %s 的 builtin 执行体' % (aid, hname), 501)
        return fn(conn, body)
    if htype == 'sql':
        return execute_sql_handler(conn, handler, body)
    if htype == 'http':
        return execute_http_handler(handler, body)
    raise ActionError('暂不支持的 handler 类型：%s' % htype, 501)


def run_action_core(aid,body,conn):
    from backend.ontology.contracts import input_schema
    from backend.domain.semantic import check,record_run,preconditions,map_result,create_link
    spec=_load_actions(conn).get(aid)
    if not spec: raise ActionError('未知动作类型：'+aid,404)
    check(input_schema(spec),body)
    if not conn.in_transaction: conn.execute('BEGIN')
    conn.execute('SAVEPOINT action_execution')
    try:
        preconditions(conn,spec.get('preconditions'),body)
        result=_execute_action(aid,body,conn)
        check(spec.get('output_schema',{'type':'object'}),result)
        mapped=map_result(conn,spec['result_mapping'],body,result) if spec.get('result_mapping') else None
        if aid!='save-comparison':
            run_id=record_run(conn,aid,body,result)
            if mapped: create_link(conn,spec['result_mapping']['type_id'],mapped,'action_run',run_id,'generated_by')
        conn.execute('RELEASE action_execution')
        return result
    except Exception:
        conn.execute('ROLLBACK TO action_execution'); conn.execute('RELEASE action_execution')
        raise

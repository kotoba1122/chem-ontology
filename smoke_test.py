# -*- coding: utf-8 -*-
"""冒烟测试：不启动服务器，用 Flask test_client 跑一遍主要接口。
运行： python smoke_test.py
"""
import json
import app as P

P.init_db()
c = P.app.test_client()
failures = []


def chk(name, ok, extra=''):
    print(('  PASS  ' if ok else '  FAIL  ') + name + (' | ' + str(extra) if extra else ''))
    if not ok:
        failures.append(name)


def get(path):
    r = c.get(path)
    return r.status_code, (r.get_json() or {})


def body(r):
    return r.get_json() or {}


print('\n== 元信息 ==')
code, d = get('/api/stats')
chk('stats', code == 200 and d['ok'], d.get('data'))
code, d = get('/api/property-defs')
chk('property-defs', code == 200 and len(d['data']) > 0, len(d.get('data', [])))

print('\n== 分子列表 / 搜索 ==')
code, d = get('/api/molecules?size=5')
chk('list', code == 200 and d['data']['total'] > 0, d['data']['total'])
mid = d['data']['items'][0]['id']
code, d = get('/api/molecules?q= COX &size=3')
chk('list-search', code == 200)

print('\n== 分子 CRUD ==')
r = c.post('/api/molecules', json={'name': '__smoke__苯', 'formula': 'C6H6', 'smiles': 'c1ccccc1', 'tags': ['溶剂', '芳香烃']})
created_id = body(r)['data']['id']
chk('create', body(r)['ok'], created_id)
r = c.get('/api/molecules/%d' % created_id)
mol = body(r)['data']
chk('detail', body(r)['ok'] and mol['tags'] == ['溶剂', '芳香烃'], mol['tags'])
r = c.put('/api/molecules/%d' % created_id, json={'owner': 'QA', 'mol_weight': 78.11})
chk('update', body(r)['ok'])
r = c.get('/api/molecules/%d' % created_id)
chk('update-check', body(r)['data']['owner'] == 'QA')
r = c.post('/api/molecules/%d/duplicate' % created_id)
dup_id = body(r)['data']['id']
chk('duplicate', body(r)['ok'])

print('\n== 属性 CRUD ==')
r = c.post('/api/molecules/%d/properties' % created_id,
           json={'prop_key': '沸点', 'prop_value': '80.1', 'group_name': '理化性质', 'data_type': 'range', 'unit': '°C'})
pid = body(r)['data']['id']
chk('prop-create', body(r)['ok'])
r = c.put('/api/properties/%d' % pid, json={'prop_value': '80.2'})
chk('prop-update', body(r)['ok'])
r = c.post('/api/molecules/%d/properties/bulk' % created_id,
           json={'lines': ['熔点=5.5', '密度:0.879', 'LogP\t2.13'], 'group_name': '理化性质'})
chk('prop-bulk', body(r)['data']['inserted'] == 3, body(r)['data'])
r = c.get('/api/molecules/%d' % created_id)
chk('prop-count', len(body(r)['data']['properties']) == 4, len(body(r)['data']['properties']))
r = c.delete('/api/properties/%d' % pid)
chk('prop-delete', body(r)['ok'])

print('\n== 实验记录 CRUD ==')
r = c.post('/api/molecules/%d/experiments' % created_id,
           json={'title': '硝化反应探索', 'operator': 'QA', 'status': '进行中', 'yield_value': 41.2})
eid = body(r)['data']['id']
chk('exp-create', body(r)['ok'])
r = c.put('/api/experiments/%d' % eid, json={'status': '完成', 'conclusion': '可行'})
chk('exp-update', body(r)['ok'])
r = c.get('/api/molecules/%d' % created_id)
chk('exp-check', body(r)['data']['experiments'][0]['status'] == '完成')
r = c.delete('/api/experiments/%d' % eid)
chk('exp-delete', body(r)['ok'])

print('\n== 图谱 / 搜索 / 关系 ==')
code, d = get('/api/graph?scope=molecule&molecule_id=%d' % created_id)
types = set(n['type'] for n in d['data']['nodes'])
chk('graph-scope', code == 200 and 'property' in types and 'group' in types, '%d nodes' % len(d['data']['nodes']))
code, d = get('/api/graph?scope=all&types=property,experiment,relation')
chk('graph-all', code == 200 and len(d['data']['nodes']) > 5, '%d nodes' % len(d['data']['nodes']))
code, d = get('/api/search?q=COX')
chk('search', code == 200 and len(d['data']['properties']) > 0, d['data']['properties'][:1])
r = c.post('/api/relations', json={'from_id': created_id, 'to_id': mid, 'rel_type': '类似物'})
chk('relation-create', body(r)['ok'])
r = c.get('/api/molecules/%d' % created_id)
chk('relation-check', len(body(r)['data']['relations']) == 1)

print('\n== 导入 / 导出 ==')
r = c.get('/api/export?molecule_id=%d' % mid)
export = r.get_json()
chk('export-one', bool(export['molecules']))
r = c.get('/api/export')
chk('export-all', len(r.get_json()['molecules']) > 1)
r = c.post('/api/import', json={'mode': 'merge', 'molecules': [{
    'name': '__smoke__导入测试', 'formula': 'H2O', 'tags': ['导入'],
    'properties': [{'prop_key': '沸点', 'prop_value': '100'}],
    'experiments': [{'title': '蒸馏', 'status': '完成'}]}]})
chk('import-merge', body(r)['data']['created'] == 1, body(r)['data'])
r = c.post('/api/import', json={'mode': 'merge', 'molecules': [{'name': '__smoke__导入测试', 'formula': 'D2O'}]})
chk('import-update', body(r)['data']['updated'] == 1, body(r)['data'])
r = c.post('/api/import/csv', json={'text': '名称,formula,smiles\n甲苯,C7H8,Cc1ccccc1'})
chk('import-csv', body(r)['data']['inserted'] == 1, body(r)['data'])
# 清理导入测试遗留数据，保证用例可重复执行
r = c.get('/api/molecules?size=500')
for it in body(r)['data']['items']:
    if it['name'] in ('__smoke__导入测试', '甲苯'):
        c.delete('/api/molecules/%d' % it['id'])

print('\n== 本体层：Ontology / Actions / Functions ==')
code, d = get('/api/health')
chk('health', code == 200 and d['data']['status'] == 'up')
code, d = get('/api/ontology')
onto = d['data']
# 方案 B 后对象类型为 7（molecule/property/experiment/tag + reaction/template/source）
chk('ontology', code == 200 and {'molecule','reaction','reaction_case','comparison','evidence'} <= {o['id'] for o in onto['object_types']} and onto['version'] >= 3 and len(onto['action_types']) >= 6,
    'objects=%d actions=%d rdkit=%s' % (len(onto['object_types']), len(onto['action_types']), onto['rdkit']))
code, d = get('/api/actions')
chk('actions-list', code == 200 and any(a['id'] == 'mount-property' for a in d['data']))

# 受控动作：创建分子（带 SMILES 自动回填）
r = c.post('/api/actions/create-molecule/execute',
           json={'name': '__smoke__动作苯酚', 'smiles': 'c1ccc(O)cc1', 'category': '小分子'})
amid = body(r).get('data', {}).get('molecule_id')
chk('action-create-mol', body(r)['ok'] and amid, body(r).get('data'))
# 参数校验：缺必填
r = c.post('/api/actions/create-molecule/execute', json={})
chk('action-validate-required', r.status_code == 422 and not body(r)['ok'])
# 参数校验：枚举越界
r = c.post('/api/actions/link-molecules/execute',
           json={'from_id': amid, 'to_id': mid, 'rel_type': '不存在的关系'})
chk('action-validate-enum', r.status_code == 422)
# 挂载属性：强类型校验（错误值应被拒绝）
r = c.post('/api/actions/mount-property/execute',
           json={'molecule_id': amid, 'prop_key': '熔点', 'prop_value': '不是数字', 'data_type': 'number'})
chk('action-mount-bad-value', r.status_code == 422, body(r).get('error'))
r = c.post('/api/actions/mount-property/execute',
           json={'molecule_id': amid, 'prop_key': '熔点', 'prop_value': '42.5', 'data_type': 'number', 'unit': '°C'})
apid = body(r).get('data', {}).get('property_id')
chk('action-mount-property', body(r)['ok'], apid)
# 更新属性 → 历史留档
r = c.post('/api/actions/update-property/execute', json={'property_id': apid, 'prop_value': '43.0'})
chk('action-update-property', body(r)['ok'])
code, d = get('/api/properties/%d/history' % apid)
# 历史表按 id DESC 排列，取最新一条验证（历史表永久留档，库重建后旧记录可能撞 property_id）
chk('property-history', code == 200 and len(d['data']) >= 1 and d['data'][0]['prop_value'] == '42.5',
    d['data'][:1])
# 登记实验动作 + 产率校验
r = c.post('/api/actions/log-experiment/execute',
           json={'molecule_id': amid, 'title': '动作登记实验', 'yield_value': 55})
chk('action-log-exp', body(r)['ok'], body(r).get('data'))
r = c.post('/api/actions/log-experiment/execute',
           json={'molecule_id': amid, 'title': 'bad', 'yield_value': 300})
chk('action-yield-range', r.status_code == 422)
# 建立关系
r = c.post('/api/actions/link-molecules/execute',
           json={'from_id': amid, 'to_id': mid, 'rel_type': '类似物'})
chk('action-link', body(r)['ok'])
# 归档
r = c.post('/api/actions/archive-molecule/execute', json={'molecule_id': amid})
chk('action-archive', body(r)['ok'])

# Functions（RDKit 可选，未安装时也应返回结构化结果）
r = c.post('/api/functions/validate-smiles', json={'smiles': 'c1ccccc1'})
chk('func-validate-smiles', body(r)['ok'], body(r).get('data'))
r = c.post('/api/functions/compute-descriptors', json={'smiles': 'c1ccc(O)cc1'})
fd = body(r).get('data', {})
chk('func-descriptors', body(r)['ok'] and ('descriptors' in fd or fd.get('available') is False), fd)
if fd.get('ok'):
    chk('func-descriptors-content', abs(fd['descriptors']['精确分子量'] - 94.11) < 0.1,
        fd['descriptors'].get('精确分子量'))
r = c.get('/api/molecules/%d/depict.svg' % amid)
chk('depict-svg', r.status_code in (200, 404), r.status_code)

print('\n== 级联删除 ==')
r = c.delete('/api/molecules/%d' % created_id)
chk('delete-mol', body(r)['ok'])
r = c.get('/api/molecules/%d' % created_id)
chk('delete-cascade', body(r)['ok'] is False)
r = c.delete('/api/molecules/%d' % dup_id)
chk('delete-dup', body(r)['ok'])
if amid:
    r = c.delete('/api/molecules/%d' % amid)
    chk('delete-action-mol', body(r)['ok'])
code, d = get('/api/activity?limit=5')
chk('activity', code == 200 and len(d['data']) > 0)

print('\n== 多项目隔离 ==')
import os as _os
from backend.core.config import BASE_DIR as _BASE, DATA_DIR as _DATA
_t1_db = _os.path.join(_DATA, 'proj_smoke_t1.db')
# 1. 新建项目
r = c.post('/api/projects', json={'id': 'smoke_t1', 'name': '冒烟测试项目'})
chk('project-create', body(r)['ok'] and _os.path.exists(_t1_db), body(r).get('data'))
# 2. 带 X-Project-Id 写数据：只写进 t1 库，default 库不可见
r = c.post('/api/molecules', json={'name': '__smoke_t1__项目内分子'},
           headers={'X-Project-Id': 'smoke_t1'})
_t1_mid = body(r).get('data', {}).get('id')
code, d = get('/api/molecules?q=__smoke_t1__')  # 不带 header，走 default
_in_default = any(it['name'] == '__smoke_t1__项目内分子' for it in d['data']['items'])
r2 = c.get('/api/molecules?q=__smoke_t1__', headers={'X-Project-Id': 'smoke_t1'})
_in_t1 = any(it['name'] == '__smoke_t1__项目内分子' for it in body(r2)['data']['items'])
chk('project-isolation', bool(_t1_mid) and _in_t1 and not _in_default,
    't1_mid=%s in_t1=%s in_default=%s' % (_t1_mid, _in_t1, _in_default))
# 3. 删除项目：库文件移入回收站
r = c.delete('/api/projects/smoke_t1')
_trash = _os.path.join(_DATA, '.trash')
_moved = (not _os.path.exists(_t1_db)) and _os.path.isdir(_trash) and \
         any(f.startswith('smoke_t1_') for f in _os.listdir(_trash))
chk('project-delete', body(r)['ok'] and _moved, 'db_exists=%s' % _os.path.exists(_t1_db))

print('\n== Action Handler 三类（builtin/sql/http）==')
# 1. SQL handler：建 action → 执行成功
r = c.post('/api/admin/action-types', json={
    'id': 'smoke-sql-touch', 'label': '冒烟SQL', 'target_type': 'molecule',
    'params': [{'name': 'molecule_id', 'label': '分子', 'type': 'object:molecule', 'required': True}],
    'handler': {'type': 'sql',
                'template': 'UPDATE molecules SET updated_at=? WHERE id=?',
                'params': ['now', 'molecule_id']}})
chk('admin-create-sql-action', body(r)['ok'], body(r).get('error'))
r = c.post('/api/actions/smoke-sql-touch/execute', json={'molecule_id': mid})
chk('exec-sql-handler', body(r)['ok'] and body(r)['data']['rows_affected'] >= 1, body(r).get('data'))
# 2. HTTP handler：指向 httpbin.org/post（无网络时跳过执行）
r = c.post('/api/admin/action-types', json={
    'id': 'smoke-http-echo', 'label': '冒烟HTTP', 'target_type': 'molecule',
    'params': [{'name': 'smiles', 'label': 'SMILES', 'type': 'string'}],
    'handler': {'type': 'http', 'method': 'POST', 'url': 'https://httpbin.org/post',
                'body': {'smiles': '${smiles}'}, 'timeout': 15,
                'result_map': {'url': 'echo_url'}}})
chk('admin-create-http-action', body(r)['ok'], body(r).get('error'))
r = c.post('/api/actions/smoke-http-echo/execute', json={'smiles': 'c1ccccc1'})
if body(r)['ok']:
    chk('exec-http-handler', body(r)['data'].get('echo_url') == 'https://httpbin.org/post', body(r)['data'])
else:
    print('  SKIP  exec-http-handler | 网络不可用：%s' % body(r).get('error'))
# 3. 危险 SQL（DROP TABLE）→ 422 被拒
r = c.post('/api/admin/action-types', json={
    'id': 'smoke-sql-evil', 'label': '危险SQL',
    'handler': {'type': 'sql', 'template': 'DROP TABLE molecules', 'params': []}})
chk('admin-reject-drop', r.status_code == 422 and not body(r)['ok'], body(r).get('error'))
# 4. builtin name 不在注册表 → 422 被拒
r = c.post('/api/admin/action-types', json={
    'id': 'smoke-bad-builtin', 'label': '坏builtin',
    'handler': {'type': 'builtin', 'name': 'not-exists'}})
chk('admin-reject-bad-builtin', r.status_code == 422, body(r).get('error'))
# 清理冒烟动作定义
c.delete('/api/admin/action-types/smoke-sql-touch')
c.delete('/api/admin/action-types/smoke-http-echo')

print('\n== Link-as-Object（关系挂属性）==')
# 准备两个分子
r = c.post('/api/molecules', json={'name': '__smoke_link_A'})
_lka = body(r)['data']['id']
r = c.post('/api/molecules', json={'name': '__smoke_link_B'})
_lkb = body(r)['data']['id']
# 1. POST /api/relations 带 props → 详情返回 props
r = c.post('/api/relations', json={'from_id': _lka, 'to_id': _lkb, 'rel_type': '前体',
                                   'props': {'转化率': '92'}})
_lkid = body(r)['data']['id']
chk('link-create-props', body(r)['ok'] and _lkid, body(r).get('data'))
r = c.get('/api/molecules/%d' % _lkb)
_rels = body(r)['data']['relations']
chk('link-read-props', len(_rels) == 1 and _rels[0]['props'].get('转化率') == '92'
    and _rels[0]['rel_type'] == '前体', _rels[:1])
# 2. /api/graph 的 edges 返回 props
code, d = get('/api/graph?scope=all&types=relation&limit=200')
_edges = d['data']['edges']
chk('graph-edge-props', any(e.get('link_id') == _lkid and e.get('props', {}).get('转化率') == '92'
                            for e in _edges), _edges[:1])
# 3. relations 老数据已迁移到 links（links 非空即可，幂等不重复搬）
from backend.core.db import get_db as _get_db
_conn = _get_db('default')
_lcnt = _conn.execute('SELECT COUNT(*) c FROM links').fetchone()['c']
_rcnt = _conn.execute('SELECT COUNT(*) c FROM relations').fetchone()['c']
_conn.close()
chk('links-migrated', _lcnt >= _rcnt and _lcnt > 0, 'links=%d relations=%d' % (_lcnt, _rcnt))
c.delete('/api/molecules/%d' % _lka)
c.delete('/api/molecules/%d' % _lkb)

print('\n== 多格式数据导入 ==')
import base64 as _b64
import io as _io
# 造一个 3 行的 xlsx
import openpyxl as _opx
_wb = _opx.Workbook(); _ws = _wb.active
_ws.append(['名称', 'formula', 'smiles', 'cas', '熔点'])
for _row in [('__imp_阿司匹林', 'C9H8O4', 'CC(=O)Oc1ccccc1C(=O)O', '000-90-01', '135'),
             ('__imp_对乙酰氨基酚', 'C8H9NO2', 'CC(=O)Nc1ccc(O)cc1', '000-90-02', '169'),
             ('__imp_咖啡因', 'C8H10N4O2', 'Cn1cnc2c1c(=O)n(C)c(=O)n2C', '000-90-03', '238')]:
    _ws.append(list(_row))
_buf = _io.BytesIO(); _wb.save(_buf)
_xlsx_b64 = _b64.b64encode(_buf.getvalue()).decode()

# 1. xlsx preview：列 + 建议映射
r = c.post('/api/import/preview', json={'format': 'xlsx', 'content': _xlsx_b64})
_d = body(r)['data']
chk('import-preview-xlsx', body(r)['ok'] and _d['columns'] == ['名称', 'formula', 'smiles', 'cas', '熔点']
    and _d['suggested_mapping']['cas'] == 'cas', _d['suggested_mapping'])
# 2. xlsx commit：3 行建 3 个分子
r = c.post('/api/import/commit', json={
    'format': 'xlsx', 'content': _xlsx_b64, 'dedup_key': 'cas', 'mode': 'merge',
    'mapping': {'名称': 'name', 'formula': 'formula', 'smiles': 'smiles', 'cas': 'cas', '熔点': 'prop:熔点'}})
_d = body(r)['data']
chk('import-commit-xlsx', _d['created'] == 3 and not _d['errors'], _d)
# 3. 同 CAS 二次导入 mode=merge → updated=1
r = c.post('/api/import/commit', json={
    'format': 'xlsx', 'content': _xlsx_b64, 'dedup_key': 'cas', 'mode': 'merge',
    'mapping': {'名称': 'name', 'formula': 'formula', 'smiles': 'smiles', 'cas': 'cas', '熔点': 'prop:熔点'}})
_d = body(r)['data']
chk('import-merge-cas', _d['updated'] == 3 and _d['created'] == 0, _d)
# 4. sdf：建分子 + SD tag 挂属性（无 RDKit 时跳过）
_sdf = ('__imp_sdf_mol\n  Kimi\n\n  2  1  0  0  0  0            999 V2000\n'
        '    0.0000    0.0000    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0\n'
        '    1.2000    0.0000    0.0000 O   0  0  0  0  0  0  0  0  0  0  0  0\n'
        '  1  2  2  0\nM  END\n>  <LOT>\nL-001\n\n$$$$\n')
r = c.post('/api/import/commit', json={
    'format': 'sdf', 'content': _sdf, 'dedup_key': 'none', 'mode': 'append',
    'mapping': {'smiles': 'smiles', 'name': 'name', 'LOT': 'prop:批号'}})
if r.status_code == 422 and 'RDKit' in str(body(r).get('error')):
    print('  SKIP  import-sdf | RDKit 未安装')
else:
    _d = body(r)['data']
    chk('import-sdf', _d['created'] == 1, _d)
# 5. smiles 列表导入（无表头）
r = c.post('/api/import/commit', json={
    'format': 'smiles', 'content': 'c1ccccc1 __imp_苯\nCCO __imp_乙醇',
    'mapping': {'smiles': 'smiles', 'name': 'name'}, 'dedup_key': 'none', 'mode': 'append'})
_d = body(r)['data']
chk('import-smiles-list', _d['created'] == 2, _d)
# 清理导入的分子
r = c.get('/api/molecules?size=500')
for it in body(r)['data']['items']:
    if it['name'].startswith('__imp_'):
        c.delete('/api/molecules/%d' % it['id'])

print('\n== LLM 接入层 ==')
from backend.agent import llm as _LLM
# 1. /api/llm/config：返回 model 与配置状态，不泄露 key
r = c.get('/api/llm/config')
_d = body(r)['data']
chk('llm-config', body(r)['ok'] and 'model' in _d and 'configured' in _d
    and 'sk-' not in str(_d), _d)
# 2. /api/llm/chat：无 key → 503；有 key → 返回中文内容
r = c.post('/api/llm/chat', json={'messages': [{'role': 'user', 'content': '你好'}]})
if not _LLM.is_configured():
    chk('llm-chat-no-key', r.status_code == 503 and 'DASHSCOPE_API_KEY' in str(body(r).get('error')),
        r.status_code)
    print('  SKIP  llm-chat-live | 未配置 DASHSCOPE_API_KEY')
else:
    chk('llm-chat-live', body(r)['ok'] and body(r)['data']['content'], body(r).get('data', {}).get('content'))
# 3. /api/llm/logs：审计接口可用
r = c.get('/api/llm/logs?limit=10')
chk('llm-logs', body(r)['ok'] and isinstance(body(r)['data'], list), len(body(r)['data']))

print('\n== 工具流 Agent ==')
from backend.agent import tools as _TOOLS
from backend.core.db import get_db as _get_db2
_conn = _get_db2('default')
# 1. build_tools_schema：schema 合法且包含 create-molecule
_tools = _TOOLS.build_tools_schema(_conn)
_cm = next((t for t in _tools if t['function']['name'] == 'create-molecule'), None)
chk('tools-schema', _cm is not None and 'name' in _cm['function']['parameters']['properties']
    and 'name' in _cm['function']['parameters']['required'], len(_tools))
# 2. execute_tool：直接执行 mount-property（不经 HTTP / LLM）
r = c.post('/api/molecules', json={'name': '__smoke_agent__分子'})
_amid = body(r)['data']['id']
_res = _TOOLS.execute_tool('mount-property', {'molecule_id': _amid, 'prop_key': '来源',
                                              'prop_value': '工具流测试'}, _conn)
chk('tools-execute', _res['ok'] and _res['data'].get('property_id'), _res)
# 3. 危险动作：archive-molecule 无 token → requires_confirm；带 token → 执行成功
_res = _TOOLS.execute_tool('archive-molecule', {'molecule_id': _amid}, _conn)
_requires = (not _res['ok']) and _res.get('requires_confirm') and _res.get('confirm_token')
_res2 = _TOOLS.execute_tool('archive-molecule', {'molecule_id': _amid}, _conn,
                            confirm_token=_res.get('confirm_token'))
chk('tools-danger-confirm', _requires and _res2['ok'],
    {'first': _res.get('requires_confirm'), 'second': _res2.get('ok')})
_conn.close()
c.delete('/api/molecules/%d' % _amid)
# 4. Agent 接口：无 key → 503；有 key → 跑通工具流
r = c.post('/api/llm/agent', json={'message': '把分子 #1 算一下描述符'})
if not _LLM.is_configured():
    chk('agent-no-key', r.status_code == 503, r.status_code)
    print('  SKIP  agent-live | 未配置 DASHSCOPE_API_KEY')
else:
    _d = body(r)['data']
    chk('agent-live', body(r)['ok'] and _d.get('steps'), _d.get('answer'))
# workflow_runs 查询接口可用
r = c.get('/api/llm/agent/runs?limit=5')
chk('agent-runs-api', body(r)['ok'] and isinstance(body(r)['data'], list))

print('\n== 本体理解评判 ==')
# 1. 空 requirement → 400
r = c.post('/api/llm/understand', json={'requirement': ''})
chk('understand-empty', r.status_code == 400)
# 2. 无 key → 503；有 key → 返回结构化评分并落库
r = c.post('/api/llm/understand', json={'requirement': '找能催化 Suzuki 偶联的配体'})
if not _LLM.is_configured():
    chk('understand-no-key', r.status_code == 503, r.status_code)
    print('  SKIP  understand-live | 未配置 DASHSCOPE_API_KEY')
else:
    _d = body(r)['data']
    chk('understand-live', body(r)['ok'] and _d.get('supported') in ('full', 'partial', 'none')
        and isinstance(_d.get('score'), int), _d.get('score'))
    _conn = _get_db2('default')
    _j = _conn.execute('SELECT COUNT(*) c FROM llm_judgements').fetchone()['c']
    _conn.close()
    chk('understand-logged', _j > 0, _j)

print('\n== 本体管理 API（Task 9）==')
# 1. 建 object-type 'reaction'（带 props 字段 schema）→ 成功
r = c.post('/api/admin/object-types', json={
    'id': 'smoke-reaction', 'label': '反应', 'parent_id': 'molecule',
    'props': [{'name': '底物', 'label': '底物', 'data_type': 'text', 'required': False},
              {'name': 'TOF', 'label': 'TOF', 'data_type': 'number'}]})
chk('admin-create-object', body(r)['ok'], body(r).get('error'))
# 2. 建 action-type 引用不存在的 target_type → 422
r = c.post('/api/admin/action-types', json={
    'id': 'smoke-bad-target', 'label': '坏引用', 'target_type': 'not-exist-type',
    'handler': {'type': 'builtin', 'name': 'archive-molecule'}})
chk('admin-bad-target-422', r.status_code == 422, body(r).get('error'))
# 3. 试删内置 'create-molecule' → 403
r = c.delete('/api/admin/action-types/create-molecule')
chk('admin-del-builtin-403', r.status_code == 403, body(r).get('error'))
# 4. handler 实时预览 → 返回 OpenAI tools schema
r = c.post('/api/admin/action-types/preview', json={
    'id': 'smoke-preview', 'label': '预览',
    'params': [{'name': 'molecule_id', 'label': '分子', 'type': 'object:molecule', 'required': True}],
    'handler_json': {'type': 'builtin', 'name': 'archive-molecule'}})
_d = body(r).get('data', {})
chk('admin-handler-preview', body(r)['ok'] and _d.get('function', {}).get('parameters', {})
    .get('properties', {}).get('molecule_id', {}).get('type') == 'integer', _d)
# 附加：ontology/full 与 validate
r = c.get('/api/admin/ontology/full')
chk('admin-ontology-full', body(r)['ok'] and len(body(r)['data']['object_types']) >= 4)
r = c.post('/api/admin/ontology/validate', json={
    'link_types': [{'id': 'smoke-bad-link', 'from_type': 'ghost', 'to_type': 'molecule'}]})
chk('admin-ontology-validate', body(r)['ok'] and body(r)['data']['valid'] is False
    and body(r)['data']['errors'], body(r)['data'].get('errors'))
c.delete('/api/admin/object-types/smoke-reaction')

print('\n== 催化剂专区 ==')
# 造一个催化剂分子并挂属性
r = c.post('/api/molecules', json={'name': '__smoke_Pd_C', 'category': '催化剂', 'smiles': '[Pd]'})
_cid = body(r)['data']['id']
c.post('/api/molecules/%d/properties' % _cid,
       json={'prop_key': '套用次数', 'prop_value': '3', 'group_name': '催化剂性能', 'data_type': 'number'})
c.post('/api/molecules/%d/properties' % _cid,
       json={'prop_key': 'TOF', 'prop_value': '120', 'group_name': '催化剂性能', 'data_type': 'number'})
# 1. /api/catalysts 聚合：催化剂可见且带套用次数/TOF
r = c.get('/api/catalysts?sort=used_count')
_cats = body(r)['data']
_hit = next((x for x in _cats if x['id'] == _cid), None)
chk('catalysts-list', _hit is not None and _hit['used_count'] == 3 and _hit['tof'] == 120,
    {'found': bool(_hit), 'total': len(_cats)})
# 2. /api/catalysts/<id>/performance 返回结构完整
r = c.get('/api/catalysts/%d/performance' % _cid)
_d = body(r)['data']
chk('catalyst-performance', body(r)['ok'] and 'links' in _d and 'experiments' in _d,
    {'links': len(_d['links']), 'exps': len(_d['experiments'])})
c.delete('/api/molecules/%d' % _cid)

print('\n== 方案 B：反应级导入 ==')
_RXN_CSV = (
    'original_rxn,source,year,confidence,ID,reaction_hash,reactants,products,'
    'retro_template,template_hash,reagents,Yield,canonical_rxn\n'
    # 行 1：Pd 催化剂 + THF 溶剂 + 水
    'CC(=O)Cl.c1ccccc1>>CC(=O)c1ccccc1,USPTO,2021,0.95,US-0001,smoke_hash_001,'
    'CC(=O)Cl.c1ccccc1,CC(=O)c1ccccc1,[Mg:1]>>[CH2:1],tpl_hash_001,'
    'O.[Pd].C1CCOC1,92,CC(=O)Cl.c1ccccc1>>CC(=O)c1ccccc1\n'
    # 行 2：与行 1 同 reaction_hash（应去重），反应物相同（分子应复用）
    'CC(=O)Cl.c1ccccc1>>CC(=O)c1ccccc1,USPTO,2021,0.95,US-0001,smoke_hash_001,'
    'CC(=O)Cl.c1ccccc1,CC(=O)c1ccccc1,[Mg:1]>>[CH2:1],tpl_hash_001,'
    'O.[Pd].C1CCOC1,92,CC(=O)Cl.c1ccccc1>>CC(=O)c1ccccc1\n'
    # 行 3：不同反应，同模板同来源
    'CCO.O=C=O>>CCOC(=O)O,USPTO,2022,0.88,US-0001,smoke_hash_002,'
    'CCO.O=C=O,CCOC(=O)O,[Mg:1]>>[CH2:1],tpl_hash_001,[Cu],55,CCO.O=C=O>>CCOC(=O)O\n'
)

# 1. 预览（干跑，不写库）
r = c.post('/api/import/reactions/preview', json={'content': _RXN_CSV})
_d = body(r).get('data') or {}
chk('rxn-import-preview', body(r)['ok'] and _d.get('total_rows') == 3
    and _d['stats']['reactions_new'] == 2 and _d['stats']['reactions_dup'] == 1,
    _d.get('stats'))
# 预览后库内不应有冒烟反应（验证干跑回滚）
from backend.core.db import get_db as _gdb
_conn = _gdb('default')
_dry_cnt = _conn.execute(
    "SELECT COUNT(*) c FROM reactions WHERE reaction_hash LIKE 'smoke_hash_%'").fetchone()['c']
_conn.close()
chk('rxn-preview-dry-run', _dry_cnt == 0, _dry_cnt)
# 2. 正式提交
r = c.post('/api/import/reactions/commit', json={'content': _RXN_CSV})
_d = body(r).get('data') or {}
chk('rxn-import-commit', body(r)['ok'] and _d.get('reactions_new') == 2
    and _d.get('templates_new') == 1 and _d.get('sources_new') == 1
    and not _d.get('errors'), _d)
# 3. 重复提交：3 行全部命中已有 hash（行1/2 同 hash），链接幂等不增
r = c.post('/api/import/reactions/commit', json={'content': _RXN_CSV})
_d2 = body(r).get('data') or {}
chk('rxn-import-dedup', _d2.get('reactions_new') == 0 and _d2.get('reactions_dup') == 3
    and _d2.get('links_new') == 0, _d2)
# 4. 库内核对：反应 2 条、金属试剂建成催化剂、溶剂链接存在、模板去重为 1
_conn = _gdb('default')
_rxn_cnt = _conn.execute(
    "SELECT COUNT(*) c FROM reactions WHERE reaction_hash LIKE 'smoke_hash_%'").fetchone()['c']
_cat_cnt = _conn.execute(
    "SELECT COUNT(DISTINCT m.id) c FROM links l JOIN molecules m ON m.id=l.to_id"
    " WHERE l.link_type_id='has_catalyst' AND l.from_kind='reaction'"
    " AND m.category='催化剂'").fetchone()['c']
_solv_cnt = _conn.execute(
    "SELECT COUNT(*) c FROM links WHERE link_type_id='has_solvent' AND from_kind='reaction'"
    ).fetchone()['c']
_tpl_cnt = _conn.execute(
    "SELECT COUNT(*) c FROM templates WHERE template_hash='tpl_hash_001'").fetchone()['c']
_conn.close()
chk('rxn-db-check', _rxn_cnt == 2 and _cat_cnt >= 2 and _solv_cnt >= 2 and _tpl_cnt == 1,
    {'rxn': _rxn_cnt, 'cat': _cat_cnt, 'solv': _solv_cnt, 'tpl': _tpl_cnt})
# 5. 图谱：types 含 reaction 时出现 rxn/tpl/src 节点与反应级边
code, d = get('/api/graph?scope=all&types=reaction,template,source&limit=50')
_ntypes = {n['type'] for n in d['data']['nodes']}
chk('rxn-graph', code == 200 and {'reaction', 'template', 'source'} <= _ntypes
    and any(e.get('label') == '催化' for e in d['data']['edges']),
    {'types': sorted(_ntypes)})
# 6. scope=reaction 一度子树
_rid = next((n.get('reaction_id') for n in d['data']['nodes'] if n['type'] == 'reaction'), None)
code, d = get('/api/graph?scope=reaction&reaction_id=%s&types=reaction,template,source' % _rid)
chk('rxn-graph-scope', code == 200 and any(n['type'] == 'reaction' for n in d['data']['nodes']),
    len(d['data']['nodes']))
# 7. 催化剂专区：新 has_catalyst 链接计入 reaction_count
r = c.get('/api/catalysts?limit=200')
_pds = [x for x in body(r)['data'] if x.get('smiles') == '[Pd]' and x['reaction_count'] >= 1]
chk('rxn-catalyst-agg', len(_pds) >= 1, len(_pds))
# 8. 催化剂性能接口带 reactions 字段
if _pds:
    r = c.get('/api/catalysts/%d/performance' % _pds[0]['id'])
    _d = body(r).get('data') or {}
    chk('rxn-catalyst-perf', body(r)['ok'] and 'reactions' in _d and len(_d['reactions']) >= 1,
        {'rxns': len(_d.get('reactions', []))})
    # 9. 旧分子详情 relations 不混入反应级链接（id 碰撞回归）
    r = c.get('/api/molecules/%d' % _pds[0]['id'])
    _rels = body(r).get('data', {}).get('relations', [])
    chk('rxn-no-kind-leak', all(x['link_type_id'] not in
        ('has_catalyst', 'has_reactant', 'has_product') for x in _rels), len(_rels))
# 清理：删除冒烟造的反应/模板/来源与反应级链接（分子可能与其他数据共享，保留无害）
_conn = _gdb('default')
_rids = [r['id'] for r in _conn.execute(
    "SELECT id FROM reactions WHERE reaction_hash LIKE 'smoke_hash_%'")]
if _rids:
    _marks = ','.join('?' * len(_rids))
    _conn.execute("DELETE FROM links WHERE from_kind='reaction' AND from_id IN (%s)" % _marks, _rids)
    _conn.execute('DELETE FROM reactions WHERE id IN (%s)' % _marks, _rids)
_conn.execute("DELETE FROM templates WHERE template_hash='tpl_hash_001'")
_conn.execute("DELETE FROM sources WHERE source='USPTO' AND patent_id='US-0001'")
_conn.commit()
_conn.close()

# ============================================================
print('\n== 知识库改造验收 ==')
import time as _time
from backend.domain.display import display_name as _dn, parse_aliases as _pa

# 1. 迁移幂等：schema_version=2、新列存在、WAL 生效
_conn = _gdb('default')
_ver = _conn.execute('SELECT MAX(version) v FROM schema_version').fetchone()['v']
_cols = {r['name'] for r in _conn.execute('PRAGMA table_info(molecules)')}
_wal = _conn.execute('PRAGMA journal_mode').fetchone()[0]
_conn.execute("INSERT INTO tasks(id,kind,status,created_at) VALUES('__smoke_task__','t','queued','')")
_conn.execute("DELETE FROM tasks WHERE id='__smoke_task__'")
_conn.commit()
_conn.close()
chk('kb-migration', _ver >= 2 and {'name_zh', 'name_en', 'aliases'} <= _cols and _wal == 'wal',
    {'version': _ver, 'wal': _wal})

# 2. 化学实体：创建乙醇（中文名/英文名/别名），display_name 派生正确
r = c.post('/api/molecules', json={
    'name_zh': '乙醇', 'name_en': 'Ethanol', 'aliases': ['酒精', '羟基乙烷'],
    'formula': 'C2H5OH', 'smiles': 'CCO', 'category': '小分子'})
_eth_id = body(r)['data']['id']
r = c.get('/api/molecules/%d' % _eth_id)
_m = body(r)['data']
chk('kb-ethanol-create', _m['name_zh'] == '乙醇' and _m['name_en'] == 'Ethanol'
    and _m['display_name'] == '乙醇' and _m['aliases'] == ['酒精', '羟基乙烷'],
    {'display': _m['display_name'], 'aliases': _m['aliases']})
chk('kb-ethanol-code-intact', _m['code'].startswith('MOL-'), _m['code'])

# 3. 统一搜索：中文名 / 英文名 / 别名 / 分子式 / code 都能命中
_hits = {}
for _q in ('乙醇', 'Ethanol', '酒精', 'C2H5OH', _m['code']):
    r = c.get('/api/chemicals/search?q=%s' % _q)
    _hits[_q] = any(x['id'] == _eth_id for x in body(r)['data']['items'])
chk('kb-search-all', all(_hits.values()), _hits)
# 旧全局搜索也能搜中文
code, d = get('/api/search?q=乙醇')
chk('kb-legacy-search-zh', any(x['id'] == _eth_id for x in d['data']['molecules']))

# 4. display_name 优先级：name_zh 空时回落 name
chk('kb-display-priority',
    _dn({'name_zh': '', 'name': 'Benzene', 'code': 'MOL-9'}) == 'Benzene'
    and _dn({'name_zh': '乙醇', 'name': 'X', 'code': 'MOL-1'}) == '乙醇'
    and _dn({'code': 'MOL-5'}) == 'MOL-5'
    and _pa('酒精,羟基乙烷； spirit') == ['酒精', '羟基乙烷', 'spirit'])

# 5. 别名更新接口
r = c.put('/api/chemicals/%d/names' % _eth_id, json={'aliases': '酒精,无水乙醇'})
chk('kb-alias-update', body(r)['ok'] and body(r)['data']['aliases'] == ['酒精', '无水乙醇'],
    body(r)['data'].get('aliases'))

# 6. 关系校验：不存在的分子拒绝；正常关系返回 other_display
r = c.post('/api/molecules', json={'name_zh': '苯', 'name_en': 'Benzene',
                                   'formula': 'C6H6', 'smiles': 'c1ccccc1'})
_bz_id = body(r)['data']['id']
r = c.post('/api/relations', json={'from_id': _eth_id, 'to_id': 999999, 'rel_type': '相关'})
chk('kb-link-validate', r.status_code == 400 and not body(r)['ok'], r.status_code)
r = c.post('/api/relations', json={'from_id': _eth_id, 'to_id': _bz_id, 'rel_type': '类似物'})
_link_ok = body(r)['ok']
r = c.get('/api/molecules/%d' % _eth_id)
_rel = [x for x in body(r)['data']['relations'] if x['other_id'] == _bz_id]
chk('kb-link-display', _link_ok and _rel and _rel[0]['other_display'] == '苯',
    _rel[0]['other_display'] if _rel else None)

# 7. 任务机制：异步导入 queued→running→success，真实进度，无 sleep
_KB_CSV = (
    'original_rxn,source,year,confidence,ID,reaction_hash,reactants,products,'
    'retro_template,template_hash,reagents,Yield,canonical_rxn\n'
    'CCO.O=O>>CC=O.O,JACS,2020,0.9,KB-1,kb_smoke_hash_001,'
    'CCO.O=O,CC=O.O,[Mg:1]>>[CH2:1],kb_tpl_001,[Cu],85,CCO.O=O>>CC=O.O\n')
r = c.post('/api/import/reactions/commit_async', json={'content': _KB_CSV})
_tid = body(r)['data']['task_id']
chk('kb-task-submit', bool(_tid), _tid)
_task = {}
for _ in range(100):
    r = c.get('/api/tasks/%s' % _tid)
    _task = body(r)['data']
    if _task['status'] in ('success', 'failed', 'cancelled'):
        break
    _time.sleep(0.1)  # 测试轮询间隔（非业务延迟）
chk('kb-task-lifecycle', _task['status'] == 'success' and _task['progress'] == 100
    and _task['result']['reactions_new'] == 1,
    {'status': _task.get('status'), 'progress': _task.get('progress'), 'stage': _task.get('stage')})
r = c.get('/api/tasks')
chk('kb-task-list', any(t['id'] == _tid for t in body(r)['data']))

# 8. 结构化方程式：reactants/products 来自 links，含箭头，催化不混入产物
_conn = _gdb('default')
_krid = _conn.execute(
    "SELECT id FROM reactions WHERE reaction_hash='kb_smoke_hash_001'").fetchone()['id']
_conn.close()
r = c.get('/api/reactions/%d' % _krid)
_rxn = body(r)['data']
_eq = _rxn['equation_struct']
chk('kb-equation-struct', '→' in _eq['equation'] and len(_eq['reactants']) == 2
    and len(_eq['products']) == 2 and len(_eq['catalysts']) == 1
    and _eq['yield_value'] == 85, _eq['equation'])
chk('kb-cat-not-in-products', all(p['mol_id'] != _eq['catalysts'][0]['mol_id']
    for p in _eq['products']))
# 参与物分子注入了 display_name
_r0 = body(r)['data']['molecules']['has_reactant'][0]
chk('kb-rxn-mol-display', bool(_r0.get('display_name')), _r0.get('display_name'))

# 清理：乙醇 / kb 反应与关联
_conn = _gdb('default')
_conn.execute("DELETE FROM links WHERE from_kind='reaction' AND from_id=?", (_krid,))
_conn.execute("DELETE FROM reactions WHERE id=?", (_krid,))
_conn.execute("DELETE FROM templates WHERE template_hash='kb_tpl_001'")
_conn.execute("DELETE FROM sources WHERE source='JACS' AND patent_id='KB-1'")
_conn.execute("DELETE FROM links WHERE (from_id=? OR to_id=?) AND from_kind='molecule' AND to_kind='molecule'",
              (_eth_id, _eth_id))
_conn.execute("DELETE FROM links WHERE (from_id=? OR to_id=?) AND from_kind='molecule' AND to_kind='molecule'",
              (_bz_id, _bz_id))
_conn.execute('DELETE FROM molecules WHERE id IN (?,?)', (_eth_id, _bz_id))
_conn.commit()
_conn.close()

print('\n' + ('ALL PASSED' if not failures else 'FAILED: ' + ', '.join(failures)))
raise SystemExit(1 if failures else 0)

# -*- coding: utf-8 -*-
"""
图谱数据路由（从 app.py 拆出）

    GET /api/graph
        scope=all            全库（默认）
        scope=molecule       单个分子的子树（molecule_id 必填）
        scope=molecule_full  分子 + 参与反应的一度邻居
        scope=reaction       单个反应子树（reaction_id 必填）
        types=group,property,experiment,tag,relation,reaction,template,source
        节点命名空间：mol:/prop:/exp:/tag:/grp:/rxn:/tpl:/src:
"""
import json
import sqlite3

from flask import g, request

from app import app, ok, rows_to_list
from backend.core.db import get_db, ID_TO_REL_TYPE
from backend.domain.display import display_name

_LINK_LABELS = {
    'has_reactant': '反应物', 'has_product': '生成物', 'has_catalyst': '催化',
    'has_reagent': '试剂', 'has_solvent': '溶剂',
    'uses_template': '使用模板', 'from_source': '来源',
}


def _rxn_label(r):
    return (r['canonical_rxn'] or r['original_rxn'] or 'RXN-%d' % r['id'])[:28]


@app.get('/api/graph')
def api_graph():
    """返回力导向图所需的 nodes / edges。"""
    scope = request.args.get('scope', 'all')
    mid = request.args.get('molecule_id', type=int)
    types = set((request.args.get('types') or 'group,property,experiment,relation').split(','))
    limit = min(400, max(1, int(request.args.get('limit', 120))))

    conn = get_db(g.project_id)
    nodes, edges = [], []
    seen = set()

    def add_node(nid, ntype, label, **kw):
        if nid in seen:
            return
        seen.add(nid)
        item = {'id': nid, 'type': ntype, 'label': label}
        item.update(kw)
        nodes.append(item)

    def add_edge(s, t, label=''):
        edges.append({'source': s, 'target': t, 'label': label})

    if scope in ('molecule', 'molecule_full') and mid:
        mols = rows_to_list(conn.execute('SELECT * FROM molecules WHERE id=?', (mid,)))
    else:
        mols = rows_to_list(conn.execute(
            'SELECT * FROM molecules ORDER BY updated_at DESC LIMIT ?', (limit,)))
    mol_ids = [m['id'] for m in mols]

    for m in mols:
        # label 用 display_name（中文名优先，内部 code 只作兜底）；image 供力导图渲染缩略图
        add_node('mol:%d' % m['id'], 'molecule', display_name(m),
                 code=m['code'], name=m['name'], name_zh=m['name_zh'], name_en=m['name_en'],
                 formula=m['formula'], category=m['category'],
                 image='/api/molecules/%d/depict.svg' % m['id'],
                 prop_count=0, exp_count=0, mol_id=m['id'])

    if mol_ids:
        marks = ','.join('?' * len(mol_ids))

        if 'property' in types:
            props = rows_to_list(conn.execute(
                'SELECT * FROM properties WHERE molecule_id IN (%s)' % marks, mol_ids))
            for p in props:
                m_node = 'mol:%d' % p['molecule_id']
                target = m_node
                if 'group' in types:
                    gid = 'grp:%d:%s' % (p['molecule_id'], p['group_name'])
                    add_node(gid, 'group', p['group_name'])
                    add_edge(m_node, gid, '属性组')
                    target = gid
                pid = 'prop:%d' % p['id']
                add_node(pid, 'property', '%s: %s' % (p['prop_key'], (p['prop_value'] or '')[:28]),
                         key=p['prop_key'], value=p['prop_value'], unit=p['unit'],
                         mol_id=p['molecule_id'])
                add_edge(target, pid, '')

        if 'experiment' in types:
            exps = rows_to_list(conn.execute(
                'SELECT * FROM experiments WHERE molecule_id IN (%s) ORDER BY id' % marks, mol_ids))
            for e in exps:
                add_node('exp:%d' % e['id'], 'experiment', e['title'],
                         code=e['exp_code'], status=e['status'], exp_type=e['exp_type'],
                         mol_id=e['molecule_id'])
                add_edge('mol:%d' % e['molecule_id'], 'exp:%d' % e['id'], '实验记录')

        if 'tag' in types:
            tg = rows_to_list(conn.execute(
                'SELECT mt.molecule_id mid, t.id, t.name FROM molecule_tags mt JOIN tags t ON t.id=mt.tag_id'
                ' WHERE mt.molecule_id IN (%s)' % marks, mol_ids))
            for t in tg:
                tid = 'tag:%d' % t['id']
                add_node(tid, 'tag', '#' + t['name'])
                add_edge('mol:%d' % t['mid'], tid, '标签')

        if 'relation' in types:
            rels = rows_to_list(conn.execute(
                "SELECT * FROM links WHERE from_id IN (%s) AND to_id IN (%s)"
                " AND from_kind='molecule' AND to_kind='molecule'" % (marks, marks),
                mol_ids + mol_ids))
            for r in rels:
                # 边携带 link_id / link_type_id / props；label 仍用中文别名
                try:
                    props = json.loads(r['props_json']) if r['props_json'] else {}
                except Exception:
                    props = {}
                edges.append({
                    'source': 'mol:%d' % r['from_id'], 'target': 'mol:%d' % r['to_id'],
                    'label': ID_TO_REL_TYPE.get(r['link_type_id'], r['link_type_id']),
                    'link_id': r['id'], 'link_type_id': r['link_type_id'], 'props': props,
                })

    counts = {}
    if mol_ids:
        marks = ','.join('?' * len(mol_ids))
        for c in conn.execute(
                'SELECT molecule_id mid, COUNT(*) c FROM properties WHERE molecule_id IN (%s) GROUP BY molecule_id' % marks,
                mol_ids):
            counts.setdefault(c['mid'], {})['prop_count'] = c['c']
        for c in conn.execute(
                'SELECT molecule_id mid, COUNT(*) c FROM experiments WHERE molecule_id IN (%s) GROUP BY molecule_id' % marks,
                mol_ids):
            counts.setdefault(c['mid'], {})['exp_count'] = c['c']
    for n in nodes:
        if n['type'] == 'molecule':
            n.update(counts.get(n['mol_id'], {'prop_count': 0, 'exp_count': 0}))

    # ----------------------------------------------------------
    # 方案 B：反应级节点。types 显式含 reaction/template/source 才出现，
    # 默认 types 不含，旧前端行为不变。
    # ----------------------------------------------------------
    def add_reaction_subgraph(rxn_ids):
        """按反应 id 集合补 reaction/template/source 节点与反应级边。"""
        if not rxn_ids:
            return
        rmarks = ','.join('?' * len(rxn_ids))
        try:
            rlinks = rows_to_list(conn.execute(
                "SELECT * FROM links WHERE from_kind='reaction' AND from_id IN (%s)" % rmarks,
                rxn_ids))
        except sqlite3.OperationalError:
            return  # links 尚无 kind 列（未迁移）
        for l in rlinks:
            src_n = 'rxn:%d' % l['from_id']
            if l['to_kind'] == 'molecule':
                if 'reaction' not in types:
                    continue
                tgt_n = 'mol:%d' % l['to_id']
                if l['to_id'] not in mol_ids:
                    # 对端分子不在当前 scope，补一个简节点
                    m = conn.execute('SELECT id, name, code, category FROM molecules WHERE id=?',
                                     (l['to_id'],)).fetchone()
                    if not m:
                        continue
                    add_node(tgt_n, 'molecule', m['name'], code=m['code'],
                             category=m['category'], prop_count=0, exp_count=0, mol_id=m['id'])
            elif l['to_kind'] == 'template':
                if 'template' not in types:
                    continue
                tgt_n = 'tpl:%d' % l['to_id']
                t = conn.execute('SELECT id, template_hash FROM templates WHERE id=?',
                                 (l['to_id'],)).fetchone()
                if not t:
                    continue
                add_node(tgt_n, 'template', '模板 %s' % (t['template_hash'] or '')[:12],
                         template_id=t['id'])
            elif l['to_kind'] == 'source':
                if 'source' not in types:
                    continue
                tgt_n = 'src:%d' % l['to_id']
                s = conn.execute('SELECT id, source, patent_id, year FROM sources WHERE id=?',
                                 (l['to_id'],)).fetchone()
                if not s:
                    continue
                add_node(tgt_n, 'source', s['source'] or s['patent_id'] or '来源',
                         source_id=s['id'], patent_id=s['patent_id'], year=s['year'])
            else:
                continue
            add_edge(src_n, tgt_n, _LINK_LABELS.get(l['link_type_id'], l['link_type_id']))

    if scope == 'molecule_full' and mid:
        # 分子完整视图：该分子 + 它参与的所有反应及反应的一度邻居
        try:
            rxn_ids = [r['from_id'] for r in conn.execute(
                "SELECT DISTINCT from_id FROM links WHERE to_id=? AND to_kind='molecule'"
                " AND from_kind='reaction'", (mid,))]
        except sqlite3.OperationalError:
            rxn_ids = []
        if rxn_ids:
            rmarks = ','.join('?' * len(rxn_ids))
            for r in conn.execute(
                    'SELECT * FROM reactions WHERE id IN (%s)' % rmarks, rxn_ids):
                add_node('rxn:%d' % r['id'], 'reaction', _rxn_label(r),
                         reaction_id=r['id'], yield_value=r['yield_value'], year=r['year'])
            add_reaction_subgraph(rxn_ids)
    elif scope == 'reaction':
        rid = request.args.get('reaction_id', type=int)
        try:
            r = conn.execute('SELECT * FROM reactions WHERE id=?', (rid,)).fetchone() if rid else None
        except sqlite3.OperationalError:
            r = None  # 库尚未执行方案 B 迁移
        if r:
            add_node('rxn:%d' % r['id'], 'reaction', _rxn_label(r),
                     reaction_id=r['id'], yield_value=r['yield_value'], year=r['year'])
            add_reaction_subgraph([r['id']])
    elif 'reaction' in types or 'template' in types or 'source' in types:
        try:
            rxns = rows_to_list(conn.execute(
                'SELECT * FROM reactions ORDER BY updated_at DESC LIMIT ?', (limit,)))
        except sqlite3.OperationalError:
            rxns = []  # 库尚未执行方案 B 迁移
        if 'reaction' in types:
            for r in rxns:
                add_node('rxn:%d' % r['id'], 'reaction', _rxn_label(r),
                         reaction_id=r['id'], yield_value=r['yield_value'], year=r['year'])
        add_reaction_subgraph([r['id'] for r in rxns])

    conn.close()
    return ok({'nodes': nodes, 'edges': edges, 'scope': scope, 'limit': limit})

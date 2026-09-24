# -*- coding: utf-8 -*-
"""
催化剂专区聚合接口（Task 12）

    GET /api/catalysts?sort=used_count|tof|ton|updated_at&limit=100&filter=all|high-reuse|high-tof
        从 molecules WHERE category='催化剂' 出发，聚合套用次数/关联反应数/主要反应类型
    GET /api/catalysts/<id>/performance
        该催化剂的所有 links + 关联实验的产率
"""

from flask import request, g
import sqlite3

from app import app, ok, fail, rows_to_list
from backend.core.db import get_db
from backend.domain.display import inject_display, inject_display_list

# 快捷过滤阈值
HIGH_REUSE_MIN = 5    # 高套用：套用次数 >= 5
HIGH_TOF_MIN = 100.0  # 高 TOF：TOF >= 100


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


@app.get('/api/catalysts')
def list_catalysts():
    sort = request.args.get('sort', 'used_count')
    limit = min(500, max(1, int(request.args.get('limit', 100))))
    flt = request.args.get('filter', 'all')

    conn = get_db(g.project_id)
    try:
        mols = rows_to_list(conn.execute(
            "SELECT * FROM molecules WHERE category='催化剂' AND status='active'"))
        out = []
        for m in mols:
            # 套用次数 / TOF / TON 从属性表取
            props = {}
            for p in conn.execute(
                    "SELECT prop_key, prop_value FROM properties WHERE molecule_id=?"
                    " AND prop_key IN ('套用次数','TOF','TON')", (m['id'],)):
                props[p['prop_key']] = p['prop_value']
            used_count = _num(props.get('套用次数'))
            tof = _num(props.get('TOF'))
            ton = _num(props.get('TON'))

            # 关联反应数：新旧模型并集
            #   旧模型：links 中本分子作为催化剂端（from_id）的 molecule→molecule 'catalyst' 链接
            #   新模型：reaction→molecule 的 'has_catalyst' 链接（本分子是 to_id 端）
            try:
                old_links = rows_to_list(conn.execute(
                    "SELECT * FROM links WHERE from_id=? AND link_type_id='catalyst'"
                    " AND from_kind='molecule' AND to_kind='molecule'", (m['id'],)))
                new_links = rows_to_list(conn.execute(
                    "SELECT * FROM links WHERE to_id=? AND link_type_id='has_catalyst'"
                    " AND from_kind='reaction' AND to_kind='molecule'", (m['id'],)))
            except sqlite3.OperationalError:
                # links 尚无 kind 列（未迁移）：退回旧查询
                old_links = rows_to_list(conn.execute(
                    "SELECT * FROM links WHERE from_id=? AND link_type_id='catalyst'", (m['id'],)))
                new_links = []
            links = old_links
            # 主要反应类型：旧链接对端分子的标签 + 新链接对应反应的 id 列表
            reaction_types = []
            for l in links:
                for t in conn.execute(
                        'SELECT t.name FROM molecule_tags mt JOIN tags t ON t.id=mt.tag_id'
                        ' WHERE mt.molecule_id=?', (l['to_id'],)):
                    if t['name'] not in reaction_types:
                        reaction_types.append(t['name'])

            item = dict(m)
            inject_display(item)
            item.update({
                'used_count': used_count, 'tof': tof, 'ton': ton,
                'reaction_count': len(old_links) + len(new_links),
                'reaction_types': reaction_types,
            })
            out.append(item)

        # 快捷过滤
        if flt == 'high-reuse':
            out = [c for c in out if (c['used_count'] or 0) >= HIGH_REUSE_MIN]
        elif flt == 'high-tof':
            out = [c for c in out if (c['tof'] or 0) >= HIGH_TOF_MIN]

        # 排序（None 排最后）
        if sort in ('used_count', 'tof', 'ton'):
            out.sort(key=lambda c: (c[sort] is None, -(c[sort] or 0)))
        else:
            out.sort(key=lambda c: c['updated_at'] or '', reverse=True)
        return ok(out[:limit])
    finally:
        conn.close()


@app.get('/api/catalysts/<int:cid>/performance')
def catalyst_performance(cid):
    conn = get_db(g.project_id)
    try:
        mol = conn.execute("SELECT * FROM molecules WHERE id=? AND category='催化剂'", (cid,)).fetchone()
        if not mol:
            return fail('催化剂不存在', 404)
        # 所有 molecule 级 links（不限方向，仅分子-分子，避免反应 id 碰撞）
        try:
            links = rows_to_list(conn.execute(
                'SELECT l.*, mf.name from_name, mt.name to_name FROM links l'
                ' LEFT JOIN molecules mf ON mf.id=l.from_id'
                ' LEFT JOIN molecules mt ON mt.id=l.to_id'
                " WHERE (l.from_id=? OR l.to_id=?)"
                " AND l.from_kind='molecule' AND l.to_kind='molecule'", (cid, cid)))
        except sqlite3.OperationalError:
            links = rows_to_list(conn.execute(
                'SELECT l.*, mf.name from_name, mt.name to_name FROM links l'
                ' LEFT JOIN molecules mf ON mf.id=l.from_id'
                ' LEFT JOIN molecules mt ON mt.id=l.to_id'
                ' WHERE l.from_id=? OR l.to_id=?', (cid, cid)))
        # 关联实验的产率：链接对端分子下的实验
        experiments = []
        for l in links:
            other = l['to_id'] if l['from_id'] == cid else l['from_id']
            for e in conn.execute(
                    'SELECT id, exp_code, title, status, yield_value, molecule_id FROM experiments'
                    ' WHERE molecule_id=? AND yield_value IS NOT NULL ORDER BY id DESC', (other,)):
                experiments.append(dict(e))
        # 方案 B：新模型下该催化剂参与的反应（reaction→molecule has_catalyst 链接）
        reactions = []
        try:
            for l in conn.execute(
                    "SELECT * FROM links WHERE to_id=? AND link_type_id='has_catalyst'"
                    " AND from_kind='reaction' AND to_kind='molecule'", (cid,)):
                r = conn.execute(
                    'SELECT id, original_rxn, canonical_rxn, yield_value, year, reaction_hash'
                    ' FROM reactions WHERE id=?', (l['from_id'],)).fetchone()
                if r:
                    reactions.append(dict(r))
        except sqlite3.OperationalError:
            pass  # 未迁移的项目库无 reactions 表 / kind 列
        return ok({'catalyst': inject_display(dict(mol)), 'links': links, 'experiments': experiments,
                   'reactions': reactions})
    finally:
        conn.close()

# -*- coding: utf-8 -*-
"""
全库搜索路由（从 app.py 拆出）

    GET /api/search?q=...   同时命中分子 / 属性 / 实验记录，各取前 20
"""
from flask import g, request

from app import app, ok, rows_to_list
from backend.core.db import get_db
from backend.domain.display import inject_display_list


@app.get('/api/search')
def api_search():
    q = (request.args.get('q') or '').strip()
    if not q:
        return ok({'molecules': [], 'properties': [], 'experiments': []})
    like = '%%%s%%' % q
    conn = get_db(g.project_id)
    mols = rows_to_list(conn.execute(
        'SELECT id, code, name, name_zh, name_en, aliases, formula FROM molecules'
        ' WHERE name LIKE ? OR name_zh LIKE ? OR name_en LIKE ? OR aliases LIKE ?'
        ' OR code LIKE ? OR formula LIKE ? OR smiles LIKE ? OR cas LIKE ? LIMIT 20',
        (like,) * 8))
    inject_display_list(mols)
    data = {
        'molecules': mols,
        'properties': rows_to_list(conn.execute(
            'SELECT p.id, p.prop_key, p.prop_value, p.molecule_id, m.name mol_name'
            ' FROM properties p JOIN molecules m ON m.id=p.molecule_id'
            ' WHERE p.prop_key LIKE ? OR p.prop_value LIKE ? LIMIT 20', (like, like))),
        'experiments': rows_to_list(conn.execute(
            'SELECT e.id, e.exp_code, e.title, e.molecule_id, m.name mol_name'
            ' FROM experiments e JOIN molecules m ON m.id=e.molecule_id'
            ' WHERE e.title LIKE ? OR e.procedure LIKE ? OR e.result LIKE ? OR e.conclusion LIKE ? LIMIT 20',
            (like,) * 4)),
    }
    conn.close()
    return ok(data)

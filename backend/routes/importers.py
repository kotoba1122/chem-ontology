# -*- coding: utf-8 -*-
"""
多格式分子数据导入（Task 5）：csv / xlsx / sdf / smiles 列表，带字段映射与去重。

    POST /api/import/preview  {format, content(base64或文本), filename?}
        → {columns, sample_rows, suggested_mapping}
    POST /api/import/commit   {format, content, mapping, dedup_key, mode}
        → {created, updated, skipped, errors:[{row, reason}]}

mapping 目标：name|formula|smiles|cas|category|inchi|prop:<key>|tag:<name>|ignore
dedup_key：cas|inchi|canonical_smiles|none
mode：merge（命中去重键则 UPDATE，否则 INSERT）| append（全部新增）

解析器在 backend/import_parsers.py；反应级导入路由在 reaction_import_routes.py。
"""
from flask import request, g

from app import app, ok, fail, now_str, log_activity, next_code
from backend.routes.molecules import _attach_tag
from backend.core.db import get_db
from backend.importers.import_parsers import parse_content, suggest_mapping, find_dup


@app.post('/api/import/preview')
def import_preview():
    body = request.json or {}
    fmt = (body.get('format') or '').strip().lower()
    try:
        columns, rows = parse_content(fmt, body.get('content') or '')
    except RuntimeError as e:  # RDKit 缺失等环境错误
        return fail(str(e), 422)
    except ValueError as e:
        return fail(str(e), 422)
    except Exception as e:
        return fail('解析失败：%s' % e, 422)
    return ok({
        'columns': columns,
        'sample_rows': rows[:10],
        'total_rows': len(rows),
        'suggested_mapping': suggest_mapping(columns),
    })


@app.post('/api/import/commit')
def import_commit():
    body = request.json or {}
    fmt = (body.get('format') or '').strip().lower()
    mapping = body.get('mapping') or {}
    dedup_key = body.get('dedup_key') or 'none'
    mode = body.get('mode') or 'merge'
    try:
        columns, rows = parse_content(fmt, body.get('content') or '')
    except RuntimeError as e:
        return fail(str(e), 422)
    except ValueError as e:
        return fail(str(e), 422)
    except Exception as e:
        return fail('解析失败：%s' % e, 422)

    conn = get_db(g.project_id)
    ts = now_str()
    created = updated = skipped = 0
    errors = []
    try:
        for idx, row in enumerate(rows):
            try:
                # 按 mapping 归集字段 / 属性 / 标签
                fields, props, tags = {}, [], []
                for col, target in mapping.items():
                    if target == 'ignore' or col not in row:
                        continue
                    v = row[col]
                    if target in ('name', 'formula', 'smiles', 'cas', 'category', 'inchi'):
                        fields[target] = v
                    elif target.startswith('prop:'):
                        if v != '':
                            props.append((target[5:], v))
                    elif target.startswith('tag:'):
                        if v and v.lower() not in ('0', 'false', '否'):
                            tags.append(target[4:])
                name = (fields.get('name') or '').strip()
                if not name:
                    skipped += 1
                    errors.append({'row': idx + 2, 'reason': '缺少名称（name 列为空）'})
                    continue

                dup_id = find_dup(conn, dedup_key, fields) if mode == 'merge' else None
                if dup_id:
                    # merge 命中 → UPDATE 基础字段
                    conn.execute(
                        'UPDATE molecules SET name=?, formula=?, smiles=?, inchi=?, cas=?, category=?, updated_at=?'
                        ' WHERE id=?',
                        (name, fields.get('formula') or '', fields.get('smiles') or '',
                         fields.get('inchi') or '', fields.get('cas') or '',
                         fields.get('category') or '未分类', ts, dup_id))
                    mid = dup_id
                    updated += 1
                else:
                    cur = conn.execute(
                        'INSERT INTO molecules(code,name,formula,smiles,inchi,cas,category,status,created_at,updated_at)'
                        ' VALUES(?,?,?,?,?,?,?,?,?,?)',
                        (next_code(conn, 'MOL', 'molecules'), name, fields.get('formula') or '',
                         fields.get('smiles') or '', fields.get('inchi') or '', fields.get('cas') or '',
                         fields.get('category') or '未分类', 'active', ts, ts))
                    mid = cur.lastrowid
                    created += 1
                # 挂属性 / 挂标签
                for k, v in props:
                    conn.execute(
                        'INSERT INTO properties(molecule_id,prop_key,prop_value,group_name,data_type,created_at,updated_at)'
                        ' VALUES(?,?,?,?,?,?,?)', (mid, k, v, '导入属性', 'text', ts, ts))
                for t in tags:
                    _attach_tag(conn, mid, t)
            except Exception as e:
                # 单行失败不影响其他行
                skipped += 1
                errors.append({'row': idx + 2, 'reason': str(e)})
        conn.commit()
        log_activity(conn, 'import', 'dataset', 0,
                     '导入(%s)：新增 %d，更新 %d，跳过 %d' % (fmt, created, updated, skipped))
        conn.commit()
    finally:
        conn.close()
    return ok({'created': created, 'updated': updated, 'skipped': skipped, 'errors': errors})

"""Lossless versioned SQL-row snapshots; restore only to empty business projects."""
import json

TABLES=['object_type_defs','link_type_defs','action_type_defs','function_defs','property_defs',
        'molecules','tags','molecule_tags','properties','property_history','experiments',
        'relations','reactions','templates','sources','links','ontology_releases',
        'semantic_objects','semantic_history','source_datasets','reaction_cases','action_runs','semantic_events','document_chunks']

def export_snapshot(conn):
    return {table:[dict(r) for r in conn.execute(f'SELECT * FROM {table}')] for table in TABLES}

def restore_snapshot(conn,tables):
    if set(tables)!=set(TABLES): raise ValueError('快照表集合不完整或包含未知表')
    if any(conn.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in ['molecules','semantic_objects','reactions']):
        raise ValueError('完整快照只允许恢复到空业务项目；请先创建新项目')
    conn.execute('PRAGMA defer_foreign_keys=ON')
    try:
        for table in reversed(TABLES): conn.execute(f'DELETE FROM {table}')
        for table in TABLES:
            allowed={r['name'] for r in conn.execute(f'PRAGMA table_info({table})')}
            for row in tables[table]:
                if not isinstance(row,dict) or not row or not set(row)<=allowed: raise ValueError('快照字段不合法：'+table)
                cols=list(row)
                conn.execute(f'INSERT INTO {table}({",".join(cols)}) VALUES({",".join("?" for _ in cols)})',list(row.values()))
        if conn.execute('PRAGMA foreign_key_check').fetchone(): raise ValueError('快照含无效外键')
        conn.commit()
    except Exception:
        conn.rollback(); raise
    return {'restored':True,'tables':{k:len(v) for k,v in tables.items()},
            'limitations':['文献原始文件需随项目 documents 目录另行备份；摘录和证据索引包含在快照中。']}

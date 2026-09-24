# -*- coding: utf-8 -*-
"""把 molecules.name 从截断 SMILES 改成 code。
只处理 length(name) > 40 的行，避免覆盖已有的短名称。
用法：python scripts/fix_names.py lab-b
"""
import sys
import sqlite3

project = sys.argv[1] if len(sys.argv) > 1 else 'lab-b'
db_path = f'data/proj_{project}.db'

conn = sqlite3.connect(db_path)
cur = conn.execute("UPDATE molecules SET name = code WHERE length(name) > 40")
print(f'project={project} 更新 {cur.rowcount} 条')
conn.commit()
conn.close()

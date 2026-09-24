# -*- coding: utf-8 -*-
"""一次性回填 molecules.formula 和 mol_weight。
幂等：只处理 formula 为空的行。跑完后可重复执行，第二次不会有任何更新。
用法：python scripts/backfill_formula.py lab-b
"""
import sys
import sqlite3
from rdkit import Chem
from rdkit.Chem import rdMolDescriptors, Descriptors

project = sys.argv[1] if len(sys.argv) > 1 else 'lab-b'
db_path = f'data/proj_{project}.db'

conn = sqlite3.connect(db_path)
conn.row_factory = sqlite3.Row

rows = conn.execute(
    "SELECT id, smiles FROM molecules "
    "WHERE (formula='' OR formula IS NULL) AND smiles != ''"
).fetchall()
print(f'project={project} 待处理 {len(rows)} 条')

n = 0
fail = 0
for r in rows:
    m = Chem.MolFromSmiles(r['smiles'])
    if m is None:
        fail += 1
        continue
    try:
        formula = rdMolDescriptors.CalcMolFormula(m)
        weight = round(Descriptors.MolWt(m), 4)
    except Exception:
        fail += 1
        continue
    conn.execute(
        "UPDATE molecules SET formula=?, mol_weight=? WHERE id=?",
        (formula, weight, r['id'])
    )
    n += 1
    if n % 1000 == 0:
        conn.commit()
        print(f'  已更新 {n}...')

conn.commit()
conn.close()
print(f'完成：更新 {n} 条，RDKit 解析失败 {fail} 条')

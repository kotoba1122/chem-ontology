# -*- coding: utf-8 -*-
"""
反应导入解析层（从 reaction_import.py 拆出，不依赖 Flask）

    parse_reaction_csv(text, limit)   解析 val.csv → (columns, rows, errors)
    split_smiles_field(text)          reactants/products/reagents 按 '.' 拆分
    classify_reagent(smiles, canon)   试剂分类：catalyst | solvent | reagent
    canonical_smiles(smiles, mode)    RDKit 规范化（auto|on|off）
"""
import csv
import hashlib
import io
import re

import ontology as ONT

# 催化剂判定：常见过渡金属元素（出现在 SMILES 中即视为催化剂候选）
_METAL_RE = re.compile(
    r'\[(?:Pd|Pt|Ni|Cu|Ru|Rh|Ir|Fe|Co|Au|Ag|Pd\+|Zn|Mn|Cr|Mo|W|Ti|Zr|Hf|V|Nb|Ta|Re|Os|Cd|Hg|Sn|La|Ce|Sc|Y)[^\]]*\]'
    r'|(?<![a-zA-Z])(?:Pd|Pt|Ni|Cu|Ru|Rh|Ir|Fe|Co|Au|Ag)(?![a-z])')

# 常见溶剂：名称/缩写 → 用于 reagents 分类（按 SMILES 精确匹配或名称匹配）
_SOLVENT_SMILES = {
    'O': 'water',
    'CN(C)C=O': 'DMF',
    'CN1CCOCC1=O': None,  # 占位防误配，NMP 规范式见下
    'CN1CCCC1=O': 'NMP',
    'CS(C)=O': 'DMSO',
    'ClCCl': 'DCM',
    'ClC(Cl)Cl': 'chloroform',
    'CCO': 'EtOH',
    'CO': 'MeOH',
    'CC(C)O': 'iPrOH',
    'CCOC(C)=O': 'EtOAc',
    'Cc1ccccc1': 'toluene',
    'c1ccccc1': 'benzene',
    'C1CCOC1': 'THF',
    'COCCOC': 'DME',
    'CC#N': 'MeCN',
    'CCOCC': 'Et2O',
    'CC(C)CO': None,
    'CCCCCC': 'hexane',
    'CC1CCCCC1': None,
    'O=C(O)C(F)(F)F': 'TFA',
}
_SOLVENT_NAMES = {
    'water', 'dmf', 'nmp', 'dmso', 'dcm', 'chloroform', 'etoh', 'meoh', 'iproh',
    'etoac', 'toluene', 'benzene', 'thf', 'dme', 'mecn', 'acetonitrile', 'et2o',
    'hexane', 'tfa', 'acetone', 'dioxane', 'methanol', 'ethanol',
}

# reagents 中 name 级别无法获得（val.csv 只有 SMILES），故溶剂判定按 canonical SMILES 查表


def canonical_smiles(smiles, rdkit_mode='auto'):
    """RDKit 规范化 SMILES；不可用或失败返回 None。
    rdkit_mode: auto（装了就用）| on（强制，失败返回 None）| off（禁用）。"""
    if rdkit_mode == 'off' or not smiles:
        return None
    if not ONT.HAVE_RDKIT:
        if rdkit_mode == 'on':
            raise RuntimeError('--rdkit on 但 RDKit 未安装')
        return None
    m = ONT.Chem.MolFromSmiles(smiles)
    return ONT.Chem.MolToSmiles(m) if m else None


def split_smiles_field(text):
    """reactants/products/reagents 字段按 '.' 拆成 SMILES 列表，去空去重保序。"""
    out, seen = [], set()
    for part in (text or '').split('.'):
        s = part.strip()
        if s and s not in seen:
            seen.add(s)
            out.append(s)
    return out


def classify_reagent(smiles, canonical=None):
    """试剂分类：返回 'catalyst' | 'solvent' | 'reagent'。"""
    probe = canonical or smiles
    if probe in _SOLVENT_SMILES and _SOLVENT_SMILES[probe]:
        return 'solvent'
    if _METAL_RE.search(smiles or ''):
        return 'catalyst'
    return 'reagent'


def parse_reaction_csv(text, limit=None):
    """解析 val.csv 文本。返回 (columns, rows, errors)。列名做 strip；大小写敏感保留原列名。"""
    sample = (text or '')[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=',\t;')
        delim = dialect.delimiter
    except Exception:
        delim = ','
    reader = csv.reader(io.StringIO(text), delimiter=delim)
    raw = [r for r in reader if any((c or '').strip() for c in r)]
    if not raw:
        return [], [], [{'row': 0, 'reason': 'CSV 为空'}]
    columns = [c.strip() for c in raw[0]]
    rows, errors = [], []
    for i, r in enumerate(raw[1:]):
        if limit and len(rows) >= limit:
            break
        row = {columns[j]: (r[j].strip() if j < len(r) else '') for j in range(len(columns))}
        row['_row_no'] = i + 2  # 含表头的行号，供 errors 定位
        rows.append(row)
    if 'reaction_hash' not in columns and 'canonical_rxn' not in columns:
        errors.append({'row': 1, 'reason': '缺少 reaction_hash / canonical_rxn 列，疑似非 val.csv 格式'})
    return columns, rows, errors


def md5_text(text):
    return hashlib.md5((text or '').encode('utf-8')).hexdigest()


def to_float(v):
    try:
        return float(str(v).strip().rstrip('%'))
    except (TypeError, ValueError):
        return None


def to_int(v):
    try:
        return int(float(str(v).strip()))
    except (TypeError, ValueError):
        return None

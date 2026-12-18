# -*- coding: utf-8 -*-
"""
SMILES → 分子式/分子量计算，及 SMILES 串识别。

显示层铁律：SMILES 原串（CC(=O)NCCC…）永远不作为面向用户的"化学式"展示；
formula 缺失时用 RDKit 从 SMILES 现算（如 C13H19N3），算不出才回落名称/编号。
"""
import re

import ontology as ONT

if ONT.HAVE_RDKIT:
    from rdkit import RDLogger
    RDLogger.DisableLog('rdApp.*')  # 判别/回填时的 parse error 日志不刷屏

_SMILES_CHARSET = re.compile(r'^[A-Za-z0-9@+\-\[\]()=#$/\\.%:*]+$')
_PURE_FORMULA = re.compile(r'^([A-Z][a-z]?\d*)+(\(([A-Za-z0-9]+)\)\d*)*$')
_CJK = re.compile(r'[一-鿿]')


def calc_formula(smiles):
    """RDKit 计算分子式；不可用或解析失败返回 ''。"""
    if not ONT.HAVE_RDKIT or not smiles:
        return ''
    m = ONT.Chem.MolFromSmiles(str(smiles).strip())
    return ONT.rdMolFormula(m) if m else ''


def calc_mol_weight(smiles):
    """RDKit 计算分子量（保留 2 位）；失败返回 None。"""
    if not ONT.HAVE_RDKIT or not smiles:
        return None
    m = ONT.Chem.MolFromSmiles(str(smiles).strip())
    if not m:
        return None
    from rdkit.Chem import Descriptors
    return round(Descriptors.MolWt(m), 2)


def looks_like_smiles(s):
    """判断字符串是否实为 SMILES（不应直接作为名称/化学式显示）。
    有 RDKit 时以真实解析为准（'C1CCOC1' 这类环编号 SMILES 能识别，
    'C2H5OH'/'Na+' 这类分子式/离子式解析失败 → 不误判）。"""
    s = (s or '').strip()
    if not s or ' ' in s or _CJK.search(s):
        return False
    if re.match(r'^[A-Z]{2,6}-\d+$', s):
        return False  # 内部编号（MOL-0011 等），不是 SMILES
    if not _SMILES_CHARSET.match(s):
        return False
    if ONT.HAVE_RDKIT:
        return ONT.Chem.MolFromSmiles(s) is not None
    # 无 RDKit 时的保守启发：纯分子式放行，其余看特征字符
    if _PURE_FORMULA.match(s):
        return False
    return bool(re.search(r'[()\[\]=#@\\/]', s))

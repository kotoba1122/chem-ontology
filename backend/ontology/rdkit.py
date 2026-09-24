# -*- coding: utf-8 -*-
"""
RDKit 函数实现（从 ontology.py 拆出；无 RDKit 时优雅降级）

    validate_smiles(smiles)      校验 + 规范化
    compute_descriptors(smiles)  分子式/分子量/LogP/TPSA 等
    depict_svg(smiles, w, h)     二维结构 SVG
    function_catalog()           函数目录（带 available 标记）
"""

try:
    from rdkit import Chem
    from rdkit.Chem import Descriptors, Draw, rdDepictor
    HAVE_RDKIT = True
except Exception:
    Chem = None
    HAVE_RDKIT = False

from backend.ontology.defaults import DEFAULT_FUNCTIONS


def _mol_from_smiles(smiles):
    if not HAVE_RDKIT:
        return None, 'RDKit 未安装（pip install rdkit 后可用）'
    m = Chem.MolFromSmiles((smiles or '').strip())
    if m is None:
        return None, 'SMILES 无法解析：%s' % smiles
    return m, None


def validate_smiles(smiles):
    m, err = _mol_from_smiles(smiles)
    if err:
        return {'available': HAVE_RDKIT, 'valid': False, 'error': err}
    return {'available': True, 'valid': True, 'canonical': Chem.MolToSmiles(m)}


def compute_descriptors(smiles):
    m, err = _mol_from_smiles(smiles)
    if err:
        return {'available': HAVE_RDKIT, 'ok': False, 'error': err}
    return {
        'available': True, 'ok': True,
        'descriptors': {
            '分子式': rdMolFormula(m),
            '精确分子量': round(Descriptors.ExactMolWt(m), 4),
            'LogP': round(Descriptors.MolLogP(m), 3),
            'TPSA': round(Descriptors.TPSA(m), 2),
            '氢键给体数': Descriptors.NumHDonors(m),
            '氢键受体数': Descriptors.NumHAcceptors(m),
            '可旋转键数': Descriptors.NumRotatableBonds(m),
        },
    }


def rdMolFormula(m):
    from rdkit.Chem import rdMolDescriptors
    return rdMolDescriptors.CalcMolFormula(m)


def depict_svg(smiles, width=360, height=260):
    if not HAVE_RDKIT:
        return None
    m, err = _mol_from_smiles(smiles)
    if err:
        return None
    rdDepictor.Compute2DCoords(m)
    drawer = Draw.MolDraw2DSVG(width, height)
    drawer.drawOptions().addStereoAnnotation = True
    drawer.DrawMolecule(m)
    drawer.FinishDrawing()
    return drawer.GetDrawingText()


def function_catalog():
    return [dict(f, available=(not f['needs_rdkit'] or HAVE_RDKIT)) for f in DEFAULT_FUNCTIONS]

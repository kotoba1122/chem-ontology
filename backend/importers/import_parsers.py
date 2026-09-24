# -*- coding: utf-8 -*-
"""
导入解析器（从 routes/importers.py 拆出）：csv / xlsx / sdf / smiles → (columns, rows[dict])

    parse_content(fmt, content)  统一入口（content 可为 base64 或纯文本）
    suggest_mapping(columns)     列名 → 目标字段联想映射
    find_dup(conn, key, fields)  按去重键查已有分子 id
"""
import base64
import csv
import io

import ontology as ONT

# 列名 → 目标字段的联想映射（小写匹配）
_SUGGEST = {
    'name': 'name', '名称': 'name', '分子名称': 'name', 'mol_name': 'name',
    'formula': 'formula', '分子式': 'formula',
    'smiles': 'smiles', 'smile': 'smiles',
    'inchi': 'inchi',
    'cas': 'cas', 'cas号': 'cas', 'cas no': 'cas',
    'category': 'category', '分类': 'category', '类别': 'category',
}


# ============================================================
# 内容解码
# ============================================================
def _decode_content(content, fmt):
    """content 可能是 base64 或纯文本；xlsx 必须 base64。返回 (bytes|None, text|None)。"""
    if fmt == 'xlsx':
        try:
            raw = base64.b64decode(content or '', validate=True)
        except Exception:
            raise ValueError('xlsx 内容必须是 base64 编码')
        if not raw.startswith(b'PK'):
            raise ValueError('xlsx 内容不是合法的 xlsx 文件（缺 PK 头）')
        return raw, None
    if fmt == 'sdf':
        # SDF 可能是 base64（文件上传）或纯文本（粘贴）
        try:
            raw = base64.b64decode(content or '', validate=True)
            if b'MolFile' in raw or b'$$$$' in raw or b'>  <' in raw:
                return None, raw.decode('utf-8', errors='replace')
        except Exception:
            pass
        return None, content or ''
    return None, content or ''


# ============================================================
# 解析器：统一产出 (columns, rows[dict])
# ============================================================
def _parse_csv(text):
    # 分隔符自动探测（, \t ;）
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=',\t;')
        delim = dialect.delimiter
    except Exception:
        delim = '\t' if '\t' in sample else ','
    reader = csv.reader(io.StringIO(text), delimiter=delim)
    rows = [r for r in reader if any((c or '').strip() for c in r)]
    if not rows:
        return [], []
    columns = [c.strip() or 'col_%d' % i for i, c in enumerate(rows[0])]
    out = []
    for r in rows[1:]:
        out.append({columns[i]: (r[i].strip() if i < len(r) else '') for i in range(len(columns))})
    return columns, out


def _parse_xlsx(raw):
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    ws = wb.active
    data = [list(row) for row in ws.iter_rows(values_only=True)]
    wb.close()
    data = [r for r in data if any(v is not None and str(v).strip() for v in r)]
    if not data:
        return [], []
    columns = [str(c).strip() if c is not None else 'col_%d' % i for i, c in enumerate(data[0])]
    out = []
    for r in data[1:]:
        out.append({columns[i]: ('' if i >= len(r) or r[i] is None else str(r[i]).strip())
                    for i in range(len(columns))})
    return columns, out


def _parse_sdf(text):
    if not ONT.HAVE_RDKIT:
        raise RuntimeError('RDKit 未安装，无法解析 SDF（pip install rdkit）')
    sup = ONT.Chem.SDMolSupplier()
    sup.SetData(text, sanitize=True, removeHs=False)
    columns = ['smiles', 'name']
    out = []
    for m in sup:
        if m is None:
            continue
        row = {'smiles': ONT.Chem.MolToSmiles(m)}
        if m.HasProp('_Name'):
            row['name'] = m.GetProp('_Name')
        # 所有 SD tag 作为候选属性列
        for prop in m.GetPropNames():
            if prop.startswith('_'):
                continue
            v = m.GetProp(prop)
            row[prop] = v
            if prop not in columns:
                columns.append(prop)
        out.append(row)
    return columns, out


def _parse_smiles(text):
    """每行 "SMILES[ ,\t]name[ ,\t]..."，无表头。"""
    columns = ['smiles', 'name']
    out = []
    for line in (text or '').splitlines():
        line = line.strip()
        if not line:
            continue
        parts = None
        for sep in ('\t', ',', ' '):
            if sep in line:
                parts = [p.strip() for p in line.split(sep) if p.strip()]
                break
        if not parts:
            parts = [line]
        out.append({'smiles': parts[0], 'name': parts[1] if len(parts) > 1 else ''})
    return columns, out


def parse_content(fmt, content):
    raw, text = _decode_content(content, fmt)
    if fmt == 'csv':
        return _parse_csv(text)
    if fmt == 'xlsx':
        return _parse_xlsx(raw)
    if fmt == 'sdf':
        return _parse_sdf(text)
    if fmt == 'smiles':
        return _parse_smiles(text)
    raise ValueError('不支持的格式：%s（支持 csv/xlsx/sdf/smiles）' % fmt)


def suggest_mapping(columns):
    """列名联想映射：命中已知列名映射到字段，否则建议挂属性 prop:<列名>。"""
    mapping = {}
    used = set()
    for c in columns:
        key = c.strip().lower()
        target = _SUGGEST.get(key)
        if target and target not in used:
            mapping[c] = target
            used.add(target)
        else:
            mapping[c] = 'prop:%s' % c
    return mapping


# ============================================================
# 去重
# ============================================================
def _canonical(smiles):
    """RDKit 规范化 SMILES；无 RDKit 或解析失败返回 None。"""
    if not ONT.HAVE_RDKIT or not smiles:
        return None
    m = ONT.Chem.MolFromSmiles(smiles)
    return ONT.Chem.MolToSmiles(m) if m else None


def find_dup(conn, dedup_key, fields):
    """按去重键查已有分子 id，未命中返回 None。"""
    if dedup_key == 'cas' and fields.get('cas'):
        r = conn.execute('SELECT id FROM molecules WHERE cas=?', (fields['cas'],)).fetchone()
        return r['id'] if r else None
    if dedup_key == 'inchi' and fields.get('inchi'):
        r = conn.execute('SELECT id FROM molecules WHERE inchi=?', (fields['inchi'],)).fetchone()
        return r['id'] if r else None
    if dedup_key == 'canonical_smiles':
        can = _canonical(fields.get('smiles') or '')
        if can is None:
            return None  # 无 RDKit 时跳过规范化去重
        for r in conn.execute("SELECT id, smiles FROM molecules WHERE smiles != ''"):
            if _canonical(r['smiles']) == can:
                return r['id']
    return None

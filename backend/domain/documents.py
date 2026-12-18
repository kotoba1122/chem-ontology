"""Local source documents + page evidence + FTS retrieval; no invented citations."""
import base64
import hashlib
import io
from pathlib import Path

from backend.core.config import DATA_DIR
from backend.domain.semantic import create_object,create_link,check,dumps

def ingest_document(conn,args,project_id):
    name=args.get('name','文献')
    source=args.get('source_ref') or name
    fmt=args.get('format','text')
    if fmt=='pdf':
        raw=base64.b64decode(args.get('content',''),validate=True)
        if len(raw)>10*1024*1024: raise ValueError('PDF 上限为 10 MB')
        import pdfplumber
        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            if len(pdf.pages)>200: raise ValueError('单文件最多 200 页')
            pages=[p.extract_text() or '' for p in pdf.pages]
    elif fmt=='text':
        raw=args.get('content','').encode('utf-8')
        if len(raw)>2*1024*1024: raise ValueError('文本上限为 2 MB')
        pages=raw.decode().split('\f')
    else: raise ValueError('仅支持 PDF 或 text；扫描件需先 OCR')
    if not any(p.strip() for p in pages): raise ValueError('没有可提取正文；扫描件请先 OCR')
    digest=hashlib.sha256(raw).hexdigest()
    old=conn.execute("SELECT id FROM semantic_objects WHERE type_id='document' AND json_extract(payload_json,'$.sha256')=?",(digest,)).fetchone()
    if old: return {'document_id':old['id'],'duplicated':True}
    folder=Path(DATA_DIR)/'documents'/project_id
    folder.mkdir(parents=True,exist_ok=True)
    dest=folder/(digest+('.pdf' if fmt=='pdf' else '.txt'))
    dest.write_bytes(raw)
    did=create_object(conn,'document',name,{'sha256':digest,'source_ref':source,'pages':len(pages),
                     'format':fmt,'file_name':dest.name,'license':args.get('license','user_provided'),
                     'review_status':'unreviewed'})
    chunks=0
    for number,text in enumerate(pages,1):
        # Keep page location and paragraph context; bounded chunks, with overlap.
        for offset in range(0,len(text),1600):
            excerpt=text[offset:offset+2000]
            if not excerpt.strip(): continue
            evidence=create_object(conn,'evidence',f'{name} · 第 {number} 页',
                                   {'level':'document_excerpt','source_ref':source,'document_id':did,
                                    'page':number,'offset':offset,'excerpt':excerpt,'sha256':digest,
                                    'review_status':'unreviewed'})
            create_link(conn,'evidence',evidence,'document',did,'excerpt_of')
            conn.execute('INSERT INTO document_chunks(document_id,page,text,evidence_id) VALUES(?,?,?,?)',(did,number,excerpt,evidence))
            chunks+=1
    return {'document_id':did,'pages':len(pages),'chunks':chunks,'sha256':digest,
            'limitations':['文本提取不包含化学结构图片识别；扫描 PDF 需 OCR。']}

def search_evidence(conn,args):
    check({'type':'object','required':['q'],'properties':{'q':{'type':'string','minLength':1},'document_id':{'type':'integer'}}},args)
    q=args['q'].strip()
    if not q: raise ValueError('检索词不能为空')
    values=[]
    doc=''
    if args.get('document_id'):
        doc=' AND c.document_id=?'; values.append(args['document_id'])
    if len(q)>=3:
        sql='SELECT c.*,o.label FROM document_search f JOIN document_chunks c ON c.id=f.rowid JOIN semantic_objects o ON o.id=c.document_id WHERE document_search MATCH ?'+doc+' ORDER BY rank LIMIT 20'
        rows=conn.execute(sql,['"'+q.replace('"','""')+'"']+values).fetchall()
    else:
        rows=[]
    if not rows:
        rows=conn.execute('SELECT c.*,o.label FROM document_chunks c JOIN semantic_objects o ON o.id=c.document_id WHERE c.text LIKE ?'+doc+' LIMIT 20',['%'+q+'%']+values).fetchall()
    return {'items':[dict(r) for r in rows],'limitations':['检索到原文片段不代表所有提取字段已由专家确认。']}

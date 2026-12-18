"""ORD adapter, deterministic chemistry retrieval and evidence-backed comparisons."""
import hashlib
import json
import math
from pathlib import Path
from functools import lru_cache

from backend.domain.semantic import (check, create_object, create_link, get_object,
                                     dumps, now, record_run)

# 主要操作新语义表
@lru_cache(maxsize=4096)
def formula(smiles):
    from backend.domain.chemcalc import calc_formula
    return calc_formula(smiles) if smiles else ''

def present_inputs(inputs):
    return [{**x,'display_name':x.get('name') or formula(x.get('smiles')) or '未命名组分'} for x in inputs]

def family_alias(value):
    key=value.strip().lower().replace('–','-').replace('—','-')
    return {'c-n coupling':'C–N coupling','c-n':'C–N coupling','c-n 偶联':'C–N coupling',
            'c-n偶联':'C–N coupling','buchwald-hartwig':'C–N coupling','suzuki':'Suzuki',
            'suzuki 偶联':'Suzuki','suzuki偶联':'Suzuki','minisci':'Minisci'}.get(key)

def quantity(value,kind):
    if not isinstance(value,dict) or type(value.get('value')) not in (int,float): return None
    number=value['value']
    if not math.isfinite(number): raise ValueError('测量值必须为有限数')
    unit=value.get('units')
    factors={'time':{'HOUR':1,'MINUTE':1/60,'SECOND':1/3600,'DAY':24}}
    if kind=='temperature':
        return number if unit=='CELSIUS' else number-273.15 if unit=='KELVIN' else (number-32)*5/9 if unit=='FAHRENHEIT' else None
    return number*factors[kind][unit] if unit in factors[kind] else None

def import_pilot(conn,root=None,dataset_ids=None):
    root=Path(root or Path(__file__).resolve().parents[2]/'research'/'ord_pilot')
    manifest=json.loads((root/'manifest.json').read_text())
    for f in manifest['files']:
        if hashlib.sha256((root/Path(f['path']).name).read_bytes()).hexdigest()!=f['sha256']:
            raise ValueError('源文件校验失败：'+f['path'])
    imported=skipped=0
    conn.execute('SAVEPOINT ord_import')
    try:
        for line in (root/'staging_cases.jsonl').read_text().splitlines():
            case=json.loads(line)
            if dataset_ids and case['dataset_id'] not in dataset_ids: continue
            dataset=case['dataset_id']+'@'+manifest['revision']
            source_url='https://huggingface.co/datasets/open-reaction-database/ord-data'
            conn.execute('INSERT OR IGNORE INTO source_datasets VALUES(?,?,?,?,?,?,?)',
                         (dataset,case['dataset_name'],manifest['revision'],manifest['license'],source_url,dumps(manifest),now()))
            if conn.execute('SELECT 1 FROM reaction_cases WHERE dataset_id=? AND external_id=?',(dataset,case['case_id'])).fetchone():
                skipped+=1
                continue
            evidence=create_object(conn,'evidence',case['dataset_name']+' · 源记录',
                        {'level':'structured_source_record','source_ref':case['case_id'],
                         'dataset_id':dataset,'sha256':case['source_sha256'],
                         'source_url':source_url+'/blob/'+manifest['revision']+'/data/'+case['source_file'].split('-')[1][:2]+'/'+case['source_file'],
                         'publication':case.get('publication',{}),'limitations':['尚未完成原文页码及字段核验']})
            payload=dict(case)
            payload['evidence_id']=evidence
            payload['source_record_id']=case['case_id']
            payload['source_dataset_ref']=dataset
            name=case['dataset_name']+' · '+case['case_id'][-8:]
            oid=create_object(conn,'reaction_case',name,payload)
            create_link(conn,'reaction_case',oid,'evidence',evidence,'supported_by')
            family=('Suzuki' if 'Suzuki' in case['dataset_name'] else 'Minisci' if 'Minisci' in case['dataset_name'] else 'C–N coupling')
            temp=quantity(case['conditions'].get('temperature',{}).get('setpoint'),'temperature')
            times={quantity(o.get('reaction_time'),'time') for o in case['outcomes']}
            time=next(iter(times)) if len(times)==1 else None
            candidates=[o for o in case['outcomes'] if o.get('is_desired_product') is True]
            if not candidates:
                candidates=[o for o in case['outcomes'] if o.get('reported_role')!='REACTANT' and o.get('is_desired_product') is not False]
            target=candidates[0] if len(candidates)==1 else None
            values=[]
            for output in case['outcomes']:
                for m in output['measurements']:
                    raw=m['raw']
                    kind=raw.get('type','other')
                    value=raw.get('percentage',{}).get('value')
                    if value is not None and (not math.isfinite(value) or not 0<=value<=100): raise ValueError('百分比超出 0–100')
                    measurement=create_object(conn,'measurement',kind+' · '+str(value),
                                {'kind':kind if kind in ['YIELD','AREA','IDENTITY'] else 'other',
                                 'value':value,'unit':'%' if value is not None else '',
                                 'evidence_id':evidence,'source_pointer':m.get('source_pointer'),
                                 'raw':raw,'analysis':m.get('analysis',{}),'subject_smiles':output.get('smiles'),
                                 'reported_role':output.get('reported_role'),
                                 'is_desired_product':output.get('is_desired_product')})
                    create_link(conn,'reaction_case',oid,'measurement',measurement,'has_measurement')
                    if output is target and kind in ['YIELD','AREA'] and value is not None:
                        analysis=m.get('analysis',{})
                        values.append((value,kind+':'+analysis.get('type','UNSPECIFIED')))
            primary=values[0] if len(values)==1 else (None,'unknown')
            conn.execute('INSERT INTO reaction_cases VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                          (oid,dataset,case['case_id'],family,temp,time,primary[0],primary[1],
                           target.get('smiles') if target else None,'unreviewed',evidence))
            imported+=1
        conn.execute('RELEASE ord_import')
    except Exception:
        conn.execute('ROLLBACK TO ord_import'); conn.execute('RELEASE ord_import')
        raise
    return {'imported':imported,'skipped':skipped,'revision':manifest['revision'],'review_status':'unreviewed'}

def search_cases(conn,params):
    check({'type':'object','properties':{
        'q':{'type':'string'},'family':{'type':'string'},'smiles':{'type':'string'},
        'temperature_max':{'type':'number'},'time_max':{'type':'number'},
        'yield_min':{'type':'number','minimum':0,'maximum':100},'page':{'type':'integer','minimum':1},
        'page_size':{'type':'integer','minimum':1,'maximum':100},'review_status':{'enum':['unreviewed','approved','rejected']}}},params)
    params=dict(params)
    if params.get('family'): params['family']=family_alias(params['family']) or params['family']
    if params.get('q') and family_alias(params['q']) and not params.get('family'):
        params['family']=family_alias(params.pop('q'))
    where,args=[],[]
    for key,col,op in [('family','c.family','='),('temperature_max','c.temperature_c','<='),
                       ('time_max','c.time_hours','<='),('review_status','c.review_status','=')]:
        if params.get(key) is not None and params[key]!='': where.append(col+op+'?'); args.append(params[key])
    if params.get('yield_min') is not None:
        # AREA never satisfies a yield filter.
        where+=['c.yield_value>=?',"c.yield_kind LIKE 'YIELD:%'"]; args.append(params['yield_min'])
    if params.get('q'):
        where.append('(o.label LIKE ? OR c.external_id LIKE ? OR o.payload_json LIKE ?)')
        args += ['%'+params['q']+'%']*3
    sql='SELECT c.*,o.label,o.revision,o.payload_json FROM reaction_cases c JOIN semantic_objects o ON o.id=c.id'
    if where: sql+=' WHERE '+' AND '.join(where)
    rows=conn.execute(sql+' ORDER BY c.id',args).fetchall()
    query_mol=None
    if params.get('smiles'):
        from rdkit import Chem
        from rdkit.Chem import rdFingerprintGenerator
        query_mol=Chem.MolFromSmiles(params['smiles'])
        if not query_mol: raise ValueError('SMILES 无法解析，请先确认结构')
        generator=rdFingerprintGenerator.GetMorganGenerator(radius=2,fpSize=2048)
        query_fp=generator.GetFingerprint(query_mol)
    items=[]
    for row in rows:
        item=dict(row); payload=json.loads(item.pop('payload_json'))
        item['publication']=payload.get('publication',{})
        item['conditions']=payload['conditions']
        item['inputs']=present_inputs(payload['inputs'])
        item['limitations']=payload.get('limitations',[])
        item['display_name']=item['label']
        if query_mol is not None:
            from rdkit import Chem,DataStructs
            # Explicitly molecular similarity, not a reaction-center similarity score.
            smiles=[x.get('smiles') for x in payload['inputs'] if x.get('role')=='REACTANT']
            scores=[]
            for s in smiles:
                mol=Chem.MolFromSmiles(s or '')
                if mol: scores.append(DataStructs.TanimotoSimilarity(query_fp,generator.GetFingerprint(mol)))
            item['similarity']=max(scores,default=0)
            item['match_basis']='reactant_morgan_tanimoto_radius2_2048'
        items.append(item)
    if query_mol is not None: items.sort(key=lambda x:(-x['similarity'],x['id']))
    page,size=params.get('page',1),params.get('page_size',20)
    return {'items':items[(page-1)*size:page*size],'total':len(items),'page':page,'page_size':size,
            'limitations':['结构分数是底物相似度，不是反应变换相似度或成功概率。','未知条件不满足数值筛选。']}

# 把之前的声明实现了
def compare_cases(conn,case_ids,query=None):
    check({'type':'array','minItems':2,'maxItems':20,'uniqueItems':True,'items':{'type':'integer','minimum':1}},case_ids)
    cases=[]
    for oid in case_ids:
        row=conn.execute('SELECT * FROM reaction_cases WHERE id=?',(oid,)).fetchone()
        if not row: raise ValueError('反应案例不存在：'+str(oid))
        obj=get_object(conn,oid)
        extra=[get_object(conn,mid) for mid in obj['payload'].get('additional_measurement_ids',[])]
        cases.append({**dict(row),'label':obj['label'],'revision':obj['revision'],
                      'inputs':present_inputs(obj['payload']['inputs']),'conditions':obj['payload']['conditions'],
                      'additional_measurements':extra,
                      'publication':obj['payload'].get('publication',{})})
    reasons=[]
    if any(x['additional_measurements'] for x in cases): reasons.append('存在追加测量，需重新核对原始与回传结果；表格保留源记录测量口径')
    if len({x['family'] for x in cases})>1: reasons.append('不同反应家族')
    if len({x['yield_kind'] for x in cases})>1: reasons.append('测量方法或口径不同，不能直接比较收率')
    if len({x['dataset_id'] for x in cases})>1: reasons.append('跨数据集比较，需核对测量校准与实验系列口径')
    if any(not x['yield_kind'].startswith('YIELD:') for x in cases): reasons.append('含 AREA 或未知结果，不能作为收率排名')
    if len({x['target_smiles'] for x in cases})>1: reasons.append('目标产物结构不同')
    if any(not x['target_smiles'] for x in cases): reasons.append('目标产物不明确')
    if any(x['temperature_c'] is None for x in cases): reasons.append('存在非数值或未知温度')
    if len({dumps(x['inputs']) for x in cases})>1: reasons.append('底物、用量或试剂体系不同，存在混杂因素')
    if any(x['review_status']!='approved' for x in cases): reasons.append('存在尚未经专家确认的案例')
    payload={'case_ids':case_ids,'query':query or {},'cases':cases,
             'comparability':'partially_comparable' if reasons else 'comparable',
             'reasons':reasons,'limitations':['历史案例对比不是最优条件或因果证明。','源记录已关联，原文页码核验状态需单独查看。'],
             'evidence_ids':list(dict.fromkeys(x['evidence_id'] for x in cases)),
             'input_revisions':{str(x['id']):x['revision'] for x in cases}}
    if any('不同反应家族'==r or '不能作为收率排名' in r or '目标产物不明确'==r for r in reasons):
        payload['comparability']='not_comparable'
    return payload

def save_comparison(conn,args):
    key=args.get('request_key')
    digest=hashlib.sha256(dumps(args).encode()).hexdigest()
    if key:
        old=conn.execute("SELECT * FROM action_runs WHERE action_id='save-comparison' AND request_key=?",(key,)).fetchone()
        if old:
            if old['args_digest']!=digest: raise ValueError('幂等键已用于不同参数')
            return json.loads(old['output_json'])
    payload=compare_cases(conn,args['case_ids'],args.get('query'))
    oid=create_object(conn,'comparison',args.get('title') or '反应条件比较',payload)
    for cid in args['case_ids']: create_link(conn,'comparison',oid,'reaction_case',cid,'compares_case')
    qid=create_object(conn,'query','比较问题',args.get('query') or {})
    create_link(conn,'comparison',oid,'query',qid,'answers_query')
    result={'comparison_id':oid,'comparability':payload['comparability'],'evidence_ids':payload['evidence_ids']}
    run_id=record_run(conn,'save-comparison',args,result,key)
    create_link(conn,'comparison',oid,'action_run',run_id,'generated_by')
    return result

def review_object(conn,args):
    obj=get_object(conn,args['object_id'])
    if obj['revision']!=args['object_revision']: raise ValueError('对象已更新，请重新核对当前版本')
    rid=create_object(conn,'review','审核：'+obj['label'],args)
    create_link(conn,'review',rid,obj['type_id'],obj['id'],'review_of')
    if obj['type_id']=='reaction_case':
        conn.execute('UPDATE reaction_cases SET review_status=? WHERE id=?',
                     ('approved' if args['decision']=='approved' else 'rejected',obj['id']))
        payload={**obj['payload'],'review_status':'approved' if args['decision']=='approved' else 'rejected'}
        conn.execute('UPDATE semantic_objects SET payload_json=? WHERE id=?',(dumps(payload),obj['id']))
    conn.execute('UPDATE semantic_objects SET revision=revision+1,updated_at=? WHERE id=?',(now(),obj['id']))
    return {'review_id':rid,'object_id':obj['id']}

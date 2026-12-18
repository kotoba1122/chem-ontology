"""Semantic instance service shared by UI, HTTP, Agent and integration adapters."""
import hashlib
import json
import math
from datetime import datetime, timezone

from jsonschema import Draft202012Validator

def now():
    return datetime.now(timezone.utc).isoformat()

def dumps(value):
    return json.dumps(value,ensure_ascii=False,allow_nan=False,sort_keys=True)

def check(schema,value):
    # JSON numbers must be finite, including inside otherwise permissive payloads.
    dumps(value)
    errors=sorted(Draft202012Validator(schema or {}).iter_errors(value),key=lambda e:str(e.path))
    if errors:
        raise ValueError('; '.join(f'{"/".join(map(str,e.path)) or "$"}: {e.message}' for e in errors[:8]))

def object_spec(conn,type_id):
    row=conn.execute('SELECT * FROM object_type_defs WHERE id=?',(type_id,)).fetchone()
    if not row: raise ValueError('对象类型未定义：'+type_id)
    return dict(row),json.loads(row['semantic_json'] or '{}')

def exists(conn,kind,oid):
    # Never interpolate user-provided table names.
    legacy={'molecule':'molecules','reaction':'reactions','property':'properties',
            'experiment':'experiments','tag':'tags','template':'templates','source':'sources'}
    if kind in legacy:
        return bool(conn.execute(f'SELECT 1 FROM {legacy[kind]} WHERE id=?',(oid,)).fetchone())
    return bool(conn.execute('SELECT 1 FROM semantic_objects WHERE type_id=? AND id=?',(kind,oid)).fetchone())

def create_link(conn,from_kind,from_id,to_kind,to_id,link_type_id,props=None,remark=''):
    lt=conn.execute('SELECT * FROM link_type_defs WHERE id=?',(link_type_id,)).fetchone()
    if not lt: raise ValueError('链接类型未定义：'+link_type_id)
    if lt['from_type'] not in ('*',from_kind) or lt['to_type'] not in ('*',to_kind):
        raise ValueError('链接端点类型与定义不一致')
    if not exists(conn,from_kind,from_id) or not exists(conn,to_kind,to_id):
        raise ValueError('链接端点不存在')
    if from_kind==to_kind and from_id==to_id: raise ValueError('不能关联自身')
    props=props or {}
    check({'type':'object'},props)
    fields=json.loads(lt['props_json'] or '[]')
    for field in fields:
        if field.get('required') and field['name'] not in props: raise ValueError('关系缺少属性：'+field['name'])
    row=conn.execute('SELECT id FROM links WHERE from_kind=? AND from_id=? AND to_kind=? AND to_id=? AND link_type_id=?',
                     (from_kind,from_id,to_kind,to_id,link_type_id)).fetchone()
    if row: return row['id']
    return conn.execute('INSERT INTO links(from_kind,from_id,to_kind,to_id,link_type_id,props_json,remark,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)',
                         (from_kind,from_id,to_kind,to_id,link_type_id,dumps(props),remark,now(),now())).lastrowid

def validate_payload(conn,type_id,payload):
    spec,meta=object_spec(conn,type_id)
    if spec['table_name']!='semantic_objects': raise ValueError('此类型请使用现有专用接口')
    check(meta.get('input_schema',{'type':'object'}),payload)
    if payload.get('evidence_id') is not None and not exists(conn,'evidence',payload['evidence_id']):
        raise ValueError('证据引用不存在')
    if type_id=='sample' and not exists(conn,'molecule',payload['molecule_id']): raise ValueError('样品物质不存在')
    if type_id=='measurement' and payload['kind'] in ('YIELD','AREA'):
        if type(payload['value']) not in (int,float) or not 0<=payload['value']<=100 or payload['unit']!='%':
            raise ValueError('YIELD/AREA 需要 0–100 的百分数和 % 单位')
    for field in json.loads(spec['props_json'] or '[]'):
        key=field['name']
        if field.get('required') and payload.get(key) is None: raise ValueError('缺少属性：'+key)
        if key in payload:
            from backend.ontology.validate import validate_value
            errors=validate_value(field.get('data_type','text'),payload[key])
            if errors: raise ValueError('; '.join(errors))
    return spec

def create_object(conn,type_id,label,payload):
    spec=validate_payload(conn,type_id,payload)
    return conn.execute('INSERT INTO semantic_objects(type_id,label,payload_json,created_at,updated_at) VALUES(?,?,?,?,?)',
                         (type_id,label or spec['label'],dumps(payload),now(),now())).lastrowid

def update_object(conn,oid,payload,revision,label=None):
    obj=get_object(conn,oid)
    if obj['type_id'] in ['reaction_case','comparison','action_run','review','document','evidence','query']:
        raise ValueError('源记录和执行产物不可直接覆盖，请导入新版本或记录审核')
    if obj['type_id']=='measurement' and 'raw' in obj['payload']:
        raise ValueError('导入的原始测量不可覆盖，请通过事件追加修订测量')
    if obj['revision']!=revision: raise ValueError('对象版本冲突，请重新加载')
    validate_payload(conn,obj['type_id'],payload)
    conn.execute('INSERT INTO semantic_history VALUES(?,?,?,?,?)',(oid,revision,obj['label'],dumps(obj['payload']),now()))
    conn.execute('UPDATE semantic_objects SET label=?,payload_json=?,revision=revision+1,updated_at=? WHERE id=?',
                 (label or obj['label'],dumps(payload),now(),oid))
    # Measurement changes invalidate comparisons that depend on their parent case.
    conn.execute("UPDATE semantic_objects SET revision=revision+1,updated_at=? WHERE id IN (SELECT from_id FROM links WHERE from_kind='reaction_case' AND to_kind=? AND to_id=?)",(now(),obj['type_id'],oid))
    conn.execute("UPDATE reaction_cases SET review_status='unreviewed' WHERE id IN (SELECT from_id FROM links WHERE from_kind='reaction_case' AND to_kind=? AND to_id=?)",(obj['type_id'],oid))
    return get_object(conn,oid)

def get_object(conn,oid):
    row=conn.execute('SELECT * FROM semantic_objects WHERE id=?',(oid,)).fetchone()
    if not row: raise ValueError('对象不存在')
    result=dict(row)
    result['payload']=json.loads(result.pop('payload_json'))
    # Comparisons carry immutable snapshots and reference revisions.
    if result['type_id']=='comparison':
        result['stale']=any(not (r:=conn.execute('SELECT revision FROM semantic_objects WHERE id=?',(int(k),)).fetchone())
                            or r['revision']!=v for k,v in result['payload'].get('input_revisions',{}).items())
    return result

def record_run(conn,action_id,args,result,request_key=None):
    from backend.ontology.semantic_defs import RELEASE
    digest=hashlib.sha256(dumps(args).encode()).hexdigest()
    definition=conn.execute('SELECT * FROM action_type_defs WHERE id=?',(action_id,)).fetchone()
    run_id=create_object(conn,'action_run','执行：'+action_id,
                         {'action_id':action_id,'status':'success','args':args,'output':result,'ontology_release':RELEASE,
                          'definition_snapshot':dict(definition) if definition else {},
                          'definition_digest':hashlib.sha256(dumps(dict(definition) if definition else {}).encode()).hexdigest()})
    conn.execute('INSERT INTO action_runs VALUES(?,?,?,?,?)',(run_id,action_id,request_key,digest,dumps(result)))
    return run_id

def record_failure(conn,action_id,args,error):
    """Call after the caller rolls back the failed business transaction."""
    create_object(conn,'action_run','失败：'+action_id,
                  {'action_id':action_id,'status':'failed','args':args,
                   'error':{'code':'ACTION_FAILED','message':str(error)}})
    conn.commit()

def validate_property(conn,key,data_type,value,unit=''):
    from backend.ontology.validate import validate_value
    definition=conn.execute('SELECT data_type,unit FROM property_defs WHERE prop_key=?',(key,)).fetchone()
    if definition:
        if data_type!=definition['data_type'] and not (definition['data_type']=='range' and data_type=='number'):
            raise ValueError('属性类型与字典不一致：'+key)
        if unit and definition['unit'] and unit!=definition['unit']: raise ValueError('单位与字典不一致：'+key)
    errors=validate_value(data_type,value)
    if errors: raise ValueError('; '.join(errors))

def preconditions(conn,rules,args):
    for rule in rules or []:
        if not isinstance(rule,dict) or rule.get('kind') not in ['object_exists','field_equals']:
            raise ValueError('不支持的前置条件；仅允许 object_exists/field_equals')
        kind,oid=rule['type_id'],args.get(rule['param'])
        if not exists(conn,kind,oid): raise ValueError('前置条件失败：对象不存在')
        if rule['kind']=='field_equals':
            if kind=='molecule':
                value=dict(conn.execute('SELECT * FROM molecules WHERE id=?',(oid,)).fetchone()).get(rule['field'])
            else: value=get_object(conn,oid)['payload'].get(rule['field'])
            if value!=rule.get('value'): raise ValueError('前置条件失败：'+rule['field'])

def map_result(conn,mapping,args,result):
    def lookup(source,path):
        for part in path.split('.'):
            if not isinstance(source,dict) or part not in source: raise ValueError('结果映射路径缺失：'+path)
            source=source[part]
        return source
    payload={}
    for key,source in mapping.get('fields',{}).items():
        if 'literal' in source: payload[key]=source['literal']
        elif 'output' in source: payload[key]=lookup(result,source['output'])
        elif 'input' in source: payload[key]=lookup(args,source['input'])
        else: raise ValueError('无效结果映射')
    return create_object(conn,mapping['type_id'],mapping.get('label'),payload)

"""Versioned M1 chemical definitions, independent of the source data and HTTP layer.

M2 primitives remain object/link/property/action/function; composition is represented
by links, never by pretending experiments are molecular subclasses.
"""
import hashlib
import json
from pathlib import Path
from datetime import datetime, timezone

RELEASE = 'chem-core-3.0.0'

def obj(label, definition, required, properties, aliases=()):
    return dict(label=label, definition=definition, aliases=list(aliases),
                boundary='Only explicitly reported or reviewed facts; unknown values remain unknown.',
                input_schema=dict(type='object', required=required, properties=properties,
                                  additionalProperties=True))

# 声明
OBJECTS = {
 'reaction_case': obj('反应案例', '某来源中一次具体实验或观测，保留条件、角色、测量及源记录身份；不同实验不按变换哈希合并。',
                      ['source_record_id','inputs','conditions','outcomes'],
                      {'source_record_id':{'type':'string','minLength':1},'inputs':{'type':'array'},
                       'conditions':{'type':'object'},'outcomes':{'type':'array'}}, ['实验案例','reaction experiment']),
 'evidence': obj('证据', '支持某事实的源记录、文档位置或原始摘录；源记录引用不等于原文核验。',
                 ['level','source_ref'], {'level':{'enum':['structured_source_record','document_excerpt','expert_verified']},
                 'source_ref':{'type':'string','minLength':1},'excerpt':{'type':'string'}}),
 'comparison': obj('条件比较结果', '对明确案例集合按测量口径和适用性做出的分析，不是实验最优条件或因果证明。',
                  ['case_ids','comparability','limitations','cases'],
                  {'case_ids':{'type':'array','minItems':2,'uniqueItems':True,'items':{'type':'integer'}},
                   'comparability':{'enum':['comparable','partially_comparable','not_comparable']},
                   'limitations':{'type':'array','items':{'type':'string'}},'cases':{'type':'array'}}),
 'query': obj('反应检索问题', '用户问题、明确结构和筛选限制；名字未解析成结构时不假设结构。',
              [], {'q':{'type':'string'},'smiles':{'type':'string'},'family':{'type':'string'}}),
 'measurement': obj('测量结果', '对特定主体在明确方法和条件下取得的观测；AREA 不等同 YIELD。',
                    ['kind','value','unit','evidence_id'],
                    {'kind':{'enum':['YIELD','AREA','IDENTITY','other']},'value':{},'unit':{'type':'string'},
                     'evidence_id':{'type':'integer'}}),
 'sample': obj('样品/批次', '具有物理身份的样品；纯度和批号属于样品，不能直接推广为分子结构的固定性质。',
              ['molecule_id','batch'], {'molecule_id':{'type':'integer'},'batch':{'type':'string','minLength':1}}),
 'document': obj('原始文献', '用户提供且可定位的全文或实验补充材料；文件和摘录有版本与 SHA-256。',
                ['sha256','source_ref','pages'], {'sha256':{'type':'string'},'source_ref':{'type':'string'},
                'pages':{'type':'integer','minimum':1}}),
 'review': obj('语义审核决定', '审核者对一个对象及其当前版本的确认或驳回；保留理由，不用模型自评分替代。',
              ['object_id','object_revision','decision','reviewer','reason'],
              {'object_id':{'type':'integer'},'object_revision':{'type':'integer'},
               'decision':{'enum':['approved','rejected']},'reviewer':{'type':'string','minLength':1},
               'reason':{'type':'string','minLength':1}}),
 'action_run': obj('动作执行记录', '一次受控动作的输入、输出、版本与依赖关系；记录不等于有效实验事实。',
                  ['action_id','status'], {'action_id':{'type':'string'},'status':{'enum':['success','failed']}}),
}

# 关系声明
LINKS = {
 'supported_by': ('证据依据','reaction_case','evidence'),
 'compares_case': ('比较案例','comparison','reaction_case'),
 'generated_by': ('生成于执行','*','action_run'),
 'answers_query': ('回答问题','comparison','query'),
 'has_measurement': ('测量结果','reaction_case','measurement'),
 'review_of': ('审核对象','review','*'),
 'measured_sample': ('样品测量','sample','measurement'),
 'sample_of': ('物质身份','sample','molecule'),
 'excerpt_of': ('文献摘录','evidence','document'),
}

OUTPUTS = {
 'create-molecule': {'molecule_id':{'type':'integer'},'auto_filled':{'type':'object'}},
 'archive-molecule': {'molecule_id':{'type':'integer'},'status':{'const':'archived'}},
 'mount-property': {'property_id':{'type':'integer'}},
 'update-property': {'property_id':{'type':'integer'}},
 'log-experiment': {'experiment_id':{'type':'integer'},'exp_code':{'type':'string'}},
 'link-molecules': {'relation_id':{'type':'integer'}},
 'compute-and-mount-descriptors': {'molecule_id':{'type':'integer'},'mounted':{'type':'array'}},
 'validate-smiles': {'available':{'type':'boolean'},'valid':{'type':'boolean'}},
 'compute-descriptors': {'available':{'type':'boolean'},'ok':{'type':'boolean'}},
 'depict': {'svg':{'type':'string'}},
}

SKILLS = [{
 'id':'reaction-condition-comparison', 'label':'反应条件检索与比较', 'version':'1.0.0',
 'when_to_use':'用户希望寻找同类反应案例、对比条件、核对原文或保存比较结果。',
 'requires':['至少两个不同案例才能比较','结构歧义需先澄清'],
 'steps':['search-reaction-cases','compare-reaction-cases','查看证据','save-comparison'],
 'stop_conditions':['案例不足','结构解析失败'],
 'guardrails':['AREA 与 YIELD 不混排','不把 AMBIENT 填成 25°C','不声明最优条件或因果关系'],
 'output_type':'comparison', 'execution_endpoint':'/api/skills/reaction-condition-comparison/execute'
}]

# 定义的 functions 存在这里
WORKSPACE_FUNCTIONS = [
 {'id':'search-reaction-cases','label':'检索反应案例','description':'按反应家族、条件和底物相似度查询真实案例，返回来源和审核状态。',
  'params':[{'name':'q','type':'string'},{'name':'family','type':'string'}, {'name':'smiles','type':'string'},
            {'name':'temperature_max','type':'number'},{'name':'time_max','type':'number'},
            {'name':'yield_min','type':'number'},{'name':'page','type':'integer'}, {'name':'page_size','type':'integer'}],
  'output_schema':{'type':'object','required':['items','total','limitations']}},
 {'id':'compare-reaction-cases','label':'比较反应条件','description':'至少两个案例，检查 AREA/YIELD、目标产物、方法、条件、审核状态及混杂因素。',
  'params':[{'name':'case_ids','type':'list','items_type':'integer','required':True,'minItems':2,'maxItems':20},
            {'name':'query','type':'json'}], 'output_schema':OBJECTS['comparison']['input_schema']},
 {'id':'search-evidence','label':'检索文献证据','description':'检索用户已接入文献的原文片段，返回页码与证据引用，不虚构原文。',
  'params':[{'name':'q','type':'string','required':True},{'name':'document_id','type':'integer'}],
  'output_schema':{'type':'object','required':['items','limitations']}},
]

# 定义的 actions 存在这里
WORKSPACE_ACTIONS = [
 {'id':'save-comparison','label':'保存条件比较','target':'comparison',
  'description':'比较至少两个案例，持久化比较结果、问题、证据依赖和执行记录；不产生实验最优结论。',
  'params':[{'name':'case_ids','type':'list','items_type':'integer','required':True,'minItems':2,'maxItems':20},
            {'name':'query','type':'json'},{'name':'title','type':'string'},{'name':'request_key','type':'string'}],
  'output_schema':{'type':'object','required':['comparison_id','comparability','evidence_ids']}},
 {'id':'review-semantic-object','label':'确认语义与证据','target':'review',
  'description':'审核当前对象版本，记录审核者和理由；源记录引用不能自动升级为原文已核验。',
  'params':[{'name':'object_id','type':'integer','required':True},{'name':'object_revision','type':'integer','required':True},
            {'name':'decision','type':'enum','enum':['approved','rejected'],'required':True},
            {'name':'reviewer','type':'string','required':True},{'name':'reason','type':'string','required':True}],
  'output_schema':{'type':'object','required':['review_id','object_id']}},
]

def migrate_semantics(conn):
    schema = Path(__file__).resolve().parents[1]/'schema'/'semantic.sql'
    conn.executescript(schema.read_text())
    ts=datetime.now(timezone.utc).isoformat()
    # Original meta schema may be absent in very old databases.
    conn.executescript((schema.parent/'meta.sql').read_text())
    for table in ['object_type_defs','link_type_defs','action_type_defs','function_defs','property_defs']:
        if 'semantic_json' not in {r[1] for r in conn.execute(f'PRAGMA table_info({table})')}:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN semantic_json TEXT DEFAULT '{{}}'")
    for oid,spec in OBJECTS.items():
        conn.execute('INSERT OR IGNORE INTO object_type_defs(id,label,is_root,description,table_name,props_json,semantic_json,created_at) VALUES(?,?,0,?,?,?,?,?)',
                     (oid,spec['label'],spec['definition'],'semantic_objects','[]',json.dumps(spec,ensure_ascii=False),ts))
    for lid,(label,source,target) in LINKS.items():
        conn.execute('INSERT OR IGNORE INTO link_type_defs(id,label,from_type,to_type,description,props_json,created_at) VALUES(?,?,?,?,?,?,?)',
                     (lid,label,source,target,'Typed reference; endpoints validated by semantic service','[]',ts))
    for table,items in [('action_type_defs',WORKSPACE_ACTIONS),('function_defs',WORKSPACE_FUNCTIONS)]:
        for spec in items:
            meta={'version':'1.0.0','definition':spec['description'],'output_schema':spec['output_schema'],
                  'effect':'write' if table=='action_type_defs' else 'read'}
            cols=['id','label','description','params_json','handler_json','semantic_json','created_at']
            values=[spec['id'],spec['label'],spec['description'],json.dumps(spec['params']),
                    json.dumps({'type':'builtin','name':spec['id']}),json.dumps(meta),ts]
            if table=='action_type_defs': cols.append('target_type'); values.append(spec['target'])
            conn.execute(f'INSERT OR IGNORE INTO {table}({",".join(cols)}) VALUES({",".join("?" for _ in cols)})',values)
    for table in ['action_type_defs','function_defs']:
        for row in conn.execute(f'SELECT id,description,semantic_json FROM {table}').fetchall():
            meta=json.loads(row['semantic_json'] or '{}')
            props=OUTPUTS.get(row['id'],{})
            meta.setdefault('output_schema',dict(type='object',properties=props,required=list(props)))
            meta.setdefault('error_schema',{'type':'object','required':['code','message'],
                                           'properties':{'code':{'type':'string'},'message':{'type':'string'}}})
            meta.setdefault('definition',row['description'] or row['id'])
            meta.setdefault('version','1.0.0')
            meta.setdefault('effect','write' if table=='action_type_defs' else 'read')
            conn.execute(f'UPDATE {table} SET semantic_json=? WHERE id=?',(json.dumps(meta,ensure_ascii=False),row['id']))
    for table in ['object_type_defs','link_type_defs']:
        for row in conn.execute(f'SELECT id,label,description,semantic_json FROM {table}').fetchall():
            meta=json.loads(row['semantic_json'] or '{}')
            meta.setdefault('definition',row['description'] or row['label'] or row['id'])
            meta.setdefault('aliases',[])
            meta.setdefault('version','1.0.0')
            if table=='object_type_defs' and row['id']=='molecule':
                meta['definition']='具有结构身份的化学实体；不等同于实际样品、批次或一次实验。'
                meta['aliases']=['chemical entity','化学实体']
            conn.execute(f'UPDATE {table} SET semantic_json=? WHERE id=?',(json.dumps(meta,ensure_ascii=False),row['id']))
    property_semantics={
        '收率':{'aliases':['yield'],'definition':'特定实验与产物的测量比例；必须说明分析/分离口径，AREA 不是 YIELD。','boundary':'属于实验测量，不是分子的固定属性。'},
        '纯度':{'aliases':['purity'],'definition':'特定样品在某测量方法下的纯度；需关联样品/批次。'},
        'LogP':{'aliases':['logP','辛醇水分配系数'],'definition':'需区分测量与算法计算的辛醇/水分配系数对数；保留来源和方法。'},
        '熔点':{'aliases':['melting point','mp'],'definition':'样品在报告压力与方法下的熔化温度或范围；分解温度不可混用。'},
        '密度':{'aliases':['density'],'definition':'样品在报告温度与压力下的质量/体积。'},
    }
    for row in conn.execute('SELECT id,prop_key,semantic_json FROM property_defs').fetchall():
        meta=json.loads(row['semantic_json'] or '{}')
        for key,value in property_semantics.get(row['prop_key'],{'definition':row['prop_key']+'；使用时需保留来源、方法与适用条件。','aliases':[]}).items(): meta.setdefault(key,value)
        conn.execute('UPDATE property_defs SET semantic_json=? WHERE id=?',(json.dumps(meta,ensure_ascii=False),row['id']))
    # Containment is expressed by links, not subclass/parent inheritance.
    conn.execute("UPDATE object_type_defs SET parent_id=NULL WHERE id IN ('property','experiment','tag') AND parent_id='molecule'")
    conn.execute("UPDATE object_type_defs SET description=? WHERE id='molecule'",('化学结构身份；样品批次、实验及测量为独立对象。',))
    snapshot=json.dumps({'release':RELEASE,'object_types':OBJECTS,'link_types':LINKS,'skills':SKILLS},ensure_ascii=False,sort_keys=True)
    conn.execute('INSERT OR IGNORE INTO ontology_releases VALUES(?,?,?,?)',(RELEASE,snapshot,hashlib.sha256(snapshot.encode()).hexdigest(),ts))

def descriptors():
    return {'release':RELEASE,'skills':SKILLS,'principles':['definition/data/runtime separation','unknown is not zero','reported facts are not predictions']}

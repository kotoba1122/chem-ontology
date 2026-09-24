# -*- coding: utf-8 -*-
"""
本体默认元模型常量（从 ontology.py 拆出）

    DATA_TYPES            强类型属性支持的数据类型
    DEFAULT_OBJECT_TYPES  对象类型（molecule 根 + property/experiment/tag + 方案 B 反应级）
    DEFAULT_LINK_TYPES    链接类型（分子间 8 类 + 方案 B 反应级 7 类）
    DEFAULT_ACTION_TYPES  动作类型（受控写操作的声明 + 参数规格）
    DEFAULT_FUNCTIONS     函数（RDKit 计算类）

数据库 meta 表为空时以这些常量回落；增量合入既有库用 PLAN_B_*_IDS。
"""

DATA_TYPES = ['text', 'number', 'range', 'bool', 'date', 'json', 'url']

# ============================================================
# Object Types / Link Types（语义层声明）
# ============================================================
DEFAULT_OBJECT_TYPES = [
    {'id': 'molecule', 'label': '分子', 'root': True, 'table': 'molecules',
     'description': '本体唯一的根对象类型，一切信息以属性/实验/标签的形式挂载在它下面'},
    {'id': 'property', 'label': '属性', 'root': False, 'table': 'properties',
     'parent': 'molecule', 'description': '挂在分子上的自定义键值属性，schema 自由扩展'},
    {'id': 'experiment', 'label': '实验记录', 'root': False, 'table': 'experiments',
     'parent': 'molecule', 'description': '电子实验记录 ELN，结构化字段挂在分子下'},
    {'id': 'tag', 'label': '标签', 'root': False, 'table': 'tags',
     'parent': 'molecule', 'description': '多对多标签'},
    # 方案 B：反应级对象。分子仍是唯一「属性挂载根」，反应/模板/来源是独立对象但不挂属性
    {'id': 'reaction', 'label': '反应', 'root': False, 'table': 'reactions',
     'description': '反应级专利数据：独立对象，通过 has_reactant/has_product 等链接组成反应网络'},
    {'id': 'template', 'label': '逆合成模板', 'root': False, 'table': 'templates',
     'description': 'retro_template + template_hash，反应经 uses_template 链接引用'},
    {'id': 'source', 'label': '数据来源', 'root': False, 'table': 'sources',
     'description': '专利/文献来源（source + patent_id 去重），反应经 from_source 链接引用'},
]

DEFAULT_LINK_TYPES = [
    {'id': 'precursor',  'label': '前体',   'from': 'molecule', 'to': 'molecule'},
    {'id': 'product',    'label': '产物',   'from': 'molecule', 'to': 'molecule'},
    {'id': 'byproduct',  'label': '副产物', 'from': 'molecule', 'to': 'molecule'},
    {'id': 'analog',     'label': '类似物', 'from': 'molecule', 'to': 'molecule'},
    {'id': 'derivative', 'label': '衍生物', 'from': 'molecule', 'to': 'molecule'},
    {'id': 'homolog',    'label': '同系物', 'from': 'molecule', 'to': 'molecule'},
    {'id': 'catalyst',   'label': '催化剂', 'from': 'molecule', 'to': 'molecule'},
    {'id': 'related',    'label': '相关',   'from': 'molecule', 'to': 'molecule'},
    # 方案 B：反应级链接（reaction 为起点；label 避开旧类型中文名，防止别名映射串扰）
    {'id': 'has_reactant', 'label': '反应物',  'from': 'reaction', 'to': 'molecule'},
    {'id': 'has_product',  'label': '生成物',  'from': 'reaction', 'to': 'molecule'},
    {'id': 'has_catalyst', 'label': '催化',    'from': 'reaction', 'to': 'molecule'},
    {'id': 'has_reagent',  'label': '试剂',    'from': 'reaction', 'to': 'molecule'},
    {'id': 'has_solvent',  'label': '溶剂',    'from': 'reaction', 'to': 'molecule'},
    {'id': 'uses_template','label': '使用模板', 'from': 'reaction', 'to': 'template'},
    {'id': 'from_source',  'label': '来源',    'from': 'reaction', 'to': 'source'},
]

# 方案 B 新增类型 id 集合（db.py 增量合入既有库用）
PLAN_B_OBJECT_IDS = {'reaction', 'template', 'source'}
PLAN_B_LINK_IDS = {'has_reactant', 'has_product', 'has_catalyst', 'has_reagent',
                   'has_solvent', 'uses_template', 'from_source'}

# ============================================================
# Action Types（动力学层：受控写操作）
#   params: [{name,label,type,required,enum,hint}]
# ============================================================
_REL_ENUM = [l['label'] for l in DEFAULT_LINK_TYPES
             if l.get('from') == 'molecule' and l.get('to') == 'molecule']
_CAT_ENUM = ['未分类', '小分子', '催化剂', '配体', '溶剂', '中间体', '原料', '产物', '标准品', '聚合物']

DEFAULT_ACTION_TYPES = [
    {'id': 'create-molecule', 'label': '创建分子本体', 'target': 'molecule',
     'description': '新建一个分子根对象；若提供 SMILES 且装有 RDKit，将自动校验并回填分子式/分子量',
     'params': [
         {'name': 'name', 'label': '名称', 'type': 'string', 'required': True},
         {'name': 'smiles', 'label': 'SMILES', 'type': 'string'},
         {'name': 'formula', 'label': '分子式', 'type': 'string'},
         {'name': 'cas', 'label': 'CAS 号', 'type': 'string'},
         {'name': 'category', 'label': '分类', 'type': 'enum', 'enum': _CAT_ENUM},
         {'name': 'owner', 'label': '负责人', 'type': 'string'},
         {'name': 'tags', 'label': '标签', 'type': 'list', 'hint': '字符串数组'},
     ]},
    {'id': 'archive-molecule', 'label': '归档分子', 'target': 'molecule',
     'description': '将分子状态置为 archived（不删除数据）',
     'params': [{'name': 'molecule_id', 'label': '分子', 'type': 'object:molecule', 'required': True}]},
    {'id': 'mount-property', 'label': '挂载属性', 'target': 'property',
     'description': '给分子挂载一条强类型属性；属性值按 data_type 严格校验，校验失败拒绝写入',
     'params': [
         {'name': 'molecule_id', 'label': '分子', 'type': 'object:molecule', 'required': True},
         {'name': 'prop_key', 'label': '属性名', 'type': 'string', 'required': True},
         {'name': 'prop_value', 'label': '属性值', 'type': 'string', 'required': True},
         {'name': 'group_name', 'label': '属性分组', 'type': 'string'},
         {'name': 'data_type', 'label': '数据类型', 'type': 'enum', 'enum': DATA_TYPES},
         {'name': 'unit', 'label': '单位', 'type': 'string'},
         {'name': 'source', 'label': '来源', 'type': 'string', 'hint': '实测/文献/计算/供应商'},
     ]},
    {'id': 'update-property', 'label': '更新属性值', 'target': 'property',
     'description': '更新属性值；旧值自动进入 property_history 历史表',
     'params': [
         {'name': 'property_id', 'label': '属性', 'type': 'object:property', 'required': True},
         {'name': 'prop_value', 'label': '新属性值', 'type': 'string', 'required': True},
         {'name': 'source', 'label': '来源', 'type': 'string'},
     ]},
    {'id': 'log-experiment', 'label': '登记实验记录', 'target': 'experiment',
     'description': '在分子下登记一条 ELN 实验记录',
     'params': [
         {'name': 'molecule_id', 'label': '分子', 'type': 'object:molecule', 'required': True},
         {'name': 'title', 'label': '实验标题', 'type': 'string', 'required': True},
         {'name': 'exp_type', 'label': '实验类型', 'type': 'enum',
          'enum': ['合成', '表征', '纯化', '测试', '计算', '其它']},
         {'name': 'operator', 'label': '操作人', 'type': 'string'},
         {'name': 'status', 'label': '状态', 'type': 'enum', 'enum': ['计划', '进行中', '完成', '失败']},
         {'name': 'yield_value', 'label': '产率 %', 'type': 'number', 'hint': '0-100'},
         {'name': 'goal', 'label': '实验目的', 'type': 'string'},
         {'name': 'procedure', 'label': '实验步骤', 'type': 'string'},
         {'name': 'result', 'label': '实验结果', 'type': 'string'},
         {'name': 'conclusion', 'label': '结论', 'type': 'string'},
     ]},
    {'id': 'link-molecules', 'label': '建立分子关系', 'target': 'molecule',
     'description': '在两个分子之间建立有类型的语义链接',
     'params': [
         {'name': 'from_id', 'label': '源分子', 'type': 'object:molecule', 'required': True},
         {'name': 'to_id', 'label': '目标分子', 'type': 'object:molecule', 'required': True},
         {'name': 'rel_type', 'label': '关系类型', 'type': 'enum', 'enum': _REL_ENUM, 'required': True},
         {'name': 'remark', 'label': '说明', 'type': 'string'},
     ]},
    {'id': 'compute-and-mount-descriptors', 'label': '计算并挂载描述符', 'target': 'molecule',
     'description': '调用 RDKit 从分子的 SMILES 计算分子式/分子量/LogP/TPSA 等描述符，并以属性形式挂载到分子上',
     'params': [{'name': 'molecule_id', 'label': '分子', 'type': 'object:molecule', 'required': True}]},
]

DEFAULT_FUNCTIONS = [
    {'id': 'validate-smiles', 'label': 'SMILES 校验与规范化', 'needs_rdkit': True,
     'params': [{'name': 'smiles', 'type': 'string', 'required': True}],
     'description': '校验 SMILES 合法性，返回规范化（canonical）SMILES'},
    {'id': 'compute-descriptors', 'label': '计算分子描述符', 'needs_rdkit': True,
     'params': [{'name': 'smiles', 'type': 'string', 'required': True}],
     'description': '计算分子式、精确分子量、LogP、TPSA、氢键给/受体数、可旋转键数'},
    {'id': 'depict', 'label': '二维结构图', 'needs_rdkit': True,
     'params': [{'name': 'smiles', 'type': 'string', 'required': True}],
     'description': '生成 SVG 二维结构图'},
]

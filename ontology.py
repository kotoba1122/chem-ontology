# -*- coding: utf-8 -*-
"""
本体定义层（对照 Palantir Foundry Ontology 的五个原语）——门面模块

    Object Types  —— 对象类型：分子（根对象）、属性、实验记录、标签
    Link Types    —— 链接类型：分子间的有向语义关系
    Action Types  —— 动作类型：对本体的一切「受控写操作」，带参数校验与审计
    Functions     —— 函数：可复用的服务端计算逻辑（RDKit 描述符 / SMILES 校验 / 结构图）
    Interfaces    —— 接口形状：TypedProperty（强类型属性）为所有对象共享的能力形状

实现已按职能拆到子模块，这里统一 re-export 保持 `import ontology as ONT` 不变：

    ontology_defaults.py  默认元模型常量（DATA_TYPES / DEFAULT_* / PLAN_B_*）
    ontology_validate.py  validate_value / validate_params
    ontology_rdkit.py     RDKit 计算（HAVE_RDKIT / validate_smiles / depict_svg ...）
    ontology_loader.py    load_ontology / build_descriptor

动作的执行体在 backend/routes/legacy_ontology.py（那里才有数据库访问）。
"""

from backend.ontology.defaults import (  # noqa: F401
    DATA_TYPES, DEFAULT_OBJECT_TYPES, DEFAULT_LINK_TYPES,
    PLAN_B_OBJECT_IDS, PLAN_B_LINK_IDS, DEFAULT_ACTION_TYPES, DEFAULT_FUNCTIONS,
)
from backend.ontology.validate import validate_value, validate_params  # noqa: F401
from backend.ontology.rdkit import (  # noqa: F401
    HAVE_RDKIT, Chem, validate_smiles, compute_descriptors, rdMolFormula,
    depict_svg, function_catalog,
)
from backend.ontology.loader import load_ontology, build_descriptor  # noqa: F401

OBJECT_TYPES = None  # 占位防误用：运行期本体一律经 load_ontology(conn) 读取

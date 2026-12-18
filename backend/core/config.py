# -*- coding: utf-8 -*-
"""
全局配置：加载 .env 环境变量，导出项目路径常量。

    BASE_DIR       项目根目录（backend/ 的上一级）
    DATA_DIR       数据目录（各项目 SQLite、projects.json、回收站）
    TEMPLATES_DIR  项目模板目录（chem-basic.yaml 等）
"""
import os

from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 加载 .env（不存在时静默跳过，不影响运行）
load_dotenv(os.path.join(BASE_DIR, '.env'))

DATA_DIR = os.environ.get('CHEM_DATA_DIR') or os.path.join(BASE_DIR, 'data')
TEMPLATES_DIR = os.path.join(DATA_DIR, 'templates')
TRASH_DIR = os.path.join(DATA_DIR, '.trash')

# 确保数据目录存在
for _d in (DATA_DIR, TEMPLATES_DIR, TRASH_DIR):
    os.makedirs(_d, exist_ok=True)

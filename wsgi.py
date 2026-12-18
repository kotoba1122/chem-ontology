# -*- coding: utf-8 -*-
"""生产入口：python wsgi.py（waitress WSGI 服务器，跨平台纯 Python）

环境变量：
    PORT        监听端口，默认 5000
    HOST        监听地址，默认 0.0.0.0
    CHEM_TOKEN  设置后所有写接口（POST/PUT/DELETE）要求 X-API-Token 头
    THREADS     waitress 线程数，默认 8
"""
import os

from app import app
from backend.core.db import init_project_db

init_project_db('default')  # 幂等：建库 / 补齐缺失表 / 内置属性字典

if __name__ == '__main__':
    try:
        from waitress import serve
    except ImportError:
        raise SystemExit('未安装 waitress：pip install waitress（或改用 python app.py 开发模式）')
    host = os.environ.get('HOST', '127.0.0.1')
    port = int(os.environ.get('PORT', 5000))
    threads = int(os.environ.get('THREADS', 8))
    print('化学本体平台 · 生产模式  http://%s:%d  (threads=%d)' % (host, port, threads))
    serve(app, host=host, port=port, threads=threads)

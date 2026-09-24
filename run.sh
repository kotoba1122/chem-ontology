#!/usr/bin/env bash
# ==========================================================
#  化学本体平台 · Linux/macOS 一键启动
#    ./run.sh          生产模式（waitress）
#    ./run.sh dev      开发模式（Flask 自带服务器）
#    ./run.sh seed     写入演示数据后启动
# ==========================================================
set -e
cd "$(dirname "$0")"

PY=python3
command -v python3 >/dev/null 2>&1 || PY=python

if [ ! -d .venv ]; then
    echo "[初始化] 创建虚拟环境 .venv ..."
    $PY -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate

echo "[初始化] 安装依赖 ..."
python -m pip install -q -r requirements.txt

if [ "$1" = "seed" ]; then
    echo "[数据] 写入演示数据（会清空现有数据）..."
    python seed.py
fi

if [ "$1" = "dev" ]; then
    echo "[启动] 开发模式  http://127.0.0.1:5000"
    exec python app.py
else
    echo "[启动] 生产模式  http://127.0.0.1:5000"
    exec python wsgi.py
fi

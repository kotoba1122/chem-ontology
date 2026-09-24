@echo off
rem ==========================================================
rem  化学本体平台 · Windows 一键启动
rem    run.bat          生产模式启动（waitress）
rem    run.bat dev      开发模式启动（Flask 自带服务器）
rem    run.bat seed     写入演示数据后启动
rem ==========================================================
chcp 65001 >nul
cd /d %~dp0

where python >nul 2>nul
if errorlevel 1 (
    echo [错误] 未找到 python，请先安装 Python 3.10+ 并加入 PATH
    pause
    exit /b 1
)

if not exist .venv (
    echo [初始化] 创建虚拟环境 .venv ...
    python -m venv .venv
)
call .venv\Scripts\activate.bat

echo [初始化] 安装依赖 ...
python -m pip install -q -r requirements.txt

if /i "%1"=="seed" (
    echo [数据] 写入演示数据（会清空现有数据）...
    python seed.py
)

if /i "%1"=="dev" (
    echo [启动] 开发模式  http://127.0.0.1:5000
    python app.py
) else (
    echo [启动] 生产模式  http://127.0.0.1:5000
    python wsgi.py
)

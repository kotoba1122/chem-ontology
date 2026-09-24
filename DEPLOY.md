# 部署文档 · 化学本体平台（Chemical Ontology Platform）

适用版本：v2（含 Palantir 式本体层：Action Types / Functions / 属性历史）

---

## 1. 系统要求

| 项目 | 要求 |
|---|---|
| Python | 3.10 及以上（Windows / Linux / macOS 均可） |
| 依赖 | `flask`、`waitress`（见 `requirements.txt`，纯 Python，无编译） |
| 可选 | `rdkit`（SMILES 校验、描述符计算、二维结构图；不装则这些功能自动降级，其余不受影响） |
| 数据库 | SQLite，多项目隔离（`data/proj_<id>.db`），随服务首次启动自动创建，零配置 |
| 浏览器 | 任一现代浏览器（前端为 Vue 3 构建产物，位于 `backend/static_vue/`，访问入口 `/app/`） |

## 2. 快速启动

### Windows

```bat
run.bat          :: 生产模式（推荐，waitress）
run.bat dev      :: 开发模式（Flask 自带服务器）
run.bat seed     :: 先写入 6 个分子的演示数据，再启动（注意：会清空现有数据）
```

### Linux / macOS

```bash
chmod +x run.sh
./run.sh          # 生产模式
./run.sh dev      # 开发模式
./run.sh seed     # 演示数据 + 启动
```

脚本会自动：创建 `.venv` 虚拟环境 → 安装依赖 → 启动服务。
启动后访问 `http://127.0.0.1:5000/app/`。

### 手动方式（不用脚本）

```bash
pip install -r requirements.txt
pip install rdkit        # 可选，启用结构图/描述符
python wsgi.py           # 生产；或 python app.py 开发模式
```

## 3. 环境变量

| 变量 | 默认 | 说明 |
|---|---|---|
| `PORT` | `5000` | 监听端口 |
| `HOST` | `0.0.0.0` | 监听地址（仅本机访问可设 `127.0.0.1`） |
| `THREADS` | `8` | waitress 工作线程数 |
| `CHEM_TOKEN` | （空） | **设置后**，所有写接口（POST/PUT/DELETE）必须携带请求头 `X-API-Token: <值>`；读接口不受影响。适合把服务挂到组内局域网时的最低限度保护 |

示例（Windows）：`set CHEM_TOKEN=s3cret && python wsgi.py`
示例（Linux）：`CHEM_TOKEN=s3cret python wsgi.py`

## 4. 生产部署

### 4.1 Linux · systemd 常驻

新建 `/etc/systemd/system/chem-ontology.service`：

```ini
[Unit]
Description=Chemical Ontology Platform
After=network.target

[Service]
WorkingDirectory=/opt/chem-ontology
Environment=PORT=5000
Environment=CHEM_TOKEN=请改成随机串
ExecStart=/opt/chem-ontology/.venv/bin/python wsgi.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now chem-ontology
```

### 4.2 Windows · 开机常驻

方式一（任务计划程序）：触发器「登录时」，操作运行 `run.bat`，起始位置填项目目录。
方式二（NSSM 注册为服务）：

```bat
nssm install ChemOntology "C:\path\to\chem-ontology\.venv\Scripts\python.exe" wsgi.py
nssm set ChemOntology AppDirectory C:\path\to\chem-ontology
nssm start ChemOntology
```

### 4.3 反向代理（可选）

Nginx 示例：

```nginx
location / {
    proxy_pass http://127.0.0.1:5000;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
}
```

## 5. 数据备份与恢复

- **备份**：`python backup.py` → 输出到 `backups/chem_ontology_YYYYMMDD_HHMMSS.db`（SQLite 在线备份，服务运行时可安全执行，自动保留最近 30 份）。建议加入计划任务每日执行。
- **恢复**：停服 → 用备份文件替换对应项目库 `data/proj_<id>.db` → 重启。
- **逻辑导出**：界面「数据 → 导出全部 JSON」或 `GET /api/export`，可用于跨环境迁移与人工审阅；`POST /api/import`（merge/append）导回。

## 6. 升级与迁移

- 表结构变更全部走 `backend/schema/base.sql` 与 `meta.sql` 的 `CREATE TABLE IF NOT EXISTS`，**直接替换代码重启即可**，旧库自动补齐新表（如本次新增的 `property_history`），不会清空数据。
- 建议升级前先 `python backup.py`。

## 7. 健康检查与冒烟测试

- 健康检查：`GET /api/health` → `{"status":"up","rdkit":true/false}`，可接入监控。
- 冒烟测试：`python smoke_test.py`（不启动服务器，51 项接口用例全过才算部署成功）。

## 8. 新增本体层接口（v2）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/ontology` | 机器可读的本体描述：对象类型 / 链接类型 / 属性类型 / 动作类型 / 函数目录 |
| GET | `/api/actions` | 动作类型目录（含参数声明，供 UI 或 Agent 发现） |
| POST | `/api/actions/<id>/execute` | 执行受控动作：声明式参数校验（422）→ 事务执行 → 审计留痕 |
| GET | `/api/functions` | 函数目录 |
| POST | `/api/functions/<id>` | `validate-smiles` / `compute-descriptors` / `depict` |
| GET | `/api/molecules/<id>/depict.svg` | 二维结构图（需 RDKit，无 SMILES 时 404） |
| GET | `/api/properties/<id>/history` | 属性历史版本（更新/删除前的旧值留档） |
| GET | `/api/health` | 健康检查 |

内置动作：`create-molecule`、`archive-molecule`、`mount-property`、`update-property`、`log-experiment`、`link-molecules`、`compute-and-mount-descriptors`。

## 9. 故障排查

| 现象 | 处理 |
|---|---|
| 结构图/描述符按钮报「RDKit 未安装」 | `pip install rdkit` 后重启；不装则忽略，属预期降级 |
| 写接口全部 401 | 设置了 `CHEM_TOKEN` 但前端/调用方没带 `X-API-Token` 头 |
| 端口被占用 | 改 `PORT` 环境变量后重启 |
| 数据库锁（database is locked） | 确认没有第二个进程占用同一 db 文件；备份请用 `backup.py` 而非直接复制运行中的文件 |

# 化学本体平台（Chemical Ontology Platform）

B/S 架构的化学本体管理系统。**分子（Molecule）是唯一的根节点类型**，理化性质、安全信息、表征数据、质量指标、电子实验记录（ELN）、标签等全部以「属性节点」的形式挂载在根节点上；属性分组在图谱上形成中间层；分子与分子之间通过语义关系连接成网络。

前端：Vue 3 + TypeScript + Ant Design Vue（源码在 `frontend/`，构建产物 `backend/static_vue/`，访问入口 `/app/`）
后端：Python Flask + SQLite（多项目隔离，每项目独立数据库，零配置）

---

## 一、快速开始

```bash
cd chem-ontology
pip install -r requirements.txt      # flask / python-dotenv / openai / openpyxl 等
python seed.py                       # 可选：生成 default 项目演示数据
python app.py                        # 启动
# 浏览器打开 http://127.0.0.1:5000/app/
```

> 前端改动时：进入 `frontend/` 执行 `npm install && npm run build`，产物输出到 `backend/static_vue/`。

项目数据库 `data/proj_default.db` 在首次启动时自动创建；重复执行 `app.py` 不会覆盖已有数据。
`python smoke_test.py` 可在不启动服务器的情况下跑通全部接口。

---

## 二、目录结构

```
chem-ontology/
├── app.py                # Flask 后端：REST 接口（CRUD / 图谱 / 搜索 / 导入导出）+ /app/ 前端托管
├── ontology.py           # 本体定义层：默认对象/链接/动作/函数声明 + load_ontology 元模型加载
├── backend/
│   ├── config.py         # 路径与目录常量（data/、模板、回收站）
│   ├── db.py             # 多项目注册表与项目库初始化/迁移
│   ├── llm.py            # LLM 接入层（配置、日志、流式）
│   ├── tools.py          # Agent 工具 Schema 与危险动作确认
│   ├── workflow.py       # 工具流 Agent 执行器
│   ├── schema/           # base.sql / meta.sql / chem-basic.yaml 模板
│   ├── routes/           # projects / importers / llm_routes / ontology_admin / catalysts 等
│   └── static_vue/       # Vue 前端构建产物（frontend/ npm run build 生成）
├── frontend/             # Vue 3 + TS 前端源码（npm run build 输出到 backend/static_vue）
├── wsgi.py               # 生产入口（waitress）
├── seed.py               # 演示数据生成（default 项目）
├── smoke_test.py         # 接口冒烟测试
├── backup.py             # SQLite 在线备份
├── run.bat / run.sh      # 一键启动脚本
├── DEPLOY.md             # 部署文档
└── data/                 # 项目数据库（proj_<id>.db）、projects.json、回收站
```

---

## 三、数据模型

| 表 | 作用 | 说明 |
|---|---|---|
| `molecules` | **本体根节点** | code / name / formula / smiles / inchi / cas / mol_weight / category / status |
| `properties` | 挂在根节点上的自定义属性 | `prop_key + prop_value + group_name + data_type + unit + source`，schema 完全自由 |
| `property_defs` | 属性字典 | 预置常用属性名与单位，用于下拉提示与「从字典批量挂载」 |
| `experiments` | 电子实验记录 ELN | 挂在分子下，含目的/物料/步骤/条件/结果/产率/结论/附件 |
| `tags` / `molecule_tags` | 标签 | 多对多 |
| `relations` | 分子间语义关系 | 前体 / 产物 / 类似物 / 衍生物 / 催化剂 … |
| `activity` | 操作留痕 | 记录每一次增删改与导入，满足实验数据的可追溯要求 |

> 属性不必提前定义字段名——任何新 key 都可以随时挂到任意分子上，旧数据不受影响。这正是「随着项目推进，根节点信息越来越多」的应对方式。

---

## 四、主要接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET/POST | `/api/molecules` | 分页列表（支持 q / category / status / tag / 排序）与新建 |
| GET/PUT/DELETE | `/api/molecules/<id>` | 单分子详情（含属性、实验、关系）/ 更新 / 删除（级联） |
| POST | `/api/molecules/<id>/duplicate` | 连同属性与标签复制本体 |
| GET/POST | `/api/molecules/<id>/properties` | 属性列表 / 新增 |
| POST | `/api/molecules/<id>/properties/bulk` | 批量粘贴（每行 `键=值`） |
| PUT/DELETE | `/api/properties/<id>` | 属性更新 / 删除 |
| GET/POST | `/api/molecules/<id>/experiments` | 实验记录列表 / 新增 |
| PUT/DELETE | `/api/experiments/<id>` | 实验记录更新 / 删除 |
| GET/POST/DELETE | `/api/property-defs[/<id>]` | 属性字典管理 |
| GET/POST/DELETE | `/api/relations` | 分子关系 |
| GET | `/api/graph?scope=molecule&molecule_id=1&types=group,property,experiment` | 图谱节点与边 |
| GET | `/api/search?q=` | 全局搜索（分子 / 属性 / 实验记录） |
| GET | `/api/export[?molecule_id=]` | 导出 JSON |
| POST | `/api/import`、`/api/import/csv` | JSON 导入（merge/append）、CSV 批量建分子 |
| GET | `/api/activity` | 操作日志 |
| GET | `/api/ontology` | 机器可读的本体描述（对象/链接/属性/动作/函数，Palantir 式语义层） |
| GET/POST | `/api/actions`、`/api/actions/<id>/execute` | 受控动作（Action Types）：参数校验 + 事务执行 + 审计留痕 |
| GET/POST | `/api/functions`、`/api/functions/<id>` | 服务端函数：SMILES 校验 / 描述符计算 / 结构图（RDKit，可选） |
| GET | `/api/molecules/<id>/depict.svg` | 分子二维结构图 |
| GET | `/api/properties/<id>/history` | 属性历史版本（更新/删除前旧值自动留档） |
| GET | `/api/health` | 健康检查 |

---

## 五、界面功能

- **左侧本体库**：分类 / 状态 / 排序筛选，分页，显示每个分子的属性数与实验数、标签。
- **概览**：根节点信息 + 挂载概况 + 最近实验。
- **属性集**：按 `group_name` 分组展示；支持单条增删改、批量粘贴（每行一条 `属性名=值`）、从属性字典勾选挂载、本地关键字过滤。
- **实验记录 ELN**：结构化字段（目的 / 物料 / 步骤 / 条件 / 结果 / 产率 / 结论 / 附件），按状态筛选，支持展开详情、编辑、复制新建、删除。
- **图谱视图**：分子—属性组—属性 / 分子—实验记录 / 分子—标签 / 分子—分子关系；滚轮缩放、画布平移、拖拽节点重排、点击节点跳转；可切换「当前分子本体」或「全库」范围。
- **全局搜索**：跨分子名 / 编号 / 分子式 / SMILES / 属性值 / 实验记录，点击结果直接跳到对应 Tab。
- **导入导出**：单分子或全库 JSON 导出，JSON merge/append 导入，CSV 批量建分子。
- **变更日志**：所有写操作留痕，可按分子查看。

---

## 六、本体层（v2 · 对照 Palantir Foundry Ontology）

- **语义层**：对象类型（分子为根对象）、属性类型（`property_defs`）、链接类型（8 种分子关系）由 `/api/ontology` 统一输出，前端「数据 → 本体 Schema / 动作」可视化浏览。
- **动力学层（Action Types）**：所有受控写操作（创建分子 / 挂载属性 / 登记实验 / 建立关系 / 归档 / 计算并挂载描述符）通过 `/api/actions/<id>/execute` 执行——声明式参数校验（错误返回 422 及原因）→ 事务执行 → 审计留痕，供 UI 与 Agent 共用同一套操作契约。
- **Functions**：SMILES 校验与规范化、RDKit 描述符计算、二维结构图；RDKit 为可选依赖，未安装时接口返回结构化降级信息，其余功能不受影响。
- **强类型属性**：`data_type`（number/range/bool/date/json/url）在写入时校验——裸 CRUD 给出 `warnings` 软提示，动作层硬校验拒绝非法值。
- **属性历史**：属性每次更新/删除，旧值整体留档到 `property_history`，界面属性行「历史」按钮可回溯。
- **可选鉴权**：设置环境变量 `CHEM_TOKEN` 后，写接口要求 `X-API-Token` 请求头。

## 七、后续可扩展方向

1. **结构可视化**：SMILES → 结构图（接入 RDKit 后端生成 SVG），在根节点卡片展示分子二维结构。
2. **登录与权限**：给 `activity` 增加 actor 字段，按课题组隔离数据；ELN 需要电子签名时再加只读锁定。
3. **属性类型约束**：`data_type` 已预留 number/range/bool/date/json，可在前后端加校验与图表化展示。
4. **全文检索**：数据量上万后把 LIKE 查询换成 SQLite FTS5。
5. **附件管理**：`experiments.attachment` 目前是路径，可加上传接口与 `/files/<name>` 下载路由。
6. **变更历史**：给 `properties` 增加 `version`、`valid_from`、`is_current` 字段，即可在不覆盖旧值的前提下保留属性值的全部历史版本。

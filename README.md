# 化学本体平台 · 有机反应条件检索与对比

本项目把化学对象、属性、关系、业务操作和证据组织在同一套可执行的语义模型上，首期服务于**有机反应条件检索与对比**。

研究员可以检索已有反应案例，查看温度、时间、参与物和测量方法，判断哪些结果能比较，保存带依据的比较结果，并沿关系展开案例、测量、来源和执行记录。维护者可以接入结构化数据与文献，补充定义，记录审核决定。

当前版本保留原有分子、属性、实验记录、图谱和导入导出功能，同时增加语义工作台。**分子是具有化学结构身份的对象；反应案例、样品、测量和文献各有独立定义，不要求继承分子。**

本文详细解释领导提出的 16 条意见：要解决什么、在项目里如何实现、形成什么功能、怎样验收，以及还缺什么。内容以现有代码为准。当前交付是带真实公开数据的首版业务闭环，尚未完成企业权限、化学专家验收及预测模型评测。

## 阅读导航

- [快速开始与配置](#快速开始与配置)
- [产品功能与操作路径](#产品功能与操作路径)
- [整体架构与核心数据模型](#整体架构与核心数据模型)
- [16 条意见的详细实现](#16-条意见的详细实现)
- [公开数据与数据建设方案](#公开数据与数据建设方案)
- [接口与调用示例](#接口与调用示例)
- [项目目录](#项目目录)
- [验证与验收](#验证与验收)
- [迁移备份与当前边界](#迁移备份与当前边界)

## 快速开始与配置

### 1. 使用指定 conda 环境

以下命令在项目根目录执行，使用已存在的 `chem-ontology` 环境。首次准备环境或依赖不完整时，安装项目依赖。

```bash
conda activate chem-ontology
python -m pip install -r requirements.txt
```

技术栈：后端 Flask + SQLite + JSON Schema + RDKit；前端 Vue 3 + TypeScript + Ant Design Vue；PDF 文本提取使用 pdfplumber，文献检索使用 SQLite FTS5。底物结构检索需要 RDKit；文献检索需要当前 SQLite 构建支持 FTS5/trigram。

### 2. 初始化独立的反应试点项目

```bash
python scripts/setup_reaction_pilot.py
```

脚本创建 `reaction-pilot` 项目并导入仓库中的 ORD 暂存数据，首次导入共 1,058 条案例。再次运行按来源版本与记录 ID 跳过已有案例，不重复导入，也不要求清空原分子项目。

`seed.py` 是旧分子模块的演示数据脚本，会重置目标项目中的部分演示数据；不要为了启动反应工作台在已有业务库上运行它。

### 3. 构建前端并启动

```bash
cd frontend
npm ci
npm run build
cd ..
python app.py
```

浏览器打开：<http://127.0.0.1:5000/app/p/reaction-pilot/research>。

前端构建输出到 `backend/static_vue/`，后端统一托管 `/app/` 页面。默认监听 `127.0.0.1:5000`。需要使用 Waitress 时运行 `python wsgi.py`；这不代表已经完成企业部署及访问控制配置。

### 4. 可选的 DeepSeek 配置

结构化检索、RDKit 计算、可比性判断、比较保存均可以在没有模型的情况下使用。聊天工具调用和可选的文献生成解释需要模型配置。

本地 `.env` 示例如下。已有 `.env` 时只编辑需要的字段，勿直接用示例覆盖现有配置。

```dotenv
LLM_API_KEY=在本地填写你的Key
LLM_BASE_URL=https://api.deepseek.com
LLM_MODEL=deepseek-flash
LLM_THINKING=enabled
LLM_REASONING_EFFORT=high
LLM_TIMEOUT=120
LLM_MAX_TOKENS=8192
```

这些值是本轮已验证的接入配置，模型名及参数应以实际账户可用配置为准。Key 也可通过 `DEEPSEEK_API_KEY` 提供；旧的 `DASHSCOPE_API_KEY` 兼容路径仍保留。`.env.example` 不包含真实 Key，`.env` 被 Git 忽略。替换 Key 或环境配置后重启后端。

| 配置 | 作用 |
|---|---|
| `CHEM_DATA_DIR` | 数据根目录，默认 `data/`；隔离测试、备份验证时可指向新目录 |
| `HOST` / `PORT` | 监听地址与端口，当前默认 `127.0.0.1` / `5000` |
| `CHEM_TOKEN` | 可选写接口 Token；请求通过 `X-API-Token` 传入，MCP 也校验该 Token |
| `LLM_API_KEY` / `DEEPSEEK_API_KEY` | 本地模型凭据；不写入 README、示例请求或版本库 |
| `LLM_BASE_URL` / `LLM_MODEL` | 模型服务地址与模型名 |
| `LLM_THINKING` / `LLM_REASONING_EFFORT` | 推理相关配置，需模型服务支持 |

`CHEM_TOKEN` 在后端内部读入变量 `WRITE_TOKEN`；需要配置的环境变量名是 **CHEM_TOKEN**。它是可选的共享写令牌，不是账号、角色或读权限系统。启用后，通过程序调用时传 `X-API-Token`；前端请求层读取当前会话的 `chem_token`，目前没有专门的登录页面。

## 产品功能与操作路径

| 页面区域 | 可以完成的任务 |
|---|---|
| 检索与比较 | 按家族、温度上限、时间上限、最低收率、审核状态及底物 SMILES 检索；选 2–20 个案例比较 |
| 已保存比较 | 打开持久化结果、查看过期状态、展开关联案例、问题与执行记录 |
| 文献与证据 | 上传 PDF/文本、检索原文片段、查看页码和文件、可选生成带引用的解释 |
| 数据来源 | 查看数据集名称、固定版本、许可与公开来源 |

推荐第一次体验按以下顺序操作：

1. 打开「数据来源」，确认记录来自哪个数据集和版本。
2. 在「检索与比较」搜索 `C-N coupling`，或输入实际底物的 SMILES。
3. 查看测量口径，选择至少两个案例，点击比较。
4. 阅读可比性、差异与限制，查看参与物结构、用量和来源依据。
5. 保存比较，在「已保存比较」展开 `compares_case`、`answers_query`、`generated_by` 等关系。
6. 核对案例后记录审核决定，再打开旧比较查看是否已过期。
7. 上传可使用的论文或 SI，检索原文并查看原文件；需要解释时再调用模型。

公开案例默认待审核。页面中的历史收率、结构相似度和比较状态各有不同含义，均不等于推荐条件的成功概率。

## 整体架构与核心数据模型

```mermaid
flowchart TB
    UI[Vue 研究工作台] --> REST[REST API]
    AG[Agent 工具调用] --> SVC[共享领域服务]
    MCP[MCP 只读适配] --> SVC
    ELN[外部实验完成事件] --> REST
    REST --> SVC
    DEF[对象 / 关系 / 属性 / Action / Function / Skill 定义] --> SVC
    SVC --> INST[案例 / 测量 / 证据 / 比较 / 执行实例]
    RAW[公开数据与原始文档] --> ADAPTER[ORD 与文档适配器]
    ADAPTER --> SVC
```

目前是同一应用内的逻辑分层。外部实验系统已有事件入口契约，尚未接入某一家真实 ELN/LIMS。

### 核心对象

| 对象类型 | 含义 | 与相近概念的区别 |
|---|---|---|
| `molecule` | 化学结构身份 | 不等同于一个实际样品或批次 |
| `sample` | 具有批次身份的物理样品 | 纯度、批号等通常属于样品及其测量情境 |
| `reaction_case` | 某来源中一次具体实验或观测 | 不是把相同底物/产物的所有实验合并为一条变换 |
| `measurement` | 特定主体的测量值与口径 | YIELD、AREA、IDENTITY 分开保留 |
| `evidence` | 源记录、原文摘录或其他证据定位 | 有来源引用不等于完成原文核验 |
| `document` | 原始文献或补充材料 | 保存文件指纹、来源和页数，摘录单独关联 |
| `query` | 业务问题与检索约束 | 保存比较时的问题背景；并非每次临时搜索都会落库 |
| `comparison` | 对明确案例集合的比较产物 | 保存输入快照、限制和版本，不作为实验事实替代物 |
| `review` | 对特定对象版本的审核决定 | 记录谁审核、审核什么、理由是什么 |
| `action_run` | 一次业务动作的执行记录 | 执行成功不代表对应化学结论已经正确 |

### 核心表

| 表 | 职责 |
|---|---|
| `object_type_defs` / `link_type_defs` | 对象与关系定义 |
| `property_defs` | 属性字典，含类型、单位与语义信息 |
| `action_type_defs` / `function_defs` | 可执行能力及输入输出契约 |
| `ontology_releases` | 本体发布快照和摘要 |
| `semantic_objects` / `semantic_history` | 通用实例与支持更新的实例历史 |
| `source_datasets` | 数据集版本、许可和 manifest |
| `reaction_cases` | 反应案例的检索投影，关联正式实例及证据 |
| `links` | 带端点类型的统一关系，旧 `relations` 兼容表仍保留 |
| `action_runs` / `semantic_events` | 动作幂等结果和事件回传记录 |
| `document_chunks` / `document_search` | 带页码的文献片段及全文索引 |
| `molecules` / `properties` / `experiments` 等 | 原有分子业务模块及兼容数据 |

## 16 条意见的详细实现

以下 16 节保持领导意见的原始编号。每节说明业务含义、实现流程、实际效果和验收边界。

### 1. action 和 function 的抽象

**意见含义：**区分「读/算一个结果」与「改变系统状态」，让 UI、Agent 和外部系统使用同一份能力定义。

**具体实现：**

- Function 用于查询与计算，新增 `search-reaction-cases`、`compare-reaction-cases`、`search-evidence`。Function 的 SQL handler 限定只读 SELECT，HTTP handler 限定 GET/HEAD。
- Action 用于有状态操作，新增 `save-comparison`、`review-semantic-object`，保留分子、属性、实验等已有动作。
- 统一从声明生成输入 JSON Schema；执行时检查输入、前置条件与输出。Action 执行失败回滚数据库中的业务写入。
- 修复自定义 Function 取执行器时忽略 handler 别名的问题。

**处理流程与业务例子：**

`compare-reaction-cases` 接收案例 ID，返回比较结果，不保存业务比较对象；`save-comparison` 则把比较变成系统中的正式对象。前者适合反复预览，后者表示用户决定保留此次分析。

执行链为：读取能力定义 → 生成输入 Schema → 校验参数 → 检查前置条件 → 调用 handler → 校验输出 → 必要时映射结果对象 → 保存执行记录 → 提交事务。页面调用、Agent 调用共用执行核心；不能因为 Agent 发起请求就绕过校验。

这种区分让产品可以清楚表达「查看」与「提交」：研究员只是想看两个条件的差异时不必制造保存记录；需要复用与追溯时再执行 Action。

**代码：**[backend/ontology/contracts.py](backend/ontology/contracts.py)、[backend/ontology/semantic_defs.py](backend/ontology/semantic_defs.py)、[backend/agent/action_handlers.py](backend/agent/action_handlers.py)、[backend/routes/legacy_ontology.py](backend/routes/legacy_ontology.py)。

**验收：**通过管理 API 定义一个已有 builtin 的 Function 别名可以执行；Function 声明写 SQL 被拒绝；输出不符合契约的 Action 不留下业务对象。

**边界：**这里的读写约束是本平台执行契约；不能证明任意外部 GET 服务绝无副作用。外部 HTTP Action 已产生的副作用也不能靠本地 SQLite 回滚撤销。

### 2. 本体实现、本体数据、本体平台分离

**意见含义：**化学概念如何定义、具体反应记录是什么、平台如何存储和展示，应该能分别维护。

**具体实现：**

- 定义层：[semantic_defs.py](backend/ontology/semantic_defs.py) 保存化学对象、关系、动作、函数及 Skill 的版本化声明。
- 实例层：`semantic_objects` 保存对象，`reaction_cases` 保存用于检索的投影，`links` 保存显式语义关系。
- 来源层：`research/ord_pilot/` 保存 Raw/解码/Staging 文件；`source_datasets` 保存来源、许可、固定 revision 和 manifest。
- 平台层：领域服务在 `backend/domain/`，REST、MCP、Agent 和 Vue 页面通过服务使用它们。
- 增加不可覆盖的本体发布快照 `ontology_releases`。旧库以增量迁移扩展，非空旧库迁移前生成备份，保留原对象 ID。

**分离后各层维护什么：**

| 层次 | 示例 | 变化方式 |
|---|---|---|
| 定义层 | measurement 的含义、kind 的枚举、比较的输出契约 | 修改定义并生成新的发布快照 |
| 实例层 | 某次 C–N 偶联的条件、某个 0% 测量 | 按源记录导入，纠错时追加记录或更新允许修改的实例 |
| 来源层 | 某 revision 的 ORD parquet、某份 SI PDF | 保存原件、来源、文件指纹和许可 |
| 平台层 | Flask 路由、Vue 表格、MCP 适配 | 改善交互或接入方式，复用领域服务 |

例如新增一个自定义 assay 对象，不需要把它伪装成分子属性或另写一套表格页面；可以先定义其 Schema，再通过通用实例服务创建对象。反过来，导入一批新案例也不应改变「AREA 不等于 YIELD」这样的语义边界。

**代码：**[backend/schema/semantic.sql](backend/schema/semantic.sql)、[backend/core/migrate_kb.py](backend/core/migrate_kb.py)、[backend/ontology/loader.py](backend/ontology/loader.py)、[backend/domain/snapshots.py](backend/domain/snapshots.py)。

**验收：**导出完整项目快照并恢复到空项目后，案例 ID、比较和链接仍然存在；旧数据库迁移测试保留旧 ID；同一发布版本不允许覆盖成另一份定义。

**边界：**目前是逻辑及生命周期分离，定义和实例仍可放在同一项目 SQLite 中；没有为此提前拆成多个数据库或微服务。

### 3. 怎么获得数据才最重要

**意见含义：**先解决数据来源、质量和持续进入方式，否则本体只有空结构。

**具体实现：**

- 从 ORD 官方指定的 Hugging Face 镜像下载真实数据；固定 revision `46980f8cb68aa43ed9707edec319d4eac5a2bfed`。
- 原始 parquet、SHA-256、上游引用、CC-BY-SA-4.0 许可、解码结果、暂存案例和剖析报告一起保留。
- 新增 ORD 适配器，导入 1,058 条案例，按「数据集版本 + 源记录 ID」幂等导入；重复运行不会重复生成案例。
- 保留角色、用量、全部测量、分析方法、目标产物标记、原始单位与 JSON pointer。按保守规则选取可展示的目标测量，不确定就保留 unknown。
- 导入后默认 `unreviewed`，公开记录引用不等于原文已经核验。

**实际数据进入系统的过程：**

1. 下载固定 revision 的完整 parquet，检查格式、文件大小和 SHA-256。
2. 用 ORD schema 解码，保留源记录；从中生成面向案例的 Staging 数据。
3. 导入前核对原始文件哈希，依据数据集版本及源 ID 去重。
4. 创建 reaction_case、evidence、measurement 和相应链接，再建立用于筛选的投影。
5. 记录仍缺少的原文核验信息，默认进入待审核状态。

反应记录的身份来自来源记录，不能只用底物/产物哈希去重，否则不同温度、不同催化剂的实验可能被误合并。导入为事务操作，异常时回滚本次写入。该流程已经解决首期「没有数据可演示」的问题，但持续建设仍需要内部实验记录和人工核验。

**代码和数据：**`research/download_ord_pilot.py`、`research/inspect_ord_pilot.py`、`research/ord_pilot/PILOT_NOTES.md`、[backend/domain/reaction_workspace.py](backend/domain/reaction_workspace.py)、`scripts/setup_reaction_pilot.py`。

**验收：**首次导入 1,058 条，第二次跳过 1,058 条；原始文件哈希不匹配则拒绝；零值、AREA 和 AMBIENT 边界有集成测试。

**边界：**这 4 组是工程验证小样本，有体积选择偏差，不能代表全部有机反应。尚未批量获得原文/SI，也未完成专家标注。曾尝试下载一篇 RSC 原文，但服务返回 403，该文件未冒充成已接入数据。

### 4. 做中间层，支持业务系统主动响应，也可以做 MCP

**意见含义：**业务系统不必都通过聊天操作；可以主动提交事件，也可以由 Agent 调用标准工具。

**具体实现：**

- 共享领域服务支撑网页、REST 与 Agent，减少每个入口各写一套语义逻辑。
- `/api/events` 接收 `ExperimentCompleted` 事件，验证案例和证据引用，创建测量及关系，更新案例版本并回到待审核状态。
- 事件 ID 幂等；同 ID 同载荷返回已有结果，同 ID 不同载荷拒绝。
- `/mcp` 提供最小无状态 HTTP JSON-RPC 适配：initialize、ping、tools/list、tools/call；从同一 Function 定义生成工具契约。
- MCP 当前只暴露读取/计算 Function。配置环境变量 `CHEM_TOKEN` 后要求 `X-API-Token`；外部修改走 Action/事件 API。

**主动回传与被动调用的区别：**

- 主动回传：外部系统在实验结束后提交 ExperimentCompleted，平台把新测量挂到已有案例，记录事件 ID，并使依赖旧版本的比较过期。
- 被动调用：Agent 或其他客户端通过 MCP 请求检索工具，平台返回结构化结果及限制。

两种方式都调用共享领域能力，不要求业务系统把自己的整个数据库迁入平台。外部回传必须给出有效 case_id 和 evidence_id；若是全新的案例，需要先通过适配器建立案例与证据，事件接口不会凭一个名字自动造出完整反应事实。

目前同步处理一次 HTTP 事件；幂等用于防止重发制造重复测量，并不等同于已有消息队列和跨系统事务保障。

**代码：**[backend/routes/research_workspace.py](backend/routes/research_workspace.py)、[backend/routes/mcp_adapter.py](backend/routes/mcp_adapter.py)。

**验收：**事件重放不重复插入测量，冲突载荷拒绝；MCP 列出的工具具有输入/输出 Schema，工具调用复用相同领域函数。

**边界：**没有接入某家实际 ELN/LIMS；没有消息队列、outbox、Webhook 投递重试、MCP 会话/订阅和服务端主动请求。需要具体业务系统后再做适配和联调。

### 5. schema 需要语义描述：别名、同义词、精准边界

**意见含义：**字段能存什么只是结构；还要说清概念是什么、怎样区别相近概念。

**具体实现：**

- 为对象/关系/动作/函数增加 `semantic_json`，支持 definition、aliases、boundary、examples、counterexamples、版本、输入输出 Schema 等。
- 补充 reaction_case、measurement、evidence 等定义，明确源记录与已核验原文的区别。
- 区分 YIELD、AREA、IDENTITY 和未知测量，保留分析方法。AREA 不进入收率筛选，也不能作为收率排名。
- 将 C-N/C–N coupling、C-N 偶联等常见家族别名归一；未知温度不静默补值。
- 本体管理页可以查看和编辑语义 JSON；服务端校验 Schema、别名类型和读写类别，拒绝冒充 handler 等保留字段。

**语义描述具体解决什么歧义：**

以「收率」为例，仅声明 number 不够：还要知道测的是哪个产物、数值单位是否为 %、分析方法是什么、是分离收率还是其他口径。平台保留源分析方法，只有明确标为 YIELD 的主测量才能满足最低收率筛选。

对「室温」，平台保留 AMBIENT；用于数值检索的 temperature_c 为空，因此它不会自动命中「温度不超过 25°C」。对 C-N、C–N 和部分常用名称，使用已写明的家族别名归一规则。

definition 解释概念，aliases 负责常见叫法，boundary 说明边界，examples/counterexamples 可以进一步补充正反例；这些字段是可维护的语义说明，不是已经构建完成的全化学术语库。

**代码：**[semantic_defs.py](backend/ontology/semantic_defs.py)、[backend/routes/admin_validation.py](backend/routes/admin_validation.py)、[frontend/src/views/OntologyAdminView.vue](frontend/src/views/OntologyAdminView.vue)。

**验收：**不同 C-N 写法召回相同家族；AREA 无法满足 `yield_min=0`；非法 JSON Schema、错误 effect 和对象继承环会被拒绝。

**边界：**尚未建立完整化学同义词词库，也没有自动完成 ChEBI/RXNO 的实体对齐；不把拼写归一宣称为通用语义消歧。

### 6. 确认语义很重要，如何做

**意见含义：**系统解释正确与否，需要可记录、可追溯的确认过程。

**具体实现：**

- 增加 review 对象和 `review_of` 关系，记录对象、对象版本、审核者、通过/拒绝与理由。
- 页面可对案例审核；审核必须针对当前 revision，旧版本审核请求会被拒绝。
- 更新审核或追加测量会推动案例版本变化；旧比较能被标记过期。
- 案例审核通过不会自动把来源证据升级为「原文已核验」。

**审核的实际操作与状态变化：**

研究员先打开案例及其测量/证据，核对结构、角色、用量、温度、时间和结果口径，再提交通过或拒绝及理由。请求必须携带看到的 object_revision，防止审核期间对象已变化而仍确认旧内容。

审核决定自身保存为 review，并链接到被审核对象；反应案例的审核状态随决定更新，revision 递增。若后续收到新的实验测量，案例回到待审核状态。

「案例已审核」与「原文已核验」是不同状态：仅检查 ORD 源记录不能声称看过论文的原始表格。当前系统提供记录机制，审核工作与审核标准仍需团队指定负责人落实。

**代码：**`review_object()`、`/api/reviews`、[ResearchWorkspaceView.vue](frontend/src/views/ResearchWorkspaceView.vue)。

**验收：**审核版本 1 后，重放版本 1 的审核请求被拒绝；依赖该案例的已保存比较返回 `stale=true`。

**边界：**审核者目前是记录字段，没有企业身份、双人复核或角色授权体系；也没有由算法代替化学专家确认。

### 7. 不断描述该特性的属性

**意见含义：**概念的属性要能持续完善，并保留类型、单位、来源和修改过程。

**具体实现：**

- 保留原属性字典，增强单条/批量属性与 Action 写入时的类型、单位和有限数检查。
- 自定义对象可由 JSON Schema 和 props 定义约束属性；通用实例接口支持创建、读取及按 revision 更新。
- 修改实例保存 `semantic_history`，并拒绝覆盖不可变的源记录、比较、证据和执行产物。导入的原始测量需通过追加记录纠错。
- 保留原始用量和单位，归一温度/时间用于检索；分子式作为文本，数值描述符作为数字。

**如何持续增加属性而不破坏已有对象：**

对自定义对象，可以在语义 Schema 中增加可选字段，先允许新旧实例并存；若新增必填字段，应先处理历史数据再收紧约束。当前没有自动的历史实例回填或定义兼容性迁移器，维护者需要评估修改影响。

实例更新通过 revision 检查防止覆盖别人的修改，并将旧 payload 存入 semantic_history。原始导入测量不直接覆盖，修正应增加新测量或新来源版本。

例如计算分子式时存文本、计算 LogP 时存数字并保留 RDKit 来源；样品纯度则应记录在哪个样品与方法情境下测得，不能当成该化学结构永远不变的值。

**代码：**[backend/domain/semantic.py](backend/domain/semantic.py)、[backend/routes/properties.py](backend/routes/properties.py)、[backend/ontology/validate.py](backend/ontology/validate.py)。

**验收：**非法数字/NaN、与字典冲突的类型或单位被拒绝；更新自定义对象生成历史版本，旧 revision 无法覆盖新版本。

**边界：**仍不是覆盖全部旧导入路径的完整单位量纲系统；复杂程序升温、浓度/当量互算等保留原始表达，未无依据换算。

### 8. 元定义问题：抽象

**意见含义：**先定义「对象、关系、属性、能力」这些通用规则，再在其上定义化学概念和具体数据。

**具体实现：**

- 元层继续使用 ObjectType、LinkType、PropertyDef、ActionType、Function。
- 化学层新增反应案例、测量、证据、比较、问题、样品、文档、审核、执行记录等类型；实例由这些定义约束。
- 不再把「属性/实验/标签挂在分子下」当成「它们都是分子的子类」，关联和组合用链接表示。
- 自定义对象默认存到通用实例表，不需要为每个新类型手写建表及 CRUD。
- 关系校验端点类型和对象存在性，拒绝未知关系、自环及悬空引用；被实例或关系引用的自定义对象类型不允许直接删除。

**三层抽象在项目中的对应：**

| 层次 | 例子 | 负责回答的问题 |
|---|---|---|
| 元定义 | ObjectType、LinkType、ActionType | 什么算对象、关系和动作，定义有哪些字段 |
| 化学定义 | reaction_case、measurement、supported_by | 化学领域里有哪些概念，它们如何关联 |
| 业务实例 | 某一来源实验及其 YIELD 测量 | 具体发生了什么，证据在哪里 |

「实验记录挂在分子页面上」是产品展示关系，并不证明 experiment 是 molecule 的子类。本轮移除这类不恰当的父类型表达，让关联由 LinkType 表示。新增类型时仍需确定定义、适用范围和属性约束，不能只创建一个名称就认为本体设计完成。

**代码：**[semantic_defs.py](backend/ontology/semantic_defs.py)、[semantic.py](backend/domain/semantic.py)、[ontology_admin.py](backend/routes/ontology_admin.py)、[migrate_kb.py](backend/core/migrate_kb.py)。

**验收：**通过管理 API 新增一个带数值 score 属性的 assay 类型，创建及更新实例；错误实例不入库；类型被引用时不能删除。

**边界：**这是可执行的应用元模型，不是已经实现 RDF/OWL、描述逻辑分类和全部上层本体公理。类型的化学含义仍需治理。

### 9. 必须有功能，应用长在元本体上

**意见含义：**先有研究员能完成的任务，再验证本体是否支撑它。

**具体实现：**

- 增加实际业务工作台，检索、条件过滤、结构缩略图、试剂/用量展示、多案例比较、保存结果、关系展开、审核及数据来源展示形成闭环。
- 支持底物 Morgan/Tanimoto 相似度召回，显示匹配依据；无需大模型也能查询和比较。
- 页面通过同一 Function/Action 领域服务使用元定义和实例，不另造一套脱离本体的结果结构。
- 修复动作运行器分子选择依赖手填 ID 的问题，支持按名称搜索；补充整数列表、JSON 参数输入。

**研究员实际拿到的功能：**

工作台按任务组织：先找案例，再看条件差异、测量口径和依据，最后决定是否保存。比较表显示组分角色、结构缩略图、名称或分子式、用量；长 SMILES 收在可展开标识中，避免只展示难读的原始 JSON。

这一轮让「定义」真正控制可用功能：comparison 的结构来自本体定义，保存走 Action，证据浏览走统一链接，审核回到对象版本。聊天只是入口之一，检索与比较的基础业务流程可以不用模型完成。

首期解决的是查找与审阅历史条件，尚未达到自动设计实验、证明最优条件或替代研究员决策的程度。

**代码：**[frontend/src/views/ResearchWorkspaceView.vue](frontend/src/views/ResearchWorkspaceView.vue)、[ActionRunner.vue](frontend/src/components/ActionRunner.vue)、前端路由及 Dashboard 菜单。

**验收：**打开试点工作台能看到 1,058 条记录，选择两条案例获得比较表、限制和保存入口；保存后可在「已保存比较」打开。

**边界：**结构分数是底物相似度，尚未做原子映射/反应中心相似度，不代表条件适用性或成功概率。

### 10. 数据组织呈现：通过同一个 link 定义指过去、展开

**意见含义：**关系有统一含义，页面沿关系看对象，不只堆平面表格。

**具体实现：**

- 统一使用有类型的 `links`：`supported_by`、`has_measurement`、`compares_case`、`answers_query`、`generated_by`、`review_of`、`excerpt_of` 等。
- 通用 `/api/semantic/objects/<id>/links` 返回双向关系、端点引用和对象，可分页展开。
- 工作台对象抽屉沿同一接口展开案例 → 测量/证据，比较 → 案例/问题/执行，文献摘录 → 文档；文档可打开原文件。
- 修复旧关系接口与新 links 数据源不一致、导出遗漏链接及删除分子遗留链接的问题。

**统一 LinkType 带来的浏览方式：**

```text
comparison ──compares_case──> reaction_case ──has_measurement──> measurement
     │                              └──supported_by──> evidence
     ├──answers_query──> query
     └──generated_by──> action_run

document_excerpt evidence ──excerpt_of──> document
```

关系实例记录 from_kind/from_id、to_kind/to_id 和 link_type_id。创建时校验定义与端点，查询时可从任一端展开，页面不需要为每一种对象手写另一套关联逻辑。不同类型的旧表 ID 可以重合，因此对象引用不能只携带数字而丢掉类型；跨项目还必须带项目上下文。

上面的源记录证据和文献摘录是两条可用路径，平台尚未自动将已上传论文绑定到 ORD 某一字段作为已验证依据。

**验收：**从已保存比较展开 `compares_case`，再展开 `supported_by` 能到源记录；链接端点必须存在且符合关系定义。

**边界：**本次主要交付表格与关系抽屉；旧图谱页面没有整体重写成适合数万节点的图探索产品。

### 11. 问题描述怎么和专项推理结合

**意见含义：**将自然语言或业务问题变成明确约束，交给适合的计算/规则，而不是让模型凭空给条件。

**具体实现：**

- query 对象保存比较问题与约束，`answers_query` 将问题与结果相连。
- 明确分工：SQL 做家族、温度、时间、收率过滤；RDKit 做结构计算；确定性规则判断测量口径、目标、家族、条件缺失和混杂因素；大模型负责工具选择及带证据解释。
- 比较返回 comparable / partially_comparable / not_comparable、原因、限制及 evidence_ids。
- 对跨数据集、目标产物不同、未审核、未知温度、AREA/未知结果、追加测量等显式提示。

**一个问题如何被拆解：**

例如「找 C–N 偶联中温度不超过 80°C 的历史案例并比较」：先把家族和温度上限传给检索服务；如果用户给出结构，再用 RDKit 对反应物做底物相似度排序；拿到候选后，比较服务检查目标产物、YIELD/AREA、方法、数据集、用量差异和审核状态。

当用户保存时，query 记录问题和约束，comparison 记录这次选择与分析。query 是明确数据，不意味着平台已经能无误地把任意自然语言自动转换成全部约束；复杂歧义仍需澄清。

模型适合选择工具与解释已有结果，数值过滤与口径规则由代码完成。即使两条收率不同，只要底物或试剂体系也不同，就要提示混杂因素，不能直接写成某个催化剂导致收率提高。

**验收：**AREA 案例不能进入收率排名，跨家族比较标为不可比；无文献依据时拒绝补写实验事实。

**边界：**这是检索和规则推理层；没有训练收率预测模型、机理推演或因果优化器。尚无独立专家金标准，不能给出模型准确率或节省实验数的承诺。

### 12. action、skill 是声明式：什么时候调用、显性模式

**意见含义：**能力的用途、参数、触发条件和步骤要明确写出来，不能只藏在 prompt 或实现函数里。

**具体实现：**

- Action 声明含参数、执行器、读写类型、输入输出 Schema、前置条件、结果映射与用途等。
- 前置条件支持 `object_exists`、`field_equals`；不符合则在业务执行前拒绝。
- Skill `reaction-condition-comparison` 显式声明适用场景、步骤及约束；可通过 `/api/skills` 查看，固定业务执行入口提供检索 → 选择 → 比较 → 可选保存流程。
- Agent 从元定义生成工具，使用相同执行核心；DeepSeek 推理工具调用所需的 reasoning_content 仅在调用链内部传递。

**声明包含哪些可执行信息：**

| 声明字段 | 用途 | 当前执行程度 |
|---|---|---|
| params / input_schema | 输入名称、类型和约束 | 执行前验证 |
| handler | builtin、SQL 或 HTTP 的执行体 | 由共享执行器分发 |
| preconditions | 对象存在、字段值等前置条件 | 支持两类确定性规则 |
| output_schema | 成功输出结构 | 执行后、提交前验证 |
| result_mapping | 结果如何生成正式对象 | 支持 input/output/literal 映射 |
| when_to_use / steps / guardrails | 适用场景、步骤和限制 | Skill 显式描述，专用执行入口落实固定流程 |

声明式的价值是让调用者在执行前能知道用途和契约。当前 Skill 的步骤不是通用 DAG 解释器动态执行；新增任意复杂流程仍需实现执行逻辑。这样既把规则显式化，也不夸大成通用自动规划平台。

**代码：**[semantic_defs.py](backend/ontology/semantic_defs.py)、[semantic.py](backend/domain/semantic.py)、[backend/agent/tools.py](backend/agent/tools.py)、[workflow.py](backend/agent/workflow.py)。

**验收：**分子状态不满足 field_equals 的动作拒绝执行，满足后执行；Skill 无 case_ids 时返回候选与下一步，有 case_ids 时比较或保存。

**边界：**Skill 当前是版本化声明加专用流程执行器，尚未实现任意声明式 DAG、定时调度或通用规划引擎；`when_to_use` 是显式描述，不是已完成形式化证明的触发逻辑。

### 13. action 执行结果回环到本体

**意见含义：**执行结果不能只是一次接口响应，要成为以后可查、可引用、可审核的数据。

**具体实现：**

- 成功 Action 建立 action_run 对象，记录输入、输出、动作定义快照及摘要、本体发布标识；数据库结果与业务写入在同一事务中。
- 保存比较创建 comparison、query、action_run，以及 compares_case / answers_query / generated_by 链接。
- 通用 `result_mapping` 可从 input、output 或常量映射到指定对象类型，验证后创建对象并关联生成执行。
- 旧 Action API 对执行失败记录独立的失败执行信息；失败业务数据回滚。

**保存比较时的完整回环：**

```text
Action 输入案例 ID 与 query
  → 校验并计算比较
  → 创建 comparison 与 query
  → 建立 compares_case、answers_query
  → 保存 action_run（输入、输出、定义快照、摘要）
  → 建立 generated_by
  → 事务提交，返回 comparison_id
```

通用 Action 也可声明 result_mapping，例如把输出中的一个数值映射为自定义 assay 的 score。映射生成的对象同样接受类型约束，并关联生成它的 action_run。result_mapping 生成对象不代表所有动作返回包都会自动增加该对象 ID，调用方仍应遵守各动作自身的输出契约。

输出校验或映射失败时数据库写入回滚；外部 HTTP 执行造成的现实副作用需要业务补偿机制，不能由本地事务保证撤销。

**代码：**`record_run()`、`record_failure()`、`map_result()`、`run_action_core()`、`save_comparison()`。

**验收：**自定义动作将 SQL 返回字段映射为 assay 实例，并可沿 generated_by 追到执行；输出错误时 assay 与业务写入均不保留。

**边界：**失败审计目前主要覆盖已有动作 API 路径，并非所有接口异常都已统一为 action_run；还没有外部执行器版本/镜像的完整供应链追踪。

### 14. 输出也要有定义

**意见含义：**知道返回字段叫什么、类型是什么、代表什么，以及失败是什么形式。

**具体实现：**

- 为内置与新增能力增加 output_schema、error_schema；运行期验证输出再允许业务提交。
- 对 comparison、measurement、evidence、action_run 等输出对象定义 Schema；明确比较状态、依据引用和测量类型。
- REST、Agent、MCP 复用这些定义，避免每个入口各自猜返回结构。

**输出定义与输出对象的区别：**

output_schema 定义一次工具响应必须长什么样；comparison、measurement 等对象 Schema 定义保存到本体实例中的数据必须长什么样。两层校验配合，避免接口看似成功却返回无法描述或无法保存的结构。

比较状态只允许 comparable、partially_comparable、not_comparable；保存比较响应必须给 comparison_id、comparability、evidence_ids。Schema 校验在业务提交前发生，缺少必需字段或字段类型错误会阻止提交。

error_schema 已为能力提供错误形状的声明，但旧路由仍有不同的错误封装；目前不能假定每个失败 HTTP 响应都严格符合同一 error_schema。化学事实是否正确也需要另行评测，不能用 JSON 校验代替。

**验收：**测试用 builtin 故意返回与 output_schema 不符的结果，执行被拒绝并回滚；MCP tools/list 含 outputSchema。

**边界：**结构校验不证明化学结论正确。部分旧能力的输出 Schema 仍偏宽松，后续可逐字段收紧；error_schema 尚未统一所有 Flask 旧错误响应。

### 15. 结果和本体结合起来

**意见含义：**结果要能随事实变化被复核，而不是永久有效的聊天文字。

**具体实现：**

- 比较作为正式 comparison 对象保存，包含当时的案例条件快照、问题、引用、限制与依赖 revision。
- 打开比较时检查输入 revision；案例审核、追加实验结果或相关测量更新后，旧比较返回 stale，提示需要重新比较。
- 比较不覆盖旧事实；追加测量保留原记录口径，并给出重新核对提示。
- 完整项目快照纳入语义对象、关系、比较、执行、来源、文献切片与发布记录，恢复保留 ID。

**为什么保存结果还要保存输入版本：**

今天比较的两个案例均为 revision=1；明天其中一个案例被审核、追加测量或其相关测量更新后，revision 变化。平台再次读取旧 comparison 时检查 input_revisions，发现不一致则返回 stale=true。

旧比较仍保留当时的条件快照，便于理解当时为什么得出该结果；用户需要重新比较才能得到基于新状态的分析。系统不会悄悄改写旧结果，也没有自动重算后替换旧结论。

外部回传的新测量会独立保留，并提示重新核对口径；它不会直接覆盖源记录主测量。当前版本还没有依赖变更通知或后台自动重算任务。

**验收：**先保存比较，再审核其输入案例，旧比较显示过期；恢复完整快照后仍能打开比较并查到输入对象和链接。

**边界：**尚未做依赖图的自动重算/通知；追加测量不自动替换源记录的主测量投影，需要确认口径。快照 JSON 不内嵌文档二进制，原文件目录需一起备份。

### 16. 非结构化数据、文献一起接入，可以做 RAG

**意见含义：**不仅返回表格条件，还应能给出原文依据和上下文。

**具体实现：**

- 接受 PDF 或文本，保存原文件和 SHA-256，按页抽取、切片，创建 document、evidence 及 excerpt_of 链接。
- 支持 PDF ≤10MB/200 页、文本 ≤2MB；扫描 PDF 无可提取文本时明确拒绝，不生成伪证据。
- 用 SQLite FTS5 trigram 做原文检索，短中文词回退 LIKE；返回页码、原文与 evidence_id。
- `/api/research/answer` 先检索再可选调用 DeepSeek；只允许引用本次检索返回的 evidence_id，没有片段时明确说明无依据。
- 页面支持上传、检索、原文片段查看、可选生成解释和打开源文件。

**文献接入到回答的过程：**

1. 上传文本或可提取正文的 PDF，保存原文件和 SHA-256；相同内容去重。
2. 按页提取，使用 2,000 字符窗口、1,600 字符步长切片，保留页码与 offset。
3. 为片段建立 evidence，并通过 excerpt_of 关联 document。
4. 用 FTS5/trigram 检索；无匹配时可回退 LIKE，返回原文及 evidence_id。
5. 可选择只看检索结果，或把最多 8 个片段交给模型生成解释。
6. 验证生成 JSON 和引用 ID：引用只能来自本次片段集合；没有检索结果时直接返回无依据说明。

例如一篇 SI 中写明反应时间与后处理，用户能检索片段并定位原页，而不是只有模型口头给出一个条件。上传文献不会自动使所有 ORD 案例获得原文依据；案例字段与文献的核验关联仍需继续建设。数值条件检索也不会自动从任意 PDF 表格中提取为正式案例。

**代码：**[backend/domain/documents.py](backend/domain/documents.py)、[research_workspace.py](backend/routes/research_workspace.py)、工作台「文献与证据」。

**验收：**中英文片段均能命中；文本/PDF 重复上传去重；双页 PDF 解析返回两页；无依据拒答；引用不在检索结果集合中则拒绝生成结果。

**边界：**当前是关键词检索增强生成，没有向量库、OCR、化学结构图识别、复杂表格解析或 SI 字段自动抽取。没有自动把文献片段绑定为某案例的已验证字段证据；需人工核对。引用 ID 合法不代表引用支持了每一句话，事实支持度尚需独立人工评测。

## 公开数据与数据建设方案

### 已经接入的真实数据

数据来自 [Open Reaction Database 官方仓库](https://github.com/open-reaction-database/ord-data)指定的 [Hugging Face 镜像](https://huggingface.co/datasets/open-reaction-database/ord-data)。固定 revision 为 `46980f8cb68aa43ed9707edec319d4eac5a2bfed`，原始数据文件共 134,303 字节。

| 数据集 | 案例数 | 本轮保留的关键边界 |
|---|---:|---|
| Pd_CN_Coupling_Informer_Library | 264 | LC/LCMS 分析；保留 87 条零 YIELD，不将零值当缺失 |
| Pd-catalyzed Buchwald-Hartwig C-N cross-coupling | 288 | AREA 测量不改名为 YIELD；AMBIENT 不填成 25°C |
| HTE Suzuki coupling dataset | 376 | 保留 140 个目标产物零收率及副产物/剩余底物测量 |
| Minisci dataset from Roche | 130 | 128 条含 YIELD；保留多产物及 WEIGHT 分析类型 |
| 合计 | **1,058** | 案例导入时全部设为待审核 |

上述 4 组按文件体积选择，用于工程验证，有选择偏差。全体记录中有 768 条至少含一个 YIELD 测量，但「至少存在 YIELD 测量」不保证主测量投影一定是唯一且明确的目标产物收率，查询可比较数量应以实际接口返回为准。

源数据许可为 **CC-BY-SA-4.0**，完整许可、引用与改动说明保存在 [数据目录](research/ord_pilot/PILOT_NOTES.md)。公开数据许可不自动覆盖论文全文、外部专利数据库或后续接入的内部数据，应分别记录来源和许可。

### 原始数据到业务数据的文件对应

| 文件 | 内容 |
|---|---|
| `research/ord_pilot/manifest.json` | 固定版本、URL、字节数、SHA-256 |
| `research/ord_pilot/*.parquet` | 下载后未改写的原始文件 |
| `research/ord_pilot/decoded_source_records.jsonl` | 按 ORD schema 解码的源记录 |
| `research/ord_pilot/staging_cases.jsonl` | 保留角色、条件、测量、指针的业务暂存数据 |
| `research/ord_pilot/profile.json` | 字段存在率、测量口径和样本统计 |
| `research/ord_pilot/LICENSE` / `CITATION.cff` | 上游许可与引用 |

正常启动无需重新下载或重新解码。需要复现来源时，可运行下载脚本；需要重新解析时，使用指定版本的 ORD schema。解码脚本固定读取项目中的 `research/ord_pilot/`。

```bash
conda activate chem-ontology
python research/download_ord_pilot.py
python -m pip install --no-deps --target /private/tmp/chem_ord_schema ord-schema==0.9.6
ORD_VENDOR_DIR=/private/tmp/chem_ord_schema python research/inspect_ord_pilot.py
python scripts/setup_reaction_pilot.py
```

### 缺少内部数据时如何继续

| 阶段 | 建设任务 | 验收产物 |
|---|---|---|
| 公开数据冷启动 | 先用当前 4 组跑通检索、比较、来源追踪 | 可重复导入、边界正确的演示库；本轮已具备 |
| 化学人工核验 | 先选一个 C–N 家族，抽 100 条核对结构、角色、条件、测量和原文/SI | 逐字段审核记录与证据定位；后续业务工作 |
| 内部数据试点 | 选一份实际实验 Excel 或一个 ELN/LIMS，映射到案例/测量/证据 | 适配器、映射字典、失败清单和重放验证 |
| 持续更新 | 新来源先暂存和验证，再审核发布；修订保留版本 | 数据批次、审核责任和可恢复快照 |

数据规模不能代替有效性验收。相同温度的一组实验不能用于判断温度效果；公开成功案例的分布也不能直接拿来证明推荐成功率。

## 接口与调用示例

### 项目上下文与返回封装

请求优先通过 `X-Project-Id` 指定项目，也可使用 `?project=reaction-pilot`；都不提供时使用 default。下面的接口是现有实现，不要求先创建聊天会话。

多数 REST API 使用 `ok` / `data` 封装；调用方应检查 HTTP 状态和 `ok`，不要直接假设所有响应都有 `data`。MCP 使用独立的 JSON-RPC 响应格式。设置 `CHEM_TOKEN` 时，对受保护请求加 `X-API-Token`。

### 主要业务接口

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | `/api/ontology` | 读取对象、关系、属性、能力及 Skill 的描述 |
| GET/POST | `/api/ontology/releases` | 查看发布记录 / 创建不可覆盖的定义快照 |
| GET | `/api/reaction-cases/search` | 按条件检索案例，支持分页和底物相似度排序 |
| GET | `/api/reaction-cases/<id>` | 读取案例原始 payload 与版本 |
| POST | `/api/comparisons/preview` | 不保存的比较预览 |
| POST | `/api/comparisons` | 执行保存比较 Action |
| GET/POST | `/api/semantic/objects` | 分页查看通用实例 / 创建允许通用创建的类型实例 |
| GET/PUT | `/api/semantic/objects/<id>` | 查看对象 / 按 revision 更新允许修改的对象 |
| GET | `/api/semantic/objects/<id>/history` | 查看通用实例修改历史 |
| GET | `/api/semantic/objects/<id>/links` | 分页展开双向关系 |
| POST | `/api/reviews` | 对当前对象版本提交审核决定 |
| GET | `/api/source-datasets` | 查看来源、版本和许可 |
| POST | `/api/source-datasets/import-pilot` | 幂等导入仓库中已有的试点数据 |
| GET | `/api/skills` | 读取 Skill 声明 |
| POST | `/api/skills/reaction-condition-comparison/execute` | 执行固定检索/比较/可选保存流程 |
| POST | `/api/events` | 接收 ExperimentCompleted 并追加测量 |
| POST | `/api/documents` | 接入 PDF 的 base64 或文本内容 |
| GET | `/api/evidence/search` | 检索原文片段，返回页码与 evidence_id |
| POST | `/api/research/answer` | 原文检索与可选的生成解释 |
| GET | `/api/documents/<id>/file` | 打开原始文献文件 |
| GET | `/api/structures/depict.svg?smiles=...` | 生成结构缩略图 |
| GET | `/api/actions`、`/api/functions` | 能力目录 |
| POST | `/api/actions/<id>/execute`、`/api/functions/<id>` | 按能力契约执行 |
| POST | `/mcp` | 最小无状态 HTTP JSON-RPC 工具适配 |
| GET | `/api/export` | 导出完整项目快照；不带 molecule_id 时包含语义表 |
| POST | `/api/import` | 恢复完整快照，或兼容旧分子 JSON 导入 |

定义维护入口为 `/api/admin/object-types`、`/api/admin/link-types`、`/api/admin/action-types`、`/api/admin/functions` 及对应的 `/<id>`。内置定义受修改/删除保护；新增定义仍需遵守类型、Schema、执行器与引用校验。

原分子模块继续使用 `/api/molecules`、`/api/properties`、`/api/experiments`、`/api/relations`、`/api/graph`、`/api/search`、`/api/activity` 等接口。不要把这些兼容接口的行为视为全部已改造成新对象模型。

### 示例 1：不依赖模型的条件检索

```bash
curl --get 'http://127.0.0.1:5000/api/reaction-cases/search' \
  -H 'X-Project-Id: reaction-pilot' \
  --data-urlencode 'family=C-N coupling' \
  --data-urlencode 'temperature_max=80' \
  --data-urlencode 'yield_min=0' \
  --data-urlencode 'page_size=5'
```

temperature_max 单位为 °C，time_max 单位为小时，yield_min 单位为 %。未知温度不满足数值上限；AREA 不满足 yield_min。传入 smiles 会对已筛选案例做底物 Morgan/Tanimoto 排序；当前没有自动的相似度最低阈值过滤。

### 示例 2：检索、预览并保存比较

下例从真实返回中取两个 ID，避免把文档中的示意 ID 当成库中实际对象。运行会向 reaction-pilot 保存一条比较；先启动后端。

```python
import os
import requests

base = 'http://127.0.0.1:5000'
session = requests.Session()
session.headers['X-Project-Id'] = 'reaction-pilot'
if os.environ.get('CHEM_TOKEN'):
    session.headers['X-API-Token'] = os.environ['CHEM_TOKEN']

def call(method, path, **kwargs):
    response = session.request(method, base + path, timeout=30, **kwargs)
    response.raise_for_status()
    body = response.json()
    if not body.get('ok'):
        raise RuntimeError(body)
    return body['data']

found = call('GET', '/api/reaction-cases/search', params={
    'family': 'C-N coupling', 'yield_min': 0, 'page_size': 2,
})
case_ids = [item['id'] for item in found['items']]
if len(case_ids) < 2:
    raise RuntimeError('候选不足，请先导入数据或调整条件')

args = {'case_ids': case_ids, 'query': {'family': 'C-N coupling'}}
preview = call('POST', '/api/comparisons/preview', json=args)
print(preview['comparability'], preview['reasons'])

saved = call('POST', '/api/comparisons', json=args)
obj = call('GET', f"/api/semantic/objects/{saved['comparison_id']}")
links = call('GET', f"/api/semantic/objects/{saved['comparison_id']}/links")
print('保存结果:', saved)
print('是否过期:', obj['stale'])
print('关联:', links['items'])
```

如果调用方要防止重复提交，可以在参数中增加自己生成并持久保留的 request_key；同一 key 只能对应同一份输入。没有 request_key 时，多次点击保存可以生成多条比较。

### 示例 3：外部实验结果回传

继续使用上例的 session、call 和 case_ids，先读取有效案例及证据，再提交事件。以下代码会追加一条**演示测量**，正式接入时应替换为真实结果和正确证据。

```python
import uuid

case = call('GET', f'/api/reaction-cases/{case_ids[0]}')
event = {
    'event_id': 'demo-' + str(uuid.uuid4()),
    'event_type': 'ExperimentCompleted',
    'payload': {
        'case_id': case['id'],
        'evidence_id': case['payload']['evidence_id'],
        'kind': 'YIELD',
        'value': 0,
        'unit': '%',
        'label': '演示回传测量，非真实新增实验',
    },
}
first = call('POST', '/api/events', json=event)
replayed = call('POST', '/api/events', json=event)
print(first, replayed)  # 第二次返回 duplicated=true，不重复创建测量
```

零收率是允许的有效数值。案例版本变化后，之前保存的比较可以识别过期；回传值不直接替换原来源中的主测量。

### 示例 4：文献检索与最小 MCP 请求

上传文本无需模型。PDF 使用同一接口，format 为 pdf，content 为文件的 base64 字符串，不是磁盘路径。

```bash
curl 'http://127.0.0.1:5000/api/documents?project=reaction-pilot' \
  -H 'Content-Type: application/json' \
  -d '{"format":"text","name":"接口演示文本","source_ref":"demo:text","content":"This is a document-ingestion demo, not an experimental record."}'

curl --get 'http://127.0.0.1:5000/api/evidence/search' \
  -H 'X-Project-Id: reaction-pilot' \
  --data-urlencode 'q=document-ingestion'

curl 'http://127.0.0.1:5000/mcp?project=reaction-pilot' \
  -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}'
```

上述 curl 示例适用于未配置 CHEM_TOKEN 的本地环境；启用后，对受保护请求补上 X-API-Token 请求头。MCP 支持 initialize、ping、tools/list、tools/call，当前服务声明协议版本为 2025-06-18；不同客户端的完整兼容性仍需实测，不能按完整会话型 MCP 服务假设其行为。

## 项目目录

```text
chem-ontology/
├── README.md                         # 本说明，含 16 条设计与实现
├── app.py / wsgi.py                   # 开发与 Waitress 入口
├── ontology.py                       # 兼容的本体导出入口
├── backend/
│   ├── core/                         # 配置、项目注册、连接、初始化与迁移
│   ├── ontology/
│   │   ├── semantic_defs.py          # 新增对象、关系、能力和 Skill 声明
│   │   ├── contracts.py              # 共用输入 Schema 生成
│   │   ├── loader.py                 # 读取定义、构建本体描述
│   │   └── validate.py               # 基础属性/参数校验
│   ├── domain/
│   │   ├── semantic.py               # 实例、关系、版本、执行与映射
│   │   ├── reaction_workspace.py     # ORD 适配、检索、比较、审核
│   │   ├── documents.py              # 文档、片段与全文检索
│   │   └── snapshots.py              # 完整快照导出恢复
│   ├── agent/                        # 模型接入、工具、执行器、Agent 工作流
│   ├── routes/                       # 新旧 REST、管理与 MCP 适配
│   ├── importers/                    # 原有导入器与行事务修复
│   ├── schema/                       # base.sql / meta.sql / semantic.sql
│   └── static_vue/                   # 前端构建产物
├── frontend/src/
│   ├── views/ResearchWorkspaceView.vue # 研究员工作台
│   ├── views/OntologyAdminView.vue    # 元定义管理及语义编辑
│   └── components/ActionRunner.vue   # 按声明执行动作
├── research/                         # 下载、解码脚本与 ORD 固定样本
├── scripts/                          # 试点初始化、真实模型连接验证等
├── tests/test_semantic_workspace.py   # 隔离的语义业务集成测试
├── smoke_test.py / seed.py            # 旧接口测试与演示数据初始化
├── docs/                             # 评估、实现说明及验证日志
└── data/                             # 项目库、注册表、文档文件与回收站
```

## 验证与验收

### 已保存的验证结果

下表是本轮代码改造后在 2026-10-22 实际执行的结果；本 README 扩写本身是文档变更，没有重新声称做过一轮模型调用或专家评测。

| 验证 | 结果与证据 |
|---|---|
| 新语义业务集成测试 | 20 项通过，[日志](docs/reviews/evidence/v3-semantic-tests.log) |
| 原接口冒烟测试 | 111 项通过、4 项跳过、无失败，[日志](docs/reviews/evidence/v3-smoke.log)；跳过项不算已验证 |
| 前端构建 | TypeScript 与 Vite 构建通过；仍有大包体积及未来配置兼容性提示 |
| DeepSeek 实际接入 | 连接及 Agent 调用 search-reaction-cases 已成功验证；不是全面效果评测 |
| 浏览器操作 | 已验证案例展示、多选比较、保存与关系展开，[截图](docs/reviews/evidence/v3-comparison-links.png) |

集成测试覆盖：重复导入、AREA/YIELD、零值与未知条件、底物检索、比较幂等与过期、审核版本、事件重放、文献与 PDF、自定义类型、Function 别名、只读限制、Action 输出错误回滚、引用与删除、行级导入恢复、MCP、快照、旧库迁移、模型参数、前置条件和结果映射。

### 本地复跑

新集成测试自行创建临时库并清空模型 Key，不会调用真实模型：

```bash
conda run -n chem-ontology python -m unittest discover -s tests -p 'test_semantic_workspace.py'
```

旧 smoke_test 依赖分子演示数据且会写库，应在一个新的临时目录先初始化。以下使用 mktemp 避免误用已有目录；所有改动落到该临时数据目录。

```bash
chem_smoke_dir=$(mktemp -d /private/tmp/chem-smoke.XXXXXX)
CHEM_DATA_DIR="$chem_smoke_dir" \
LLM_API_KEY='' DEEPSEEK_API_KEY='' DASHSCOPE_API_KEY='' \
conda run -n chem-ontology python seed.py

CHEM_DATA_DIR="$chem_smoke_dir" \
LLM_API_KEY='' DEEPSEEK_API_KEY='' DASHSCOPE_API_KEY='' \
conda run -n chem-ontology python smoke_test.py
```

模型验证单独执行，读取本地配置并向所配置服务发送验证请求；会消耗模型额度，并在 reaction-pilot 留下 Agent 工作流记录：

```bash
conda run -n chem-ontology python scripts/verify_deepseek.py
```

### 面向业务的验收清单

1. 第一次导入得到 1,058 条案例；重复导入不重复创建。
2. `yield_min=0` 也不会包含 AREA；未知温度不被替换为 25°C。
3. 无效 SMILES 和 NaN 等非法值被拒绝，有效零值保留。
4. 选择不同案例时可看到可比性原因，而不是直接得到「最优条件」。
5. 保存后能展开案例、证据、问题和执行记录。
6. 更新依赖状态后旧比较显示过期，旧快照仍可追溯。
7. 事件重放不制造重复测量，冲突载荷不会覆盖旧事件。
8. 上传文献能查到页码和片段；无证据的问题不补写实验事实。
9. 错误输出会回滚业务写入，完整快照恢复后 ID 与关系保持一致。

这些验证说明工程行为符合当前契约，不等于已经证明检索召回率、化学事实正确率、生成答案支持度或真实实验收益。后者需要独立问题集与化学专家核验。

## 迁移备份与当前边界

### 数据迁移与备份

- 当前数据库迁移版本为 3。旧库以增量方式补表与定义，已有对象 ID 保留；非空旧库升级前会生成 `.pre-v3.db` 备份。
- `CHEM_DATA_DIR` 下按项目保存数据库与注册信息，文档原件在 `documents/<project_id>/`。路径分离和共享写令牌不构成完整的租户授权。
- 不带 molecule_id 的 `/api/export` 同时输出兼容字段和 `snapshot_format=chem-ontology-3` 的完整表快照。恢复完整快照只允许目标业务项目为空，不覆盖已有业务数据。
- JSON 快照保存语义对象、测量、比较、来源、发布、执行与文档片段等；**文献原文件需连同 documents 目录另行备份**。
- 快照采用显式表清单，不是所有应用表的完整运维备份；日志及未列入快照的模块应按实际需要备份项目数据库。

### 本轮同时修复的基础问题

修复了演示初始化的函数引用、RDKit 描述符导入、平均分子量与精确质量混用、分子式被存成数字、链接写入/导出数据源不一致、删除遗留链接、反应 CSV 行失败残留与缓存恢复、项目目录隔离和 SQLite 在线克隆等问题。冒烟测试失败现在返回非零退出码，方便在自动化中发现回归。

### 仍需继续做的工作

| 优先级 | 后续事项 | 完成标准 |
|---|---|---|
| 首先 | 一个反应家族的原文/SI 核验与专家审核 | 可抽查字段、来源、口径和审核责任 |
| 首先 | 独立业务评测集 | 按文献/实验系列留出，分别测检索、可比性和引用支持度 |
| 其次 | 实际内部来源适配与权限 | 接入一个真实系统，建立身份、角色和审核权限 |
| 其次 | 定义变更治理与数据更新流程 | 明确兼容性评估、历史数据处理、发布及恢复流程 |
| 按需 | 反应中心检索、OCR/表格、向量检索 | 各有独立数据与效果验收，不只接通接口 |
| 按需 | 预测模型、自动重算、消息队列、通用工作流 | 明确适用域、失败补偿和性能指标后再交付 |

现阶段没有完整 RDF/OWL 推理器、自动机理推演、因果优化、任意 Skill DAG 引擎、OCR/结构图识别、企业账号权限或真实 ELN/LIMS 双向联动。已经实现的接口和声明为后续扩展提供落点，但不把扩展计划计入已完成功能。

## 相关文档

- [16 条意见实现说明与验收指南](docs/16条意见实现说明.md)：原始逐条实施记录。
- [项目评估与总体方案](docs/reviews/2026-10-22-product-and-ontology-plan.md)：产品问题、对标依据、数据策略、路线和评测设计。
- [ORD 数据说明](research/ord_pilot/PILOT_NOTES.md)：样本选择、统计、许可、来源和解析边界。
- [部署文档](DEPLOY.md)：包含旧模块部署信息；当前 v3 的语义能力、默认监听地址和限制以本 README 及现有代码为准。

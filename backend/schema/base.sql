-- =============================================================
-- 化学本体平台 · SQLite 结构
-- 设计核心：分子(Molecule)是唯一的根节点类型，
--          其它一切信息（属性、实验记录、标签、关系）都挂载在它下面。
-- =============================================================

PRAGMA foreign_keys = ON;

-- 1. 本体根节点：分子 ------------------------------------------
CREATE TABLE IF NOT EXISTS molecules (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    code         TEXT UNIQUE,                 -- 本体内部编号，如 MOL-0001
    name         TEXT NOT NULL,               -- 常用名 / 本体名
    iupac_name   TEXT,                        -- 系统命名
    formula      TEXT,                        -- 分子式
    smiles       TEXT,                        -- SMILES
    inchi        TEXT,                        -- InChI
    cas          TEXT,                        -- CAS 号
    mol_weight   REAL,                        -- 分子量
    category     TEXT DEFAULT '未分类',        -- 根节点分类：小分子/催化剂/配体/溶剂...
    description  TEXT,                        -- 备注
    status       TEXT DEFAULT 'active',       -- active / archived
    owner        TEXT,                        -- 负责人
    created_at   TEXT,
    updated_at   TEXT
);
CREATE INDEX IF NOT EXISTS idx_mol_status ON molecules(status);

-- 2. 挂在根节点上的自定义属性（核心：schema 可自由扩展）----------
CREATE TABLE IF NOT EXISTS properties (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    molecule_id INTEGER NOT NULL REFERENCES molecules(id) ON DELETE CASCADE,
    prop_key    TEXT NOT NULL,                -- 属性名，如 "熔点"、"LogP"
    prop_value  TEXT,                         -- 属性值（全部以文本存储，配合 data_type 解析）
    group_name  TEXT DEFAULT '通用属性',       -- 属性分组，图谱上形成中间层节点
    data_type   TEXT DEFAULT 'text',          -- text/number/range/bool/date/json/url
    unit        TEXT,                         -- 单位
    source      TEXT,                         -- 来源：实测/文献/计算/供应商
    remark      TEXT,
    sort_order  INTEGER DEFAULT 0,
    created_at  TEXT,
    updated_at  TEXT
);
CREATE INDEX IF NOT EXISTS idx_prop_mol ON properties(molecule_id);
CREATE INDEX IF NOT EXISTS idx_prop_key ON properties(prop_key);

-- 3. 属性字典（可选 schema 约束，用于下拉提示与快速录入）--------
CREATE TABLE IF NOT EXISTS property_defs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    prop_key   TEXT UNIQUE NOT NULL,
    group_name TEXT DEFAULT '通用属性',
    data_type  TEXT DEFAULT 'text',
    unit       TEXT,
    options    TEXT,                          -- JSON 数组，枚举可选值
    remark     TEXT,
    built_in   INTEGER DEFAULT 0,
    created_at TEXT
);

-- 4. 电子实验记录 ELN（同样挂在分子根节点下）--------------------
CREATE TABLE IF NOT EXISTS experiments (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    molecule_id  INTEGER NOT NULL REFERENCES molecules(id) ON DELETE CASCADE,
    exp_code     TEXT,                        -- EXP-0001
    title        TEXT NOT NULL,
    exp_type     TEXT DEFAULT '合成',          -- 合成/表征/纯化/测试/计算/其它
    operator     TEXT,
    lab          TEXT,
    started_at   TEXT,
    ended_at     TEXT,
    status       TEXT DEFAULT '计划',          -- 计划/进行中/完成/失败
    goal         TEXT,                        -- 实验目的
    materials    TEXT,                        -- 物料与用量（文本/JSON）
    procedure    TEXT,                        -- 实验步骤
    conditions   TEXT,                        -- 关键条件（温度/压力/时间/催化剂等）
    result       TEXT,                        -- 实验现象与结果
    yield_value  REAL,                        -- 产率 %
    conclusion   TEXT,                        -- 结论
    attachment   TEXT,                        -- 附件路径/外链
    created_at   TEXT,
    updated_at   TEXT
);
CREATE INDEX IF NOT EXISTS idx_exp_mol ON experiments(molecule_id);

-- 5. 标签（多对多）----------------------------------------------
CREATE TABLE IF NOT EXISTS tags (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL
);
CREATE TABLE IF NOT EXISTS molecule_tags (
    molecule_id INTEGER NOT NULL REFERENCES molecules(id) ON DELETE CASCADE,
    tag_id      INTEGER NOT NULL REFERENCES tags(id)      ON DELETE CASCADE,
    PRIMARY KEY (molecule_id, tag_id)
);

-- 6. 分子-分子关系（让图谱不只是星形，可表达结构与反应网络）------
CREATE TABLE IF NOT EXISTS relations (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    from_id    INTEGER NOT NULL REFERENCES molecules(id) ON DELETE CASCADE,
    to_id      INTEGER NOT NULL REFERENCES molecules(id) ON DELETE CASCADE,
    rel_type   TEXT DEFAULT '相关',            -- 前体/产物/类似物/衍生物/同系物...
    remark     TEXT,
    created_at TEXT,
    CHECK (from_id <> to_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_rel_uniq ON relations(from_id, to_id, rel_type);

-- 6.5 属性历史（Palantir 式数据血缘：属性值被覆盖/删除前先留档）------
CREATE TABLE IF NOT EXISTS property_history (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    property_id   INTEGER NOT NULL,         -- 原属性 id（属性删除后仍可查历史）
    molecule_id   INTEGER NOT NULL,
    prop_key      TEXT,
    prop_value    TEXT,
    group_name    TEXT,
    data_type     TEXT,
    unit          TEXT,
    source        TEXT,
    remark        TEXT,
    change_type   TEXT DEFAULT 'update',    -- update / delete
    superseded_at TEXT                      -- 该版本失效时间
);
CREATE INDEX IF NOT EXISTS idx_ph_prop ON property_history(property_id);
CREATE INDEX IF NOT EXISTS idx_ph_mol  ON property_history(molecule_id);

-- 7. 操作留痕（ELN 可追溯性要求）--------------------------------
CREATE TABLE IF NOT EXISTS activity (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          TEXT,
    action      TEXT,                        -- create/update/delete/import
    target_type TEXT,                        -- molecule/property/experiment/...
    target_id   INTEGER,
    summary     TEXT
);
CREATE INDEX IF NOT EXISTS idx_act_ts ON activity(ts);

-- 8. 方案 B：反应级对象（反应/逆合成模板/数据来源）------------------
-- 反应与分子、模板、来源之间的关系统一走 links 表（from_kind/to_kind 消歧），
-- reactions 上不再保留 source_id/template_id 外键，避免双份事实来源。
CREATE TABLE IF NOT EXISTS reactions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    original_rxn    TEXT,                        -- 原始反应串（val.csv original_rxn）
    mapped_rxn      TEXT,                        -- 原子映射后反应串
    canonical_rxn   TEXT,
    canonical_rxn_with_fragment_info TEXT,
    reaction_hash   TEXT UNIQUE,                 -- 反应去重键
    confidence      REAL,                        -- 映射置信度
    yield_value     REAL,                        -- 产率 %（val.csv Yield；列名避开 yield 关键字）
    selectivity     TEXT,
    outcomes        TEXT,                        -- outcomes 原文
    labels          TEXT,                        -- labels 原文（JSON 数组字符串）
    year            INTEGER,
    created_at      TEXT,
    updated_at      TEXT
);
CREATE INDEX IF NOT EXISTS idx_rxn_hash ON reactions(reaction_hash);

CREATE TABLE IF NOT EXISTS templates (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    retro_template TEXT NOT NULL,
    template_hash  TEXT UNIQUE NOT NULL,         -- 模板去重键
    created_at     TEXT
);

CREATE TABLE IF NOT EXISTS sources (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    source     TEXT,                             -- 来源（专利局/期刊等）
    patent_id  TEXT,                             -- val.csv 的 ID 列
    year       INTEGER,
    created_at TEXT,
    UNIQUE (source, patent_id)                   -- 来源去重键：source + ID
);

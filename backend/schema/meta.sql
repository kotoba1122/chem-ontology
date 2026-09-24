-- =============================================================
-- 元模型表（Task 2）：本体定义从硬编码迁移到 SQLite
-- 启动时优先从表读，表空则回落到 ontology.py 的 DEFAULT_* 常量
-- 另含 LLM 调用审计与工作流记录表（Task 6/7/8 使用）
-- =============================================================

-- 对象类型定义
CREATE TABLE IF NOT EXISTS object_type_defs (
  id TEXT PRIMARY KEY, label TEXT, is_root INTEGER DEFAULT 0,
  parent_id TEXT, props_json TEXT, description TEXT,
  table_name TEXT, created_at TEXT
);

-- 链接类型定义
CREATE TABLE IF NOT EXISTS link_type_defs (
  id TEXT PRIMARY KEY, label TEXT, from_type TEXT, to_type TEXT,
  props_json TEXT, description TEXT, created_at TEXT
);

-- 动作类型定义
CREATE TABLE IF NOT EXISTS action_type_defs (
  id TEXT PRIMARY KEY, label TEXT, target_type TEXT, description TEXT,
  params_json TEXT, handler_json TEXT, created_at TEXT
);

-- 函数定义
CREATE TABLE IF NOT EXISTS function_defs (
  id TEXT PRIMARY KEY, label TEXT, description TEXT,
  params_json TEXT, handler_json TEXT,
  needs_rdkit INTEGER DEFAULT 0, created_at TEXT
);

-- LLM 调用日志（Task 6）
CREATE TABLE IF NOT EXISTS llm_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, model TEXT,
  messages_json TEXT, response_json TEXT, tool_calls_json TEXT,
  prompt_tokens INTEGER, completion_tokens INTEGER,
  latency_ms INTEGER, purpose TEXT
);

-- 本体理解评判记录（Task 8）
CREATE TABLE IF NOT EXISTS llm_judgements (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, requirement TEXT,
  model TEXT, result_json TEXT, score INTEGER, latency_ms INTEGER
);

-- Agent 工具流步骤记录（Task 7）
CREATE TABLE IF NOT EXISTS workflow_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id TEXT, step_idx INTEGER, tool_name TEXT,
  args_json TEXT, result_json TEXT, ts TEXT
);

-- 关系即对象（Task 4）：link 可挂属性；relations 表保留仅作老查询兼容
-- 方案 B：from_kind/to_kind 标记端点对象类型（molecule/reaction/template/source），
-- 唯一索引包含 kind，避免 reaction id 与 molecule id 碰撞造成误判重。
CREATE TABLE IF NOT EXISTS links (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  from_id INTEGER NOT NULL,
  to_id INTEGER NOT NULL,
  link_type_id TEXT NOT NULL,
  props_json TEXT DEFAULT '{}',
  remark TEXT,
  from_kind TEXT NOT NULL DEFAULT 'molecule',
  to_kind TEXT NOT NULL DEFAULT 'molecule',
  created_at TEXT, updated_at TEXT,
  CHECK (from_id <> to_id OR from_kind <> to_kind)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_links_uniq
  ON links(from_id, to_id, link_type_id, from_kind, to_kind);
CREATE INDEX IF NOT EXISTS idx_links_from ON links(from_id, from_kind);
CREATE INDEX IF NOT EXISTS idx_links_to   ON links(to_id, to_kind);

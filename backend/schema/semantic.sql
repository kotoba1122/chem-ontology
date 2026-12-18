-- Additive migration: definitions, instances and source snapshots have separate lifecycles.
CREATE TABLE IF NOT EXISTS ontology_releases (
 id TEXT PRIMARY KEY, snapshot_json TEXT NOT NULL, digest TEXT NOT NULL, created_at TEXT NOT NULL
);
-- 通用容器
CREATE TABLE IF NOT EXISTS semantic_objects (
 id INTEGER PRIMARY KEY AUTOINCREMENT, type_id TEXT NOT NULL,
 label TEXT NOT NULL, payload_json TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1,
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sem_type ON semantic_objects(type_id, id);
CREATE TABLE IF NOT EXISTS semantic_history (
 object_id INTEGER NOT NULL, revision INTEGER NOT NULL, label TEXT NOT NULL,
 payload_json TEXT NOT NULL, changed_at TEXT NOT NULL, PRIMARY KEY(object_id,revision)
);
CREATE TABLE IF NOT EXISTS source_datasets (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, revision TEXT NOT NULL,
 license TEXT NOT NULL, source_url TEXT NOT NULL, manifest_json TEXT NOT NULL,
 created_at TEXT NOT NULL
);
-- 投影，专门做检索优化的表
CREATE TABLE IF NOT EXISTS reaction_cases (
 id INTEGER PRIMARY KEY REFERENCES semantic_objects(id), dataset_id TEXT NOT NULL REFERENCES source_datasets(id),
 external_id TEXT NOT NULL, family TEXT NOT NULL, temperature_c REAL, time_hours REAL,
 yield_value REAL, yield_kind TEXT NOT NULL, target_smiles TEXT,
 review_status TEXT NOT NULL DEFAULT 'unreviewed', evidence_id INTEGER NOT NULL REFERENCES semantic_objects(id),
 UNIQUE(dataset_id, external_id)
);
CREATE INDEX IF NOT EXISTS idx_case_filter ON reaction_cases(family, temperature_c, time_hours);
CREATE TABLE IF NOT EXISTS action_runs (
 id INTEGER PRIMARY KEY REFERENCES semantic_objects(id), action_id TEXT NOT NULL,
 request_key TEXT, args_digest TEXT NOT NULL, output_json TEXT NOT NULL,
 UNIQUE(action_id, request_key)
);
CREATE TABLE IF NOT EXISTS semantic_events (
 event_id TEXT PRIMARY KEY, event_type TEXT NOT NULL, payload_json TEXT NOT NULL,
 result_json TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS document_chunks (
 id INTEGER PRIMARY KEY AUTOINCREMENT, document_id INTEGER NOT NULL REFERENCES semantic_objects(id),
 page INTEGER NOT NULL, text TEXT NOT NULL, evidence_id INTEGER REFERENCES semantic_objects(id)
);
CREATE VIRTUAL TABLE IF NOT EXISTS document_search USING fts5(text, content='document_chunks', content_rowid='id', tokenize='trigram');
CREATE TRIGGER IF NOT EXISTS document_chunks_ai AFTER INSERT ON document_chunks BEGIN
 INSERT INTO document_search(rowid, text) VALUES (new.id, new.text);
END;

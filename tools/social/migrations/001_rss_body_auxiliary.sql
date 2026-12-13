CREATE TABLE body_meta(singleton INTEGER PRIMARY KEY CHECK(singleton=1), migration_hash TEXT NOT NULL);
CREATE TABLE body_intents(
  intent_id TEXT PRIMARY KEY, plan_hash TEXT NOT NULL, binding_json TEXT NOT NULL,
  binding_hash TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('reserved','complete')),
  created_at TEXT NOT NULL
);
CREATE TABLE body_receipts(
  receipt_id TEXT PRIMARY KEY, intent_id TEXT NOT NULL REFERENCES body_intents(intent_id),
  source_id TEXT NOT NULL, source_identity TEXT NOT NULL UNIQUE,
  state TEXT NOT NULL CHECK(state IN ('reserved','attempted','complete')),
  started_at TEXT, completed_at TEXT, receipt_json TEXT, receipt_hash TEXT,
  commit_order INTEGER UNIQUE, UNIQUE(intent_id,source_id)
);

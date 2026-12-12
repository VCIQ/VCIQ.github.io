-- Independent frozen topic inventory; never the company review ledger.
CREATE TABLE topic_meta (singleton INTEGER PRIMARY KEY CHECK(singleton=1), migration_hash TEXT NOT NULL);
CREATE TABLE topic_import (
 dataset_id TEXT PRIMARY KEY, source_run_id TEXT NOT NULL UNIQUE, import_order INTEGER NOT NULL UNIQUE,
 manifest_json TEXT NOT NULL, topic_version TEXT NOT NULL, imported_at TEXT NOT NULL,
 main_queue_version_at_import TEXT NOT NULL
);
CREATE TABLE topic_items (
 item_key TEXT NOT NULL, dataset_id TEXT NOT NULL REFERENCES topic_import(dataset_id),
 signal_id TEXT NOT NULL, content_hash TEXT NOT NULL,
 category TEXT NOT NULL CHECK(category IN ('recent-topic','history','promotion','insufficient')),
 item_json TEXT NOT NULL, observation_json TEXT NOT NULL, fingerprint TEXT NOT NULL,
 PRIMARY KEY(dataset_id,item_key)
);
CREATE INDEX topic_category ON topic_items(category,item_key);
CREATE INDEX topic_evidence ON topic_items(signal_id,content_hash);

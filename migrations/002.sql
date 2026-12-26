BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS datasets(
  dataset_id TEXT PRIMARY KEY,
  sha256 TEXT NOT NULL UNIQUE,
  schema_version TEXT NOT NULL,
  source_name TEXT NOT NULL,
  source_kind TEXT NOT NULL,
  source_reference TEXT,
  usage_rights TEXT,
  instrument TEXT NOT NULL,
  market_type TEXT NOT NULL,
  timezone TEXT NOT NULL,
  period_start TEXT,
  period_end TEXT,
  record_count INTEGER NOT NULL,
  imported_at TEXT NOT NULL,
  status TEXT NOT NULL,
  quality_report TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS observations(
  dataset_id TEXT NOT NULL REFERENCES datasets(dataset_id),
  timestamp_utc TEXT NOT NULL,
  instrument TEXT NOT NULL,
  market_type TEXT NOT NULL,
  interval_seconds INTEGER NOT NULL,
  open REAL NOT NULL,
  high REAL NOT NULL,
  low REAL NOT NULL,
  close REAL NOT NULL,
  observation_status TEXT NOT NULL,
  PRIMARY KEY(dataset_id,timestamp_utc),
  UNIQUE(dataset_id,timestamp_utc)
);
CREATE INDEX IF NOT EXISTS observations_dataset ON observations(dataset_id,timestamp_utc);
PRAGMA user_version=2;
COMMIT;

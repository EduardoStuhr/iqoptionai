BEGIN IMMEDIATE;
ALTER TABLE experiments RENAME TO simulation_experiments;
CREATE TABLE IF NOT EXISTS hypotheses(
  hypothesis_id TEXT PRIMARY KEY,
  hypothesis_version TEXT NOT NULL,
  title TEXT NOT NULL,
  definition TEXT NOT NULL,
  limitations TEXT NOT NULL,
  evidence_needed TEXT NOT NULL,
  status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS research_experiments(
  experiment_id TEXT PRIMARY KEY,
  dataset_id TEXT NOT NULL REFERENCES datasets(dataset_id),
  hypothesis_id TEXT NOT NULL,
  hypothesis_version TEXT NOT NULL,
  method_version TEXT NOT NULL,
  seed INTEGER NOT NULL,
  training_start TEXT,
  training_end TEXT,
  validation_start TEXT,
  validation_end TEXT,
  holdout_start TEXT,
  holdout_end TEXT,
  assumptions TEXT NOT NULL,
  code_version TEXT NOT NULL,
  status TEXT NOT NULL,
  report TEXT,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS research_experiments_dataset ON research_experiments(dataset_id);
CREATE INDEX IF NOT EXISTS research_experiments_created ON research_experiments(created_at);
PRAGMA user_version=3;
COMMIT;

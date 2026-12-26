BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS research_jobs(
  job_id TEXT PRIMARY KEY,
  experiment_id TEXT,
  spec TEXT NOT NULL,
  status TEXT NOT NULL,
  progress INTEGER NOT NULL,
  result TEXT,
  error TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS research_jobs_status ON research_jobs(status);
CREATE INDEX IF NOT EXISTS research_jobs_created ON research_jobs(created_at);
PRAGMA user_version=4;
COMMIT;

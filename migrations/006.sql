BEGIN IMMEDIATE;
ALTER TABLE research_jobs ADD COLUMN attempt INTEGER NOT NULL DEFAULT 1;
ALTER TABLE research_jobs ADD COLUMN retry_of TEXT REFERENCES research_jobs(job_id);
CREATE UNIQUE INDEX research_jobs_retry
  ON research_jobs(retry_of,attempt) WHERE retry_of IS NOT NULL;
PRAGMA user_version=6;
COMMIT;

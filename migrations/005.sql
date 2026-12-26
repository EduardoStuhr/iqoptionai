BEGIN IMMEDIATE;
CREATE TABLE hypotheses_v5(
  hypothesis_id TEXT NOT NULL,
  hypothesis_version TEXT NOT NULL,
  title TEXT NOT NULL,
  definition TEXT NOT NULL,
  limitations TEXT NOT NULL,
  evidence_needed TEXT NOT NULL,
  status TEXT NOT NULL,
  PRIMARY KEY(hypothesis_id,hypothesis_version)
);
INSERT INTO hypotheses_v5(
  hypothesis_id,hypothesis_version,title,definition,limitations,evidence_needed,status
)
SELECT
  hypothesis_id,hypothesis_version,title,definition,limitations,evidence_needed,
  CASE
    WHEN hypothesis_id='trend-description'
      AND hypothesis_version='1.0'
      AND status IN ('draft','unvalidated') THEN 'superseded'
    WHEN status='draft' THEN 'unvalidated'
    ELSE status
  END
FROM hypotheses;
DROP TABLE hypotheses;
ALTER TABLE hypotheses_v5 RENAME TO hypotheses;
CREATE INDEX hypotheses_status ON hypotheses(status);
PRAGMA user_version=5;
COMMIT;

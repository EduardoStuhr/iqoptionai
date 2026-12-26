import hashlib
import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from packages.research import ExperimentSpec, ResearchStore

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def session(path):
    db = sqlite3.connect(path, timeout=2)
    try:
        with db:
            db.execute("PRAGMA foreign_keys=ON")
            yield db
    finally:
        db.close()


def utc_now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class JobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    spec: ExperimentSpec


class JobStore:
    def __init__(self, db_path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.research = ResearchStore(self.db_path)
        with session(self.db_path) as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version < 4:
                db.executescript((ROOT / "migrations/004.sql").read_text("utf-8"))
            elif version != 4:
                raise RuntimeError("Unknown database version")
            now = utc_now()
            db.execute(
                """
                UPDATE research_jobs
                SET status='failed', error='Interrupted by process restart',
                    updated_at=?
                WHERE status IN ('queued','running')
                """,
                (now,),
            )

    def create(self, spec):
        frozen = spec.model_dump()
        digest = hashlib.sha256(
            json.dumps(frozen, sort_keys=True).encode("utf-8")
        ).hexdigest()[:16]
        job_id = "job-" + digest
        now = utc_now()
        with session(self.db_path) as db:
            existing = db.execute(
                "SELECT * FROM research_jobs WHERE job_id=?", (job_id,)
            ).fetchone()
            if existing:
                return self.snapshot(job_id)
            db.execute(
                """
                INSERT INTO research_jobs(
                  job_id,experiment_id,spec,status,progress,result,error,
                  created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?)
                """,
                (
                    job_id,
                    None,
                    json.dumps(frozen, sort_keys=True),
                    "queued",
                    0,
                    None,
                    None,
                    now,
                    now,
                ),
            )
        thread = threading.Thread(
            target=self._execute,
            args=(job_id, spec),
            daemon=True,
        )
        thread.start()
        return self.snapshot(job_id)

    def _execute(self, job_id, spec):
        with session(self.db_path) as db:
            row = db.execute(
                "SELECT status FROM research_jobs WHERE job_id=?", (job_id,)
            ).fetchone()
            if not row or row[0] == "cancelled":
                return
            db.execute(
                """
                UPDATE research_jobs SET status='running',progress=10,updated_at=?
                WHERE job_id=?
                """,
                (utc_now(), job_id),
            )
        try:
            report = self.research.run(spec)
            with session(self.db_path) as db:
                row = db.execute(
                    "SELECT status FROM research_jobs WHERE job_id=?", (job_id,)
                ).fetchone()
                if row and row[0] == "cancelled":
                    return
                db.execute(
                    """
                    UPDATE research_jobs
                    SET status='succeeded',experiment_id=?,progress=100,
                        result=?,error=NULL,updated_at=?
                    WHERE job_id=?
                    """,
                    (
                        report["experiment_id"],
                        json.dumps(report, ensure_ascii=False),
                        utc_now(),
                        job_id,
                    ),
                )
        except Exception as exc:
            with session(self.db_path) as db:
                db.execute(
                    """
                    UPDATE research_jobs
                    SET status='failed',progress=0,error=?,updated_at=?
                    WHERE job_id=? AND status!='cancelled'
                    """,
                    (str(exc), utc_now(), job_id),
                )

    def cancel(self, job_id):
        with session(self.db_path) as db:
            row = db.execute(
                "SELECT status FROM research_jobs WHERE job_id=?", (job_id,)
            ).fetchone()
            if not row:
                raise KeyError(job_id)
            if row[0] in ("succeeded", "failed", "cancelled"):
                return self.snapshot(job_id)
            db.execute(
                """
                UPDATE research_jobs
                SET status='cancelled',error='Cancelled by local user',updated_at=?
                WHERE job_id=?
                """,
                (utc_now(), job_id),
            )
        return self.snapshot(job_id)

    def list(self):
        with session(self.db_path) as db:
            db.row_factory = sqlite3.Row
            return [
                self._row(dict(row))
                for row in db.execute(
                    "SELECT * FROM research_jobs ORDER BY created_at DESC"
                )
            ]

    def snapshot(self, job_id):
        with session(self.db_path) as db:
            db.row_factory = sqlite3.Row
            row = db.execute(
                "SELECT * FROM research_jobs WHERE job_id=?", (job_id,)
            ).fetchone()
            if not row:
                raise KeyError(job_id)
            return self._row(dict(row))

    def _row(self, row):
        row["spec"] = json.loads(row["spec"])
        row["result"] = json.loads(row["result"]) if row["result"] else None
        return row

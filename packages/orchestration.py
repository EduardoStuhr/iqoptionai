import concurrent.futures
import hashlib
import json
import logging
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from packages.research import ExperimentSpec, ResearchStore
from packages.schema import upgrade_schema

MAX_CONCURRENT_JOBS = 1
MAX_QUEUED_JOBS = 4
MAX_JOB_DURATION_SECONDS = 30


class JobCancelled(Exception):
    pass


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
        self._executor = concurrent.futures.ThreadPoolExecutor(
            max_workers=MAX_CONCURRENT_JOBS,
            thread_name_prefix="kise-research",
        )
        self._lock = threading.Lock()
        self._cancel_events = {}
        self._futures = {}
        with session(self.db_path) as db:
            upgrade_schema(db)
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

    def create(self, spec, retry_of=None):
        self.research.validate_periods(spec)
        self.research.validate_hypothesis(spec)
        frozen = spec.model_dump()
        request_hash = hashlib.sha256(
            json.dumps(frozen, sort_keys=True).encode("utf-8")
        ).hexdigest()[:16]
        now = utc_now()
        with session(self.db_path) as db:
            db.execute("BEGIN IMMEDIATE")
            attempt = 1
            if retry_of:
                parent = db.execute(
                    "SELECT spec,status,attempt FROM research_jobs WHERE job_id=?",
                    (retry_of,),
                ).fetchone()
                if not parent:
                    raise KeyError(retry_of)
                if parent[1] not in ("failed", "cancelled"):
                    raise ValueError(
                        "Somente jobs falhos ou cancelados podem ser repetidos"
                    )
                if json.loads(parent[0]) != frozen:
                    raise ValueError(
                        "A tentativa deve preservar a configuração original"
                    )
                attempt = parent[2] + 1
                existing = db.execute(
                    """
                    SELECT job_id FROM research_jobs
                    WHERE retry_of=? AND attempt=?
                    """,
                    (retry_of, attempt),
                ).fetchone()
                if existing:
                    return self.snapshot(existing[0])
            digest = (
                request_hash
                if attempt == 1
                else hashlib.sha256(
                    f"{request_hash}:{attempt}".encode("ascii")
                ).hexdigest()[:16]
            )
            job_id = "job-" + digest
            existing = db.execute(
                "SELECT * FROM research_jobs WHERE job_id=?",
                (job_id,),
            ).fetchone()
            if existing:
                return self.snapshot(job_id)
            pending = db.execute(
                "SELECT count(*) FROM research_jobs WHERE status IN ('queued','running')"
            ).fetchone()[0]
            if pending >= MAX_QUEUED_JOBS:
                raise ValueError("Limite de jobs ativos atingido; aguarde ou cancele.")
            db.execute(
                """
                INSERT INTO research_jobs(
                  job_id,experiment_id,spec,status,progress,result,error,
                  created_at,updated_at,attempt,retry_of
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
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
                    attempt,
                    retry_of,
                ),
            )
        cancel_event = threading.Event()
        with self._lock:
            self._cancel_events[job_id] = cancel_event
            try:
                self._futures[job_id] = self._executor.submit(
                    self._execute,
                    job_id,
                    spec,
                    cancel_event,
                )
            except RuntimeError as exc:
                with session(self.db_path) as db:
                    db.execute(
                        """
                        UPDATE research_jobs SET status='failed',error=?,updated_at=?
                        WHERE job_id=? AND status='queued'
                        """,
                        (str(exc)[:1024], utc_now(), job_id),
                    )
                raise ValueError("O executor de pesquisa está encerrado.") from exc
        return self.snapshot(job_id)

    def _execute(self, job_id, spec, cancel_event):
        with session(self.db_path) as db:
            updated = db.execute(
                """
                UPDATE research_jobs SET status='running',progress=10,updated_at=?
                WHERE job_id=? AND status='queued'
                """,
                (utc_now(), job_id),
            ).rowcount
            if not updated:
                return
        deadline = time.monotonic() + MAX_JOB_DURATION_SECONDS

        def check_cancel():
            if cancel_event.is_set():
                raise JobCancelled
            if time.monotonic() >= deadline:
                raise TimeoutError(
                    f"Job excedeu o limite de {MAX_JOB_DURATION_SECONDS} segundos."
                )

        try:
            report = self.research.run(spec, check_cancel=check_cancel)
            check_cancel()
            with session(self.db_path) as db:
                updated = db.execute(
                    """
                    UPDATE research_jobs
                    SET status='succeeded',experiment_id=?,progress=100,
                        result=?,error=NULL,updated_at=?
                    WHERE job_id=? AND status='running'
                    """,
                    (
                        report["experiment_id"],
                        json.dumps(report, ensure_ascii=False),
                        utc_now(),
                        job_id,
                    ),
                ).rowcount
                if not updated:
                    return
        except JobCancelled:
            with session(self.db_path) as db:
                db.execute(
                    """
                    UPDATE research_jobs SET status='cancelled',
                        error='Cancelled by local user',updated_at=?
                    WHERE job_id=? AND status IN ('queued','running')
                    """,
                    (utc_now(), job_id),
                )
        except Exception as exc:
            logging.exception("Research job %s failed", job_id)
            with session(self.db_path) as db:
                db.execute(
                    """
                    UPDATE research_jobs
                    SET status='failed',progress=0,error=?,updated_at=?
                    WHERE job_id=? AND status IN ('queued','running')
                    """,
                    (str(exc)[:1024], utc_now(), job_id),
                )
        finally:
            with self._lock:
                self._futures.pop(job_id, None)
                self._cancel_events.pop(job_id, None)

    def cancel(self, job_id):
        with session(self.db_path) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT status FROM research_jobs WHERE job_id=?", (job_id,)
            ).fetchone()
            if not row:
                raise KeyError(job_id)
            if row[0] in ("succeeded", "failed", "cancelled"):
                return self.snapshot(job_id)
            with self._lock:
                event = self._cancel_events.get(job_id)
                if event:
                    event.set()
                future = self._futures.get(job_id)
                if future:
                    if future.cancel():
                        self._futures.pop(job_id, None)
                        self._cancel_events.pop(job_id, None)
            db.execute(
                """
                UPDATE research_jobs
                SET status='cancelled',error='Cancelled by local user',updated_at=?
                WHERE job_id=?
                """,
                (utc_now(), job_id),
            )
        return self.snapshot(job_id)

    def retry(self, job_id):
        with session(self.db_path) as db:
            row = db.execute(
                "SELECT spec,status FROM research_jobs WHERE job_id=?", (job_id,)
            ).fetchone()
        if not row:
            raise KeyError(job_id)
        if row[1] not in ("failed", "cancelled"):
            raise ValueError("Somente jobs falhos ou cancelados podem ser repetidos")
        return self.create(ExperimentSpec.model_validate_json(row[0]), retry_of=job_id)

    def shutdown(self):
        with session(self.db_path) as db:
            db.execute("BEGIN IMMEDIATE")
            active = [
                row[0]
                for row in db.execute(
                    "SELECT job_id FROM research_jobs WHERE status IN ('queued','running')"
                )
            ]
            for job_id in active:
                db.execute(
                    """
                    UPDATE research_jobs SET status='failed',
                      error='Interrupted by process shutdown',updated_at=?
                    WHERE job_id=? AND status IN ('queued','running')
                    """,
                    (utc_now(), job_id),
                )
        with self._lock:
            for job_id in active:
                event = self._cancel_events.get(job_id)
                if event:
                    event.set()
                future = self._futures.get(job_id)
                if future:
                    future.cancel()
        self._executor.shutdown(wait=True, cancel_futures=True)
        with self._lock:
            self._futures.clear()
            self._cancel_events.clear()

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

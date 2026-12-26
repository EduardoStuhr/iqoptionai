import csv
import hashlib
import io
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from math import isfinite
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ROOT = Path(__file__).resolve().parents[1]
MAX_FILE_BYTES = 10 * 1024 * 1024
REQUIRED_COLUMNS = {
    "timestamp_utc",
    "instrument",
    "market_type",
    "interval_seconds",
    "open",
    "high",
    "low",
    "close",
    "observation_status",
}


class DatasetImport(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    filename: str = Field(min_length=1, max_length=255)
    content_base64: str = Field(min_length=1)
    source_name: str = Field(min_length=1, max_length=255)
    source_kind: Literal["synthetic", "authorized_historical"]
    source_reference: str | None = Field(default=None, max_length=1024)
    usage_rights: str | None = Field(default=None, max_length=1024)
    instrument: str = Field(min_length=1, max_length=64)
    market_type: str = Field(min_length=1, max_length=64)
    timezone: str = Field(min_length=1, max_length=64)

    @model_validator(mode="after")
    def provenance(self):
        if self.source_kind == "authorized_historical" and not (
            self.source_reference and self.usage_rights
        ):
            raise ValueError(
                "Histórico autorizado exige source_reference e usage_rights"
            )
        return self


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


def parse_timestamp(value):
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        raise ValueError("timestamp_utc deve incluir UTC ou offset")
    return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


class DatasetStore:
    def __init__(self, db_path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.raw_dir = self.db_path.parent / "datasets"
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        with session(self.db_path) as db:
            db.execute("PRAGMA foreign_keys=ON")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                db.executescript((ROOT / "migrations/001.sql").read_text("utf-8"))
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 1:
                db.executescript((ROOT / "migrations/002.sql").read_text("utf-8"))
            if version == 2:
                migration = ROOT / "migrations/003.sql"
                if migration.exists():
                    db.executescript(migration.read_text("utf-8"))
            if version == 3:
                migration = ROOT / "migrations/004.sql"
                if migration.exists():
                    db.executescript(migration.read_text("utf-8"))
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (2, 3, 4):
                raise RuntimeError("Unknown database version")

    def import_csv(self, spec):
        import base64

        if not spec.filename.lower().endswith(".csv"):
            raise ValueError("Somente arquivos CSV são aceitos")
        try:
            raw = base64.b64decode(spec.content_base64, validate=True)
        except Exception as exc:
            raise ValueError("content_base64 inválido") from exc
        if len(raw) > MAX_FILE_BYTES:
            raise ValueError("Arquivo excede o limite de 10 MiB")
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("Arquivo não é UTF-8 válido") from exc

        digest = hashlib.sha256(raw).hexdigest()
        with session(self.db_path) as db:
            existing = db.execute(
                "SELECT dataset_id FROM datasets WHERE sha256=?", (digest,)
            ).fetchone()
            if existing:
                return self.snapshot(existing[0])

        reader = csv.DictReader(io.StringIO(text))
        missing = sorted(REQUIRED_COLUMNS - set(reader.fieldnames or []))
        report = {"valid": not missing, "issues": []}
        if missing:
            report["issues"].append({"type": "missing_columns", "columns": missing})
        rows = []
        seen = set()
        previous = None
        previous_interval = None
        if not missing:
            for line, row in enumerate(reader, start=2):
                try:
                    timestamp = parse_timestamp(row["timestamp_utc"])
                    timestamp_dt = datetime.fromisoformat(
                        timestamp.replace("Z", "+00:00")
                    )
                    if timestamp in seen:
                        report["issues"].append(
                            {"type": "duplicate_timestamp", "line": line}
                        )
                        continue
                    if previous is not None and timestamp_dt <= previous:
                        report["issues"].append(
                            {"type": "timestamps_not_increasing", "line": line}
                        )
                    interval = int(row["interval_seconds"])
                    if previous is not None and timestamp_dt != (
                        previous + timedelta(seconds=previous_interval)
                    ):
                        report["issues"].append(
                            {"type": "interval_mismatch", "line": line}
                        )
                    seen.add(timestamp)
                    previous = timestamp_dt
                    if interval <= 0:
                        raise ValueError("interval_seconds deve ser positivo")
                    previous_interval = interval
                    instrument = row["instrument"].strip()
                    market_type = row["market_type"].strip()
                    if instrument != spec.instrument:
                        report["issues"].append(
                            {"type": "instrument_mismatch", "line": line}
                        )
                    if market_type != spec.market_type:
                        report["issues"].append(
                            {"type": "market_type_mismatch", "line": line}
                        )
                    values = [float(row[k]) for k in ("open", "high", "low", "close")]
                    if not all(isfinite(v) for v in values):
                        raise ValueError("Preço não finito")
                    opened, high, low, closed = values
                    if (
                        low > high
                        or min(opened, closed) < low
                        or max(opened, closed) > high
                    ):
                        raise ValueError("OHLC inconsistente")
                    rows.append(
                        (
                            timestamp,
                            row["instrument"].strip(),
                            row["market_type"].strip(),
                            interval,
                            opened,
                            high,
                            low,
                            closed,
                            row["observation_status"].strip() or "observed",
                        )
                    )
                except (TypeError, ValueError) as exc:
                    report["issues"].append(
                        {"type": "invalid_row", "line": line, "reason": str(exc)}
                    )
        report["valid"] = not report["issues"]
        report["record_count"] = len(rows)
        status = "approved" if report["valid"] else "quarantined"
        dataset_id = "ds-" + digest[:16]
        timestamps = [row[0] for row in rows]
        period_start = min(timestamps) if timestamps else None
        period_end = max(timestamps) if timestamps else None

        raw_path = self.raw_dir / f"{digest}.csv"
        if not raw_path.exists():
            temp = raw_path.with_suffix(".csv.tmp")
            temp.write_bytes(raw)
            temp.replace(raw_path)

        with session(self.db_path) as db:
            db.execute(
                """
                INSERT INTO datasets(
                  dataset_id,sha256,schema_version,source_name,source_kind,
                  source_reference,usage_rights,instrument,market_type,timezone,
                  period_start,period_end,record_count,imported_at,status,quality_report
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    dataset_id,
                    digest,
                    "1.0",
                    spec.source_name,
                    spec.source_kind,
                    spec.source_reference,
                    spec.usage_rights,
                    spec.instrument,
                    spec.market_type,
                    spec.timezone,
                    period_start,
                    period_end,
                    len(rows),
                    utc_now(),
                    status,
                    json.dumps(report, ensure_ascii=False),
                ),
            )
            if status == "approved":
                db.executemany(
                    """
                    INSERT INTO observations(
                      dataset_id,timestamp_utc,instrument,market_type,
                      interval_seconds,open,high,low,close,observation_status
                    ) VALUES(?,?,?,?,?,?,?,?,?,?)
                    """,
                    [(dataset_id, *row) for row in rows],
                )
        return self.snapshot(dataset_id)

    def list(self):
        with session(self.db_path) as db:
            db.row_factory = sqlite3.Row
            return [
                dict(row) | {"quality_report": json.loads(row["quality_report"])}
                for row in db.execute(
                    "SELECT * FROM datasets ORDER BY imported_at DESC"
                )
            ]

    def snapshot(self, dataset_id):
        with session(self.db_path) as db:
            db.row_factory = sqlite3.Row
            row = db.execute(
                "SELECT * FROM datasets WHERE dataset_id=?", (dataset_id,)
            ).fetchone()
            if not row:
                raise KeyError(dataset_id)
            result = dict(row)
            result["quality_report"] = json.loads(result["quality_report"])
            result["observations_preview"] = [
                dict(item)
                for item in db.execute(
                    """
                    SELECT timestamp_utc,instrument,market_type,interval_seconds,
                           open,high,low,close,observation_status
                    FROM observations WHERE dataset_id=? ORDER BY timestamp_utc LIMIT 10
                    """,
                    (dataset_id,),
                ).fetchall()
            ]
            return result

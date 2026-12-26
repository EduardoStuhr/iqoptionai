import binascii
import csv
import hashlib
import io
import json
import re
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
        if not self.source_name.strip() or not self.instrument.strip():
            raise ValueError("Nome da fonte e instrumento não podem ser vazios")
        if not self.market_type.strip() or not self.timezone.strip():
            raise ValueError("Tipo de mercado e timezone não podem ser vazios")
        offset = re.fullmatch(r"([+-])(\d{2}):(\d{2})", self.timezone)
        if self.timezone != "UTC" and not (
            offset
            and int(offset.group(2)) <= 14
            and int(offset.group(3)) < 60
            and (int(offset.group(2)) < 14 or int(offset.group(3)) == 0)
        ):
            raise ValueError("Timezone deve ser UTC ou offset explícito ±HH:MM")
        if (
            self.source_kind == "synthetic"
            and self.market_type.casefold() != "synthetic"
        ):
            raise ValueError("Dados sintéticos devem usar market_type=synthetic")
        if (
            self.source_kind == "authorized_historical"
            and self.market_type.casefold() == "synthetic"
        ):
            raise ValueError(
                "Dados sintéticos não podem ser classificados como históricos"
            )
        if self.source_kind == "authorized_historical" and not (
            self.source_reference
            and self.source_reference.strip()
            and self.usage_rights
            and self.usage_rights.strip()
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
        except (binascii.Error, ValueError) as exc:
            raise ValueError("content_base64 inválido") from exc
        if len(raw) > MAX_FILE_BYTES:
            raise ValueError("Arquivo excede o limite de 10 MiB")
        if not raw:
            raise ValueError("Arquivo CSV vazio")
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
        headers = reader.fieldnames or []
        missing = sorted(REQUIRED_COLUMNS - set(headers))
        duplicate_headers = sorted(
            {header for header in headers if headers.count(header) > 1}
        )
        report = {"valid": not missing, "issues": []}
        if missing:
            report["issues"].append({"type": "missing_columns", "columns": missing})
        if duplicate_headers:
            report["issues"].append(
                {"type": "duplicate_columns", "columns": duplicate_headers}
            )
        if not missing and not text.strip():
            report["issues"].append({"type": "empty_file"})
        rows = []
        seen = set()
        previous = None
        previous_interval = None
        if not missing and not duplicate_headers and text.strip():
            for line, row in enumerate(reader, start=2):
                try:
                    if None in row or any(value is None for value in row.values()):
                        raise ValueError("Número de colunas inconsistente")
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
                    if previous_interval is not None and interval != previous_interval:
                        report["issues"].append(
                            {"type": "interval_changed", "line": line}
                        )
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
                    if (
                        spec.source_kind == "synthetic"
                        and market_type.casefold() != "synthetic"
                    ):
                        report["issues"].append(
                            {"type": "synthetic_market_mismatch", "line": line}
                        )
                    if (
                        spec.source_kind == "authorized_historical"
                        and market_type.casefold() == "synthetic"
                    ):
                        report["issues"].append(
                            {"type": "synthetic_claimed_as_historical", "line": line}
                        )
                    values = [float(row[k]) for k in ("open", "high", "low", "close")]
                    if not all(isfinite(v) for v in values):
                        raise ValueError("Preço não finito")
                    if any(value <= 0 for value in values):
                        raise ValueError("Preços devem ser positivos")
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
                except (AttributeError, OverflowError, TypeError, ValueError) as exc:
                    report["issues"].append(
                        {"type": "invalid_row", "line": line, "reason": str(exc)}
                    )
        if not rows and not report["issues"]:
            report["issues"].append({"type": "empty_dataset"})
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
            results = []
            for row in db.execute("SELECT * FROM datasets ORDER BY imported_at DESC"):
                result = dict(row)
                result["quality_report"] = json.loads(result["quality_report"])
                interval = db.execute(
                    """
                    SELECT min(interval_seconds),max(interval_seconds),count(*)
                    FROM observations WHERE dataset_id=?
                    """,
                    (result["dataset_id"],),
                ).fetchone()
                result["interval_seconds"] = (
                    interval[0] if interval[0] == interval[1] else None
                )
                result["observation_count"] = interval[2]
                results.append(result)
            return results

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
            interval = db.execute(
                """
                SELECT min(interval_seconds),max(interval_seconds),count(*)
                FROM observations WHERE dataset_id=?
                """,
                (dataset_id,),
            ).fetchone()
            result["interval_seconds"] = (
                interval[0] if interval[0] == interval[1] else None
            )
            result["observation_count"] = interval[2]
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

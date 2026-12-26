import hashlib
import json
import math
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

ROOT = Path(__file__).resolve().parents[1]
METHOD_VERSION = "descriptive-close-v1"
CODE_VERSION = "pr03-1"


class ExperimentSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    dataset_id: str = Field(min_length=1, max_length=128)
    hypothesis_id: str = "trend-description"
    hypothesis_version: str = "1.0"
    method_version: str = METHOD_VERSION
    seed: int = Field(42, ge=0, le=999999)
    training_start: str
    training_end: str
    validation_start: str
    validation_end: str
    holdout_start: str
    holdout_end: str
    assumptions: list[str] = Field(default_factory=list, max_length=20)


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


def parse_utc(value):
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        raise ValueError("Datasets devem usar timestamps com UTC ou offset")
    return parsed.astimezone(timezone.utc)


HYPOTHESIS = {
    "hypothesis_id": "trend-description",
    "hypothesis_version": "1.0",
    "title": "Continuidade descritiva de tendências",
    "definition": "Compara o retorno entre observações consecutivas no período de validação.",
    "limitations": "Não demonstra previsibilidade, vantagem de mercado ou viabilidade operacional.",
    "evidence_needed": "Dataset autorizado, amostra suficiente, períodos separados e reprodução.",
    "status": "draft",
}


class ResearchStore:
    def __init__(self, db_path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with session(self.db_path) as db:
            db.execute("PRAGMA foreign_keys=ON")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                db.executescript((ROOT / "migrations/001.sql").read_text("utf-8"))
                version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 1:
                db.executescript((ROOT / "migrations/002.sql").read_text("utf-8"))
                version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 2:
                db.executescript((ROOT / "migrations/003.sql").read_text("utf-8"))
                version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 3:
                db.executescript((ROOT / "migrations/004.sql").read_text("utf-8"))
            elif version != 4:
                raise RuntimeError("Unknown database version")
            db.execute(
                """
                INSERT OR REPLACE INTO hypotheses(
                  hypothesis_id,hypothesis_version,title,definition,
                  limitations,evidence_needed,status
                ) VALUES(?,?,?,?,?,?,?)
                """,
                tuple(
                    HYPOTHESIS[k]
                    for k in (
                        "hypothesis_id",
                        "hypothesis_version",
                        "title",
                        "definition",
                        "limitations",
                        "evidence_needed",
                        "status",
                    )
                ),
            )

    def hypotheses(self):
        with session(self.db_path) as db:
            db.row_factory = sqlite3.Row
            return [
                dict(row)
                for row in db.execute("SELECT * FROM hypotheses ORDER BY hypothesis_id")
            ]

    def validate_periods(self, spec):
        ranges = (
            (parse_utc(spec.training_start), parse_utc(spec.training_end)),
            (parse_utc(spec.validation_start), parse_utc(spec.validation_end)),
            (parse_utc(spec.holdout_start), parse_utc(spec.holdout_end)),
        )
        for start, end in ranges:
            if start >= end:
                raise ValueError("Início deve ser anterior ao fim")
        ordered = [
            ranges[0][0],
            ranges[0][1],
            ranges[1][0],
            ranges[1][1],
            ranges[2][0],
            ranges[2][1],
        ]
        if ordered != sorted(ordered):
            raise ValueError("Períodos devem ser cronológicos e não sobrepostos")

    def run(self, spec):
        self.validate_periods(spec)
        with session(self.db_path) as db:
            db.row_factory = sqlite3.Row
            dataset = db.execute(
                "SELECT * FROM datasets WHERE dataset_id=?", (spec.dataset_id,)
            ).fetchone()
            if not dataset:
                raise KeyError("Dataset não encontrado")
            if dataset["status"] != "approved":
                raise ValueError("Dataset não aprovado ou está em quarentena")

            rows = [
                dict(row)
                for row in db.execute(
                    """
                    SELECT timestamp_utc,close,interval_seconds
                    FROM observations
                    WHERE dataset_id=? ORDER BY timestamp_utc
                    """,
                    (spec.dataset_id,),
                ).fetchall()
            ]
        if not rows:
            raise ValueError("Dataset aprovado não possui observações")
        dataset_start = parse_utc(rows[0]["timestamp_utc"])
        dataset_end = parse_utc(rows[-1]["timestamp_utc"])
        dataset_interval = int(rows[0]["interval_seconds"])

        training = (parse_utc(spec.training_start), parse_utc(spec.training_end))
        validation = (
            parse_utc(spec.validation_start),
            parse_utc(spec.validation_end),
        )
        holdout = (parse_utc(spec.holdout_start), parse_utc(spec.holdout_end))
        if training[0] < dataset_start or holdout[1] > dataset_end + timedelta(
            seconds=dataset_interval
        ):
            raise ValueError("Períodos devem estar dentro do intervalo do dataset")
        inside_holdout = [
            row
            for row in rows
            if holdout[0] <= parse_utc(row["timestamp_utc"]) < holdout[1]
        ]
        inside_validation = [
            row
            for row in rows
            if validation[0] <= parse_utc(row["timestamp_utc"]) < validation[1]
        ]
        inside_training = [
            row
            for row in rows
            if training[0] <= parse_utc(row["timestamp_utc"]) < training[1]
        ]

        audit_findings = []
        if set(row["timestamp_utc"] for row in inside_holdout) & set(
            row["timestamp_utc"] for row in inside_training + inside_validation
        ):
            audit_findings.append("Overlapping periods detected")

        def descriptive(values):
            if len(values) < 2:
                return {
                    "sample_size": len(values),
                    "mean_close": None,
                    "mean_step_return": None,
                }
            closes = [float(row["close"]) for row in values]
            returns = [
                (closes[i] - closes[i - 1]) / closes[i - 1]
                for i in range(1, len(closes))
            ]
            mean = sum(returns) / len(returns) if returns else None
            return {
                "sample_size": len(values),
                "mean_close": sum(closes) / len(closes),
                "mean_step_return": mean,
            }

        validation_metrics = descriptive(inside_validation)
        holdout_metrics = descriptive(inside_holdout)
        sufficient = (
            len(inside_training) >= 2
            and len(inside_validation) >= 2
            and len(inside_holdout) >= 2
        )
        status = "inconclusive"
        if dataset["source_kind"] == "synthetic":
            audit_findings.append(
                "Synthetic dataset: no market-historical conclusion permitted"
            )
        elif not sufficient:
            status = "inconclusive"
            audit_findings.append("Insufficient sample in a required period")
        else:
            audit_findings.append(
                "Descriptive metrics are not evidence that a hypothesis is proven"
            )

        def coverage(period, values):
            seconds = (period[1] - period[0]).total_seconds()
            expected = max(0, math.ceil(seconds / dataset_interval))
            observed = len(values)
            return {
                "observed_records": observed,
                "expected_records": expected,
                "ratio": round(observed / expected, 6) if expected else None,
                "interval_seconds": dataset_interval,
            }

        base = spec.model_dump() | {"code_version": CODE_VERSION}
        experiment_id = (
            "exp-"
            + hashlib.sha256(
                json.dumps(base, sort_keys=True).encode("utf-8")
            ).hexdigest()[:16]
        )
        with session(self.db_path) as db:
            existing = db.execute(
                "SELECT report FROM research_experiments WHERE experiment_id=?",
                (experiment_id,),
            ).fetchone()
        if existing:
            return json.loads(existing[0])
        report = {
            "experiment_id": experiment_id,
            "status": status,
            "provenance": {
                "dataset_id": spec.dataset_id,
                "source_name": dataset["source_name"],
                "source_kind": dataset["source_kind"],
                "source_reference": dataset["source_reference"],
                "usage_rights": dataset["usage_rights"],
                "instrument": dataset["instrument"],
                "market_type": dataset["market_type"],
                "timezone": dataset["timezone"],
                "sha256": dataset["sha256"],
                "period_start": dataset["period_start"],
                "period_end": dataset["period_end"],
                "record_count": dataset["record_count"],
                "interval_seconds": dataset_interval,
                "verification": "User-provided declaration; not independently verified",
            },
            "configuration": base,
            "sample_size": {
                "training": len(inside_training),
                "validation": len(inside_validation),
                "holdout": len(inside_holdout),
            },
            "coverage": {
                "training": coverage(training, inside_training),
                "validation": coverage(validation, inside_validation),
                "holdout": coverage(holdout, inside_holdout),
            },
            "metrics": {
                "validation": validation_metrics,
                "holdout": holdout_metrics,
            },
            "uncertainty": "Not estimated: descriptive result only",
            "limitations": [
                "No statistical inference",
                "No causality claim",
                "No live-trading recommendation",
                "Synthetic data does not measure market behavior",
                "Source authorization and usage rights are not independently verified",
            ],
            "audit_findings": audit_findings,
            "created_at": utc_now(),
        }
        with session(self.db_path) as db:
            db.execute(
                """
                INSERT INTO research_experiments(
                  experiment_id,dataset_id,hypothesis_id,hypothesis_version,
                  method_version,seed,training_start,training_end,
                  validation_start,validation_end,holdout_start,holdout_end,
                  assumptions,code_version,status,report,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    experiment_id,
                    spec.dataset_id,
                    spec.hypothesis_id,
                    spec.hypothesis_version,
                    spec.method_version,
                    spec.seed,
                    spec.training_start,
                    spec.training_end,
                    spec.validation_start,
                    spec.validation_end,
                    spec.holdout_start,
                    spec.holdout_end,
                    json.dumps(spec.assumptions, ensure_ascii=False),
                    CODE_VERSION,
                    status,
                    json.dumps(report, ensure_ascii=False),
                    report["created_at"],
                ),
            )
        return report

    def list(self):
        with session(self.db_path) as db:
            db.row_factory = sqlite3.Row
            return [
                dict(row)
                | {"report": json.loads(row["report"]) if row["report"] else None}
                for row in db.execute(
                    "SELECT * FROM research_experiments ORDER BY created_at DESC"
                )
            ]

    def snapshot(self, experiment_id):
        with session(self.db_path) as db:
            db.row_factory = sqlite3.Row
            row = db.execute(
                "SELECT * FROM research_experiments WHERE experiment_id=?",
                (experiment_id,),
            ).fetchone()
            if not row:
                raise KeyError(experiment_id)
            result = dict(row)
            result["assumptions"] = json.loads(result["assumptions"])
            result["report"] = (
                json.loads(result["report"]) if result["report"] else None
            )
            return result

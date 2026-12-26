import hashlib
import json
import math
import sqlite3
from bisect import bisect_left
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from packages.datasets import MAX_DATASET_RECORDS
from packages.schema import upgrade_schema

METHOD_VERSION = "retrospective-forecast-v1"
CODE_VERSION = "pr07-1"


class ExperimentSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    dataset_id: str = Field(min_length=1, max_length=128)
    hypothesis_id: str = "trend-description"
    hypothesis_version: str = "2.0"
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


HYPOTHESES = (
    {
        "hypothesis_id": "trend-description",
        "hypothesis_version": "2.0",
        "title": "Continuidade de tendência (Alpha)",
        "definition": "Prevê o próximo retorno close-to-close pelo último retorno observado.",
        "limitations": "Hipótese descritiva não validada; não demonstra vantagem ou viabilidade.",
        "evidence_needed": "Séries autorizadas, amostras independentes e reprodução externa.",
        "status": "unvalidated",
    },
    {
        "hypothesis_id": "mean-reversion",
        "hypothesis_version": "1.0",
        "title": "Reversão à média (Beta)",
        "definition": "Prevê o próximo retorno como o oposto do último retorno observado.",
        "limitations": "Hipótese descritiva não validada; não é recomendação operacional.",
        "evidence_needed": "Séries autorizadas, amostras independentes e reprodução externa.",
        "status": "unvalidated",
    },
    {
        "hypothesis_id": "nearest-neighbor",
        "hypothesis_version": "1.0",
        "title": "Retorno por vizinhos próximos (Gamma)",
        "definition": "Usa a média dos próximos retornos de até três transições de treino com retorno anterior mais próximo.",
        "limitations": "Busca univariada simples, sensível à amostra e não validada.",
        "evidence_needed": "Séries autorizadas, validação independente e comparação reproduzível.",
        "status": "unvalidated",
    },
    {
        "hypothesis_id": "range-breakout",
        "hypothesis_version": "1.0",
        "title": "Continuidade após amplitude elevada (Delta)",
        "definition": "Prevê o último retorno se sua amplitude exceder o percentil 75 empírico dos retornos absolutos do treino; caso contrário, prevê zero.",
        "limitations": "Limiar descritivo simples, não validado e sem custos ou execução.",
        "evidence_needed": "Séries autorizadas, limiar congelado no treino e amostras independentes.",
        "status": "unvalidated",
    },
    {
        "hypothesis_id": "hybrid-trend-impulse",
        "hypothesis_version": "1.0",
        "title": "Tendência e impulso combinados (Omega)",
        "definition": "Prevê a média dos até três retornos close-to-close anteriores.",
        "limitations": "Regra determinística não validada, sem afirmação de previsibilidade.",
        "evidence_needed": "Séries autorizadas, validação independente e comparação reproduzível.",
        "status": "unvalidated",
    },
)

HYPOTHESIS_BY_KEY = {
    (item["hypothesis_id"], item["hypothesis_version"]): item for item in HYPOTHESES
}


def forecast_metrics(samples):
    errors = [actual - predicted for actual, predicted in samples]
    if not errors:
        return {
            "sample_size": 0,
            "mae": None,
            "rmse": None,
            "mean_error": None,
            "mean_error_ci_95": None,
            "directional_accuracy": None,
            "directional_sample_size": 0,
        }
    count = len(errors)
    mean_error = sum(errors) / count
    if count > 1:
        variance = sum((error - mean_error) ** 2 for error in errors) / (count - 1)
        margin = 1.96 * math.sqrt(variance / count)
        confidence_interval = [
            round(mean_error - margin, 12),
            round(mean_error + margin, 12),
        ]
    else:
        confidence_interval = None
    directional = [(actual, predicted) for actual, predicted in samples if actual != 0]
    correct = sum(
        (actual > 0 and predicted > 0) or (actual < 0 and predicted < 0)
        for actual, predicted in directional
    )
    return {
        "sample_size": count,
        "mae": round(sum(abs(error) for error in errors) / count, 12),
        "rmse": round(math.sqrt(sum(error**2 for error in errors) / count), 12),
        "mean_error": round(mean_error, 12),
        "mean_error_ci_95": confidence_interval,
        "directional_accuracy": (
            round(correct / len(directional), 6) if directional else None
        ),
        "directional_sample_size": len(directional),
    }


def evaluate_forecasts(
    rows, training, validation, holdout, hypothesis_id, check_cancel=None
):
    returns = []
    for index in range(1, len(rows)):
        if index % 256 == 0 and check_cancel:
            check_cancel()
        previous_close = float(rows[index - 1]["close"])
        actual = (float(rows[index]["close"]) - previous_close) / previous_close
        if not math.isfinite(actual):
            raise ValueError("Retorno close-to-close excede a faixa numérica")
        returns.append(
            {
                "position": index - 1,
                "timestamp": parse_utc(rows[index]["timestamp_utc"]),
                "actual": actual,
            }
        )

    def select_returns(period):
        selected = []
        for index, item in enumerate(returns):
            if index % 256 == 0 and check_cancel:
                check_cancel()
            if period[0] <= item["timestamp"] < period[1]:
                selected.append(item)
        return selected

    training_samples = select_returns(training)
    training_returns = [item["actual"] for item in training_samples]
    training_mean = (
        sum(training_returns) / len(training_returns) if training_returns else None
    )
    absolute_training_returns = sorted(abs(value) for value in training_returns)
    breakout_threshold = (
        absolute_training_returns[math.ceil(len(absolute_training_returns) * 0.75) - 1]
        if absolute_training_returns
        else None
    )

    neighbor_pairs = []
    for item in training_samples:
        if len(neighbor_pairs) % 256 == 0 and check_cancel:
            check_cancel()
        previous_position = item["position"] - 1
        if previous_position >= 0:
            neighbor_pairs.append(
                (returns[previous_position]["actual"], item["actual"])
            )
    neighbor_pairs.sort(key=lambda pair: pair[0])
    neighbor_features = [pair[0] for pair in neighbor_pairs]

    def nearest_neighbor(feature):
        if not neighbor_pairs:
            return None
        right = bisect_left(neighbor_features, feature)
        left = right - 1
        nearest = []
        while len(nearest) < 3 and (left >= 0 or right < len(neighbor_pairs)):
            if left < 0:
                nearest.append(neighbor_pairs[right][1])
                right += 1
            elif right >= len(neighbor_pairs):
                nearest.append(neighbor_pairs[left][1])
                left -= 1
            elif abs(feature - neighbor_features[left]) <= abs(
                neighbor_features[right] - feature
            ):
                nearest.append(neighbor_pairs[left][1])
                left -= 1
            else:
                nearest.append(neighbor_pairs[right][1])
                right += 1
        return sum(nearest) / len(nearest)

    def hypothesis_prediction(history):
        if not history:
            return None
        last = history[-1]["actual"]
        if hypothesis_id == "trend-description":
            return last
        if hypothesis_id == "mean-reversion":
            return -last
        if hypothesis_id == "nearest-neighbor":
            return nearest_neighbor(last)
        if hypothesis_id == "range-breakout":
            if breakout_threshold is None:
                return None
            return last if abs(last) > breakout_threshold else 0.0
        if hypothesis_id == "hybrid-trend-impulse":
            return sum(item["actual"] for item in history[-3:]) / min(3, len(history))
        raise ValueError("Hipótese não possui método retrospectivo implementado")

    result = {"periods": {}, "comparisons": {}, "negative_results": []}
    for period_name, period in (("validation", validation), ("holdout", holdout)):
        period_samples = select_returns(period)
        forecast_samples = []
        zero_baseline = []
        training_mean_baseline = []
        for index, item in enumerate(period_samples):
            if index % 256 == 0 and check_cancel:
                check_cancel()
            history = returns[max(0, item["position"] - 3) : item["position"]]
            predicted = hypothesis_prediction(history)
            if predicted is None:
                continue
            forecast_samples.append((item["actual"], predicted))
            zero_baseline.append((item["actual"], 0.0))
            if training_mean is not None:
                training_mean_baseline.append((item["actual"], training_mean))
        result["periods"][period_name] = {
            "target_count": len(period_samples),
            "excluded_for_history": len(period_samples) - len(forecast_samples),
            "hypothesis": forecast_metrics(forecast_samples),
            "zero_return_baseline": forecast_metrics(zero_baseline),
            "training_mean_baseline": forecast_metrics(training_mean_baseline),
        }
        result["comparisons"][period_name] = {}
        model_mae = result["periods"][period_name]["hypothesis"]["mae"]
        for baseline_name in ("zero_return_baseline", "training_mean_baseline"):
            baseline_mae = result["periods"][period_name][baseline_name]["mae"]
            if model_mae is None or baseline_mae is None:
                result["comparisons"][period_name][baseline_name] = {
                    "mae_difference": None,
                    "relative_error": "insufficient_sample",
                }
                continue
            difference = round(model_mae - baseline_mae, 12)
            relative_error = (
                "lower_error"
                if difference < -1e-12
                else "higher_error"
                if difference > 1e-12
                else "equal_error"
            )
            result["comparisons"][period_name][baseline_name] = {
                "mae_difference": difference,
                "relative_error": relative_error,
            }
            if relative_error in ("higher_error", "equal_error"):
                result["negative_results"].append(
                    f"{period_name}: hipótese sem erro menor que {baseline_name}."
                )
        if not forecast_samples:
            result["negative_results"].append(
                f"{period_name}: amostra insuficiente para avaliar a hipótese."
            )
    if not result["negative_results"]:
        result["negative_results"].append(
            "Menor erro retrospectivo não valida a hipótese nem demonstra vantagem."
        )
    result["metric"] = (
        "MAE, RMSE, viés e acurácia direcional em retornos close-to-close"
    )
    result["uncertainty_method"] = (
        "Intervalo normal aproximado de 95% para o viés; pressupõe erros independentes."
    )
    result["limitation"] = (
        "Dependência serial pode invalidar o intervalo; nenhuma conclusão inferencial."
    )
    return result


class ResearchStore:
    def __init__(self, db_path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with session(self.db_path) as db:
            db.execute("PRAGMA foreign_keys=ON")
            upgrade_schema(db)
            db.executemany(
                """
                INSERT OR IGNORE INTO hypotheses(
                  hypothesis_id,hypothesis_version,title,definition,
                  limitations,evidence_needed,status
                ) VALUES(?,?,?,?,?,?,?)
                """,
                [
                    tuple(
                        hypothesis[key]
                        for key in (
                            "hypothesis_id",
                            "hypothesis_version",
                            "title",
                            "definition",
                            "limitations",
                            "evidence_needed",
                            "status",
                        )
                    )
                    for hypothesis in HYPOTHESES
                ],
            )

    def hypotheses(self):
        with session(self.db_path) as db:
            db.row_factory = sqlite3.Row
            return [
                dict(row)
                for row in db.execute(
                    """
                    SELECT * FROM hypotheses
                    WHERE status='unvalidated'
                    ORDER BY hypothesis_id,hypothesis_version
                    """
                )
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

    def validate_hypothesis(self, spec):
        if spec.method_version != METHOD_VERSION:
            raise ValueError("Versão do método retrospectivo não suportada")
        hypothesis_key = (spec.hypothesis_id, spec.hypothesis_version)
        if hypothesis_key not in HYPOTHESIS_BY_KEY:
            raise ValueError("Hipótese e versão não suportadas")
        with session(self.db_path) as db:
            exists = db.execute(
                """
                SELECT 1 FROM hypotheses
                WHERE hypothesis_id=? AND hypothesis_version=?
                """,
                hypothesis_key,
            ).fetchone()
        if not exists:
            raise ValueError("Hipótese e versão não encontradas no catálogo")

    def run(self, spec, check_cancel=None):
        self.validate_periods(spec)
        self.validate_hypothesis(spec)
        if check_cancel:
            check_cancel()
        hypothesis_key = (spec.hypothesis_id, spec.hypothesis_version)
        with session(self.db_path) as db:
            db.row_factory = sqlite3.Row
            hypothesis = db.execute(
                """
                SELECT * FROM hypotheses
                WHERE hypothesis_id=? AND hypothesis_version=?
                """,
                hypothesis_key,
            ).fetchone()
            if not hypothesis:
                raise ValueError("Hipótese e versão não encontradas no catálogo")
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
                    WHERE dataset_id=? ORDER BY timestamp_utc LIMIT ?
                    """,
                    (spec.dataset_id, MAX_DATASET_RECORDS + 1),
                ).fetchall()
            ]
        if len(rows) > MAX_DATASET_RECORDS:
            raise ValueError(
                f"Dataset excede o limite de {MAX_DATASET_RECORDS} observações."
            )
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
        selected = {"training": [], "validation": [], "holdout": []}
        for index, row in enumerate(rows):
            if index % 256 == 0 and check_cancel:
                check_cancel()
            timestamp = parse_utc(row["timestamp_utc"])
            for name, period in (
                ("training", training),
                ("validation", validation),
                ("holdout", holdout),
            ):
                if period[0] <= timestamp < period[1]:
                    selected[name].append(row)
                    break
        inside_training = selected["training"]
        inside_validation = selected["validation"]
        inside_holdout = selected["holdout"]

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
            closes = []
            for index, row in enumerate(values):
                if index % 256 == 0 and check_cancel:
                    check_cancel()
                closes.append(float(row["close"]))
            returns = []
            for index in range(1, len(closes)):
                if index % 256 == 0 and check_cancel:
                    check_cancel()
                returns.append((closes[index] - closes[index - 1]) / closes[index - 1])
            mean = sum(returns) / len(returns) if returns else None
            return {
                "sample_size": len(values),
                "mean_close": sum(closes) / len(closes),
                "mean_step_return": mean,
            }

        validation_metrics = descriptive(inside_validation)
        holdout_metrics = descriptive(inside_holdout)
        retrospective_evaluation = evaluate_forecasts(
            rows,
            training,
            validation,
            holdout,
            spec.hypothesis_id,
            check_cancel,
        )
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
        audit_findings.append(
            "Unvalidated hypothesis compared with zero-return and training-mean baselines"
        )
        audit_findings.append(
            "Retrospective comparison does not establish predictive or operational value"
        )

        def coverage(period, values):
            if check_cancel:
                check_cancel()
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
            "hypothesis": dict(hypothesis),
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
            "retrospective_evaluation": retrospective_evaluation,
            "uncertainty": retrospective_evaluation["uncertainty_method"],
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
            if check_cancel:
                check_cancel()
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

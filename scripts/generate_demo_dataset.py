import argparse
import csv
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "fixtures" / "synthetic" / "demo-dataset.csv"
DEFAULT_RECORDS = 720


def generate(path=DEFAULT_OUTPUT, records=DEFAULT_RECORDS):
    if records < 3:
        raise ValueError("A demonstração requer pelo menos 3 registros.")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    close = 1.1
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(
            [
                "timestamp_utc",
                "instrument",
                "market_type",
                "interval_seconds",
                "open",
                "high",
                "low",
                "close",
                "observation_status",
            ]
        )
        for index in range(records):
            opened = close
            close = (
                1.1
                + index * 0.00008
                + 0.0015 * math.sin(index / 17)
                + 0.0005 * math.sin(index / 5)
            )
            high = max(opened, close) + 0.0002
            low = min(opened, close) - 0.0002
            timestamp = start + timedelta(minutes=index)
            writer.writerow(
                [
                    timestamp.isoformat().replace("+00:00", "Z"),
                    "EUR/USD",
                    "synthetic",
                    60,
                    f"{opened:.5f}",
                    f"{high:.5f}",
                    f"{low:.5f}",
                    f"{close:.5f}",
                    "generated_demo",
                ]
            )
    return Path(path)


def main():
    parser = argparse.ArgumentParser(description="Generate the offline demo CSV.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--records", type=int, default=DEFAULT_RECORDS)
    args = parser.parse_args()
    path = generate(args.output, args.records)
    print(f"Wrote {args.records} deterministic synthetic records to {path}")


if __name__ == "__main__":
    main()

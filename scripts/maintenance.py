"""Emergency stop and online SQLite backup independent of the HTTP process."""

import argparse
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from packages.store import ROOT, Conflict, Store


def maintenance(action, path):
    if not path.is_file():
        raise FileNotFoundError(path)
    if action == "stop":
        try:
            Store(path, recover=False).change("stop")
        except Conflict:
            return "Nenhum experimento ativo"
        return "Interrompido"
    target = path.with_name(datetime.now(UTC).strftime("backup-%Y%m%d-%H%M%S-%f.db"))
    with sqlite3.connect(path) as src, sqlite3.connect(target) as dst:
        src.backup(dst)
        if dst.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("Backup inválido")
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["stop", "backup"])
    print(
        maintenance(
            parser.parse_args().action,
            Path(os.getenv("KISE_DB", ROOT / "data/kise.db")),
        )
    )

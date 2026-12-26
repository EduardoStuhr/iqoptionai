import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from packages.engine import Settings, initial, step

ROOT = Path(__file__).resolve().parents[1]


class Conflict(Exception):
    pass


class Store:
    def __init__(self, path, recover=True):
        self.path = Path(path)
        self.path.parent.mkdir(exist_ok=True, parents=True)
        with self.session() as db:
            v = db.execute("PRAGMA user_version").fetchone()[0]
            if v == 0:
                db.executescript(
                    (ROOT / "migrations/001.sql").read_text(encoding="utf-8")
                )
            v = db.execute("PRAGMA user_version").fetchone()[0]
            if v == 1:
                db.executescript(
                    (ROOT / "migrations/002.sql").read_text(encoding="utf-8")
                )
            v = db.execute("PRAGMA user_version").fetchone()[0]
            if v == 2:
                db.executescript(
                    (ROOT / "migrations/003.sql").read_text(encoding="utf-8")
                )
            v = db.execute("PRAGMA user_version").fetchone()[0]
            if v == 3:
                db.executescript(
                    (ROOT / "migrations/004.sql").read_text(encoding="utf-8")
                )
            elif v != 4:
                raise RuntimeError("Unknown database version")
        if recover:
            self.change("recover")

    @contextmanager
    def session(self):
        db = sqlite3.connect(self.path, timeout=2)
        try:
            with db:
                db.execute("PRAGMA foreign_keys=ON")
                yield db
        finally:
            db.close()

    def current(self, db, run=None):
        row = db.execute(
            "SELECT id,state FROM simulation_experiments WHERE id=coalesce(?,(SELECT max(id) FROM simulation_experiments))",
            (run,),
        ).fetchone()
        if row:
            return row[0], json.loads(row[1])
        if run is not None:
            raise Conflict
        return 0, initial(
            Settings.model_validate_json(
                (ROOT / "configs/default.json").read_text(encoding="utf8")
            )
        )

    def change(self, action, expected=None, config=None):
        with self.session() as db:
            db.execute("BEGIN IMMEDIATE")
            run, s = self.current(db)
            if expected is not None and expected != run:
                raise Conflict
            status = s["status"]
            records = []
            if action == "start" and status in ("IDLE", "FINISHED", "STOPPED"):
                s = initial(config)
                run = db.execute(
                    "INSERT INTO simulation_experiments(state) VALUES('{}')"
                ).lastrowid
                s["status"] = "RUNNING"
            elif action == "tick":
                if status != "RUNNING":
                    return
                records = step(s)
            elif action in ("recover", "failure", "pause") and status == "RUNNING":
                s["status"] = "PAUSED"
            elif action in ("recover", "failure"):
                return
            elif action == "resume" and status == "PAUSED":
                s["status"] = "RUNNING"
            elif action == "stop" and status in ("RUNNING", "PAUSED"):
                s["status"] = "STOPPED"
                for n, a in s["accounts"].items():
                    if a["position"]:
                        records.append((n, "cancelamento", a["position"]))
                    a["position"] = None
                    a["reason"] = "Interrompido"
            else:
                raise Conflict
            if action != "tick" or s["status"] == "FINISHED":
                records.append(("Sistema", action if action != "tick" else "fim", {}))
            db.execute(
                "UPDATE simulation_experiments SET state=? WHERE id=?",
                (json.dumps(s), run),
            )
            db.executemany(
                "INSERT INTO events(run,t,actor,kind,payload) VALUES(?,?,?,?,?)",
                [(run, s["t"], a, k, json.dumps(p)) for a, k, p in records],
            )
            return run

    def snapshot(self, run=None, export=False):
        with self.session() as db:
            db.execute("BEGIN")
            r, s = self.current(db, run)
            db.row_factory = sqlite3.Row
            query = "SELECT * FROM events WHERE run=? " + (
                "ORDER BY id"
                if export
                else "AND kind!='tick' ORDER BY id DESC LIMIT 30"
            )
            events = [
                dict(row) | {"payload": json.loads(row["payload"])}
                for row in db.execute(query, (r,))
            ]
            return dict(
                **s,
                id=r,
                events=events,
                runs=[
                    x[0]
                    for x in db.execute(
                        "SELECT id FROM simulation_experiments ORDER BY id DESC"
                    )
                ],
            )

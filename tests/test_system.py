from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from apps.api.main import build
from packages.engine import Settings, allowed, initial, pnl, signal, step
from packages.store import Conflict, Store


@pytest.mark.parametrize(
    "direction,exit,result",
    [(1, 101, 850), (1, 99, -1000), (-1, 99, 850), (-1, 101, -1000), (1, 100, 0)],
)
def test_payout(direction, exit, result):
    assert pnl(direction, 100, exit, Settings()) == result


def test_accounts():
    c = Settings(target=1)
    s = initial(c)
    assert len(s["accounts"]) == 6
    s["status"] = "RUNNING"
    events = step(s)
    assert len(events) == 7
    assert events[1][2]["sma20"] == sum(s["prices"][-20:]) / 20
    for _ in range(29):
        step(s)
    assert s["accounts"]["Alpha"]["count"] == 0
    events = step(s)
    for name, kind, p in events:
        if kind == "resultado":
            assert p["end"] == 31
            assert s["accounts"][name]["balance"] == 1000000 + p["gain"]
    assert s["accounts"]["Alpha"]["count"] == 1
    assert s["accounts"]["Beta"]["position"] is None


def test_missing():
    with pytest.raises(ValueError):
        signal("Gamma", [], Settings(), 1)


def test_risk():
    c = Settings()
    a = initial(c)["accounts"]["Alpha"]
    a["balance"] = 980999
    assert not allowed(a, c)
    a.update(day=955000, balance=950999)
    assert not allowed(a, c)
    a.update(balance=1000000, position={"entry": 1})
    assert not allowed(a, c)


def test_replay():
    c = Settings(expiry=2, target=5)
    a = initial(c)
    b = initial(c)
    a["status"] = b["status"] = "RUNNING"
    for _ in range(120):
        assert step(a) == step(b)
    assert a == b and a["status"] == "FINISHED"


def test_recovery(tmp_path):
    path = tmp_path / "db"
    db = Store(path)
    db.change("start", 0, Settings())
    db.change("tick")
    s = db.snapshot()
    db = Store(path)
    assert db.snapshot()["status"] == "PAUSED"
    db.change("tick")
    assert db.snapshot()["accounts"] == s["accounts"]
    db.change("resume")
    db.change("stop")
    db.change("tick")
    assert db.snapshot()["t"] == 1
    assert not any(a["position"] for a in db.snapshot()["accounts"].values())
    with pytest.raises(Conflict):
        db.change("resume")
    db.change("start", 1, Settings())
    assert db.snapshot(1)["status"] == "STOPPED"


def test_concurrency(tmp_path):
    db = Store(tmp_path / "db")

    def start(_):
        try:
            return db.change("start", 0, Settings())
        except Conflict:
            return 0

    with ThreadPoolExecutor(4) as pool:
        assert sum(pool.map(start, range(4))) == 1


def test_rollback(tmp_path, monkeypatch):
    db = Store(tmp_path / "db")
    db.change("start", 0, Settings())

    def fail(*args):
        raise RuntimeError()

    monkeypatch.setattr("packages.engine.signal", fail)
    with pytest.raises(RuntimeError):
        db.change("tick")
    assert db.snapshot()["t"] == 0


def test_api(tmp_path):
    with TestClient(build(tmp_path / "db", False), base_url="http://localhost") as api:
        h = {"x-kise": "local"}
        assert api.get("/api/health").json()["simulation"]
        assert api.post("/api/start/0", json={}).status_code == 403
        assert (
            api.post(
                "/api/start/0", json={}, headers={**h, "origin": "https://example.com"}
            ).status_code
            == 403
        )
        for bad in [
            {"mode": "real"},
            {"stake": 201},
            {"martingale": True},
            {"traders": ["Gamma", "Gamma"]},
            {"password": "secret"},
            {"payout": 101},
        ]:
            r = api.post("/api/start/0", json=bad, headers=h)
            assert r.status_code == 422 and "secret" not in r.text
        assert api.post("/api/start/0", json={}, headers=h).json() == {"id": 1}
        assert api.post("/api/start/0", json={}, headers=h).status_code == 409
        assert api.post("/api/stop/1", headers=h).status_code == 200
        assert api.get("/api/export/1").json()["events"][-1]["kind"] == "stop"


def test_offline_control(tmp_path):
    from scripts.maintenance import maintenance

    path = tmp_path / "db"
    db = Store(path)
    db.change("start", 0, Settings())
    db.change("tick")
    backup = maintenance("backup", path)
    assert db.snapshot()["status"] == "RUNNING"
    maintenance("stop", path)
    db.change("tick")
    assert db.snapshot()["status"] == "STOPPED"
    assert Store(backup).snapshot()["status"] == "PAUSED"

import sys
import types

from apps.cloudflare.settings import Settings as WebSettings
from packages.engine import Settings, initial, step
from scripts.build_cloudflare import modules


def test_engine_equivalence(monkeypatch):
    settings = types.ModuleType("settings")
    settings.Settings = WebSettings
    monkeypatch.setitem(sys.modules, "settings", settings)
    engine = types.ModuleType("edge_engine")
    exec(modules()["engine.py"], engine.__dict__)
    for config in ({}, {"asset": "USD/BRL OTC", "expiry": 1, "target": 4}):
        a = initial(Settings(**config))
        b = engine.initial(WebSettings(**config))
        a["status"] = b["status"] = "RUNNING"
        for _ in range(1000):
            assert step(a) == engine.step(b)
        assert a == b


def test_validation_equivalence():
    for data in (
        {"mode": "real"},
        {"stake": True},
        {"traders": []},
        {"traders": ["Alpha", "Alpha"]},
        {"extra": "secret"},
        {"daily": 8, "total": 5},
        {"stake": 201},
        {"payout": 0},
    ):
        for cls in (Settings, WebSettings):
            try:
                cls(**data)
            except ValueError:
                pass
            else:
                raise AssertionError(data)

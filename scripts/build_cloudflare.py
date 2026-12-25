"""Produce multipart module sources. No credentials or local database included."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def modules():
    engine = (ROOT / "packages/engine.py").read_text()
    engine = (
        engine[: engine.index("class Settings")] + engine[engine.index("def noise") :]
    )
    engine = engine.replace("from typing import Literal", "").replace(
        "from pydantic import BaseModel, ConfigDict, Field, model_validator",
        "from settings import Settings",
    )
    assets = {
        url: [(ROOT / "apps/dashboard" / f).read_text(), mime]
        for url, f, mime in [
            ("/", "index.html", "text/html; charset=utf-8"),
            ("/app.js", "app.js", "application/javascript"),
            ("/style.css", "style.css", "text/css"),
        ]
    }
    assets["/"][0] = (
        assets["/"][0]
        .replace("Pesquisa local", "Pesquisa na nuvem · Laboratório deste navegador")
        .replace(
            "Sem chamadas de IA",
            "Sem chamadas de IA · Limite de 20 ensaios por navegador",
        )
    )
    return {
        "main.py": (ROOT / "apps/cloudflare/main.py").read_text(),
        "settings.py": (ROOT / "apps/cloudflare/settings.py").read_text(),
        "engine.py": engine,
        "assets.py": "ASSETS = " + repr(assets),
    }


if __name__ == "__main__":
    print(json.dumps(modules()))

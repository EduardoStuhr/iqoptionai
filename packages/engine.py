"""Deterministic, offline research fixture. Money is in USD cents."""

import hashlib
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ROLES = {
    "Alpha": "Tendência",
    "Beta": "Reversão",
    "Gamma": "Vizinhos próximos",
    "Delta": "Rompimento",
    "Omega": "Híbrida",
    "Controle": "Aleatória",
}


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    mode: Literal["simulation"] = "simulation"
    asset: Literal["EUR/USD Sintético", "USD/BRL Sintético"] = "EUR/USD Sintético"
    seed: int = Field(42, ge=0, le=999999)
    capital: int = Field(10000, ge=100, le=1000000)
    stake: int = Field(10, ge=1, le=10000)
    payout: int = Field(85, ge=1, le=100)
    expiry: int = Field(30, ge=1, le=300)
    daily: int = Field(2, ge=1, le=10)
    total: int = Field(5, ge=1, le=20)
    target: int = Field(1000, ge=1, le=1000)
    traders: list[str] = Field(
        default_factory=lambda: list(ROLES), min_length=1, max_length=6
    )

    @model_validator(mode="after")
    def valid(self):
        if (
            len(set(self.traders)) != len(self.traders)
            or set(self.traders) - ROLES.keys()
            or self.daily > self.total
            or self.stake * 100 > self.daily * self.capital
        ):
            raise ValueError("Invalid risk or trader selection")
        return self


def noise(c, t):
    return int(hashlib.sha256(f"{c.asset}/{c.seed}/{t}".encode()).hexdigest()[:8], 16)


def tick(c, t, last):
    return max(1, last + noise(c, t) % 43 - 21)


def initial(c):
    prices = [110000 if c.asset.startswith("EUR") else 535000]
    for t in range(-359, 1):
        prices.append(tick(c, t, prices[-1]))
    return dict(
        config=c.model_dump(),
        t=0,
        status="IDLE",
        prices=prices,
        accounts={
            n: dict(
                balance=c.capital * 100,
                peak=c.capital * 100,
                dd=0,
                day=c.capital * 100,
                wins=0,
                count=0,
                position=None,
                reason="Aguardando início",
            )
            for n in c.traders
        },
    )


def signal(n, p, c, t):
    if len(p) < 61 or not all(p[-61:]):
        raise ValueError("Missing history")
    trend = p[-1] * 20 - sum(p[-20:])
    sign = 1 if trend >= 0 else -1
    if n == "Alpha":
        return sign, "Preço vs. média de 20 s"
    if n == "Beta":
        return -sign, "Retorno à média de 20 s"
    if n == "Gamma":
        # One-step labels for historical neighbours only.
        distances = sorted(
            (
                sum(
                    abs((p[i - j] - p[i - j - 1]) - (p[-1 - j] - p[-2 - j]))
                    for j in range(3)
                ),
                i,
            )
            for i in range(len(p) - 57, len(p) - 1)
        )
        vote = sum(1 if p[i + 1] > p[i] else -1 for _, i in distances[:5])
        return (1 if vote > 0 else -1), "k-NN · voto em 5 retornos de 1 s"
    if n == "Delta":
        window = p[-12:-1]
        return (
            1 if p[-1] > max(window) else -1 if p[-1] < min(window) else 0
        ), "Canal de 11 s"
    if n == "Omega":
        return (sign if (p[-1] - p[-6]) * sign > 0 else 0), "Média e impulso de 5 s"
    return (1 if noise(c, t + 10000000) % 2 else -1), "Sorteio determinístico"


def pnl(direction, entry, exit_price, c):
    d = direction * (exit_price - entry)
    return c.stake * c.payout if d > 0 else -100 * c.stake if d < 0 else 0


def allowed(a, c):
    after = a["balance"] - 100 * c.stake
    return a["position"] is None and after >= max(
        a["day"] - c.capital * c.daily, c.capital * (100 - c.total)
    )


def step(s):
    if s["status"] != "RUNNING":
        return []
    c = Settings(**s["config"])
    t = s["t"] = s["t"] + 1
    p = s["prices"]
    p.append(tick(c, t, p[-1]))
    p.pop(0)
    events = [("Mercado", "tick", dict(price=p[-1]))]
    active = False
    for n, a in s["accounts"].items():
        if t % 86400 == 0:
            a["day"] = a["balance"]
        pos = a["position"]
        if pos:
            if pos["end"] > t:
                active = True
                continue
            gain = pnl(pos["direction"], pos["entry"], p[-1], c)
            a["balance"] += gain
            a["wins"] += int(gain > 0)
            a["count"] += 1
            a["peak"] = max(a["peak"], a["balance"])
            a["dd"] = max(a["dd"], 1 - a["balance"] / a["peak"])
            a["position"] = None
            events.append((n, "resultado", dict(**pos, exit=p[-1], gain=gain)))
        if a["count"] >= c.target:
            a["reason"] = "Meta atingida"
            continue
        if not allowed(a, c):
            if a["reason"] != "Limite de perda":
                events.append((n, "bloqueio", {}))
            a["reason"] = "Limite de perda"
            continue
        active = True
        direction, reason = signal(n, p, c, t)
        a["reason"] = reason
        decision = dict(
            direction=direction,
            reason=reason,
            entry=p[-1],
            start=t,
            end=t + c.expiry,
            sma20=sum(p[-20:]) / 20,
        )
        if direction:
            a["position"] = decision
        events.append((n, "entrada" if direction else "espera", decision))
    if not active:
        s["status"] = "FINISHED"
    return events

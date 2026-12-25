"""Fast offline check of the default scenario, without writing to the live database."""

from packages.engine import Settings, initial, step
from packages.store import ROOT


def benchmark():
    c = Settings.model_validate_json(
        (ROOT / "configs/default.json").read_text(encoding="utf8")
    )
    s = initial(c)
    s["status"] = "RUNNING"
    for _ in range(400000):
        step(s)
        if s["status"] == "FINISHED":
            break
    print("# Ensaio funcional com dados sintéticos")
    print(
        f"\nSemente {c.seed}, {s['t']} segundos virtuais. Estado {s['status']}. Sem conexão externa.\n"
    )
    print(
        "|Carteira|Encerradas|Acerto|Resultado US$|Média US$/op.|Drawdown máximo|Saída|"
    )
    print("|---|---:|---:|---:|---:|---:|---|")
    for n, a in s["accounts"].items():
        count = a["count"]
        profit = a["balance"] / 100 - c.capital
        print(
            f"|{n}|{count}|{a['wins'] / count:.2%}|{profit:.2f}|{profit / count:.3f}|{a['dd']:.2%}|{a['reason']}|"
            if count
            else f"|{n}|0|—|—|—|—|{a['reason']}|"
        )
    print(
        "\nExecução acelerada do motor em memória com configs/default.json. Acerto usa todas as operações encerradas. A regra de risco bloqueia a próxima entrada se a perda integral excederia o limite. O encerramento pode ocorrer antes da meta de coleta. Os preços são artificiais. O ensaio verifica o software e não permite estimar desempenho em mercado real."
    )


if __name__ == "__main__":
    benchmark()

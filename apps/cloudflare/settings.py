"""Dependency-free configuration adapter for the Cloudflare Python runtime."""


class Settings:
    defaults = dict(
        mode="simulation",
        asset="EUR/USD OTC",
        seed=42,
        capital=10000,
        stake=10,
        payout=85,
        expiry=30,
        daily=2,
        total=5,
        target=1000,
        traders=["Alpha", "Beta", "Gamma", "Delta", "Omega", "Controle"],
    )
    bounds = dict(
        seed=(0, 999999),
        capital=(100, 1000000),
        stake=(1, 10000),
        payout=(1, 100),
        expiry=(1, 300),
        daily=(1, 10),
        total=(1, 20),
        target=(1, 1000),
    )

    def __init__(self, **data):
        if data.keys() - self.defaults.keys():
            raise ValueError("Unknown fields")
        self.data = {**self.defaults, **data}
        for k, (lo, hi) in self.bounds.items():
            v = self.data[k]
            if type(v) is not int or not lo <= v <= hi:
                raise ValueError("Invalid range")
        c = self.data
        if c["mode"] != "simulation" or c["asset"] not in (
            "EUR/USD OTC",
            "USD/BRL OTC",
        ):
            raise ValueError("Invalid mode or asset")
        names = c["traders"]
        if (
            type(names) is not list
            or not 1 <= len(names) <= 6
            or any(type(n) is not str for n in names)
            or len(set(names)) != len(names)
            or set(names) - set(self.defaults["traders"])
        ):
            raise ValueError("Invalid traders")
        if c["daily"] > c["total"] or c["stake"] * 100 > c["daily"] * c["capital"]:
            raise ValueError("Invalid risk")
        self.__dict__.update(c)

    def model_dump(self):
        return dict(self.data)

import json
import time
import uuid
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

from assets import ASSETS
from engine import ROLES, Settings, initial, step
from workers import DurableObject, Response, WorkerEntrypoint


def response(data, status=200):
    return Response(
        json.dumps(data),
        status=status,
        headers={"Content-Type": "application/json", "Cache-Control": "no-store"},
    )


class Lab(DurableObject):
    def __init__(self, ctx, env):
        self.ctx = ctx
        self.env = env
        self.sql = ctx.storage.sql
        self.sql.exec(
            "CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY, state TEXT)"
        )
        self.sql.exec(
            "CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, run INTEGER, t INTEGER, utc TEXT, actor TEXT, kind TEXT, payload TEXT)"
        )
        self.sql.exec("CREATE INDEX IF NOT EXISTS timeline ON events(run,id)")
        self.sql.exec(
            "CREATE TABLE IF NOT EXISTS clock(id INTEGER PRIMARY KEY, due REAL)"
        )

    def rows(self, query, *args):
        return self.sql.exec(query, *args).toArray().to_py()

    def current(self, run=None):
        rows = self.rows(
            "SELECT id,state FROM runs WHERE id=coalesce(?,(SELECT max(id) FROM runs))",
            run,
        )
        if rows:
            return rows[0]["id"], json.loads(rows[0]["state"])
        if run is not None:
            raise ValueError("Experimento inexistente")
        return 0, initial(Settings())

    def save(self, r, s, events):
        self.sql.exec("UPDATE runs SET state=? WHERE id=?", json.dumps(s), r)
        for a, k, p in events:
            self.sql.exec(
                "INSERT INTO events(run,t,utc,actor,kind,payload) VALUES(?,?,?,?,?,?)",
                r,
                s["t"],
                datetime.now(timezone.utc).isoformat(),
                a,
                k,
                json.dumps(p),
            )

    async def alarm(self, info=None):
        # The persisted due time makes retried alarms harmless.
        r, s = self.current()
        due = self.rows("SELECT due FROM clock WHERE id=1")
        now = time.time() * 1000
        if s["status"] != "RUNNING":
            return
        if due and due[0]["due"] > now:
            await self.ctx.storage.setAlarm(due[0]["due"])
            return
        events = step(s)
        if s["t"] >= 100000:
            s["status"] = "PAUSED"
            events.append(("Sistema", "limite_web", {}))
        if s["status"] == "FINISHED":
            events.append(("Sistema", "fim", {}))
        next_due = now + 1000

        def write():
            self.save(r, s, events)
            self.sql.exec("INSERT OR REPLACE INTO clock VALUES(1,?)", next_due)

        self.ctx.storage.transactionSync(write)
        if s["status"] == "RUNNING":
            await self.ctx.storage.setAlarm(next_due)

    async def fetch(self, request):
        url = urlparse(request.url)
        path = url.path
        if request.method == "POST":
            try:
                _, _, action, expected = path.split("/")
                expected = int(expected)
                config = (
                    Settings(**json.loads(await request.text()))
                    if action == "start"
                    else None
                )
                r, s = self.current()
                if expected != r:
                    return response(
                        {"detail": "Estado alterado. Atualize o painel."}, 409
                    )
                events = []
                if action == "start" and s["status"] in ("IDLE", "FINISHED", "STOPPED"):
                    if r >= 20:
                        return response(
                            {
                                "detail": "Limite de 20 experimentos por navegador atingido. Exporte seu histórico."
                            },
                            409,
                        )
                    s = initial(config)
                    r += 1
                    s["status"] = "RUNNING"
                elif action == "pause" and s["status"] == "RUNNING":
                    s["status"] = "PAUSED"
                elif action == "resume" and s["status"] == "PAUSED" and s["t"] < 100000:
                    s["status"] = "RUNNING"
                elif action == "stop" and s["status"] in ("RUNNING", "PAUSED"):
                    s["status"] = "STOPPED"
                    for n, a in s["accounts"].items():
                        if a["position"]:
                            events.append((n, "cancelamento", a["position"]))
                        a["position"] = None
                        a["reason"] = "Interrompido"
                else:
                    return response({"detail": "Transição inválida"}, 409)
                events.append(("Sistema", action, {}))
                due = time.time() * 1000 + 1000

                def write():
                    if action == "start":
                        self.sql.exec("INSERT INTO runs VALUES(?,?)", r, "{}")
                    self.save(r, s, events)
                    self.sql.exec("INSERT OR REPLACE INTO clock VALUES(1,?)", due)

                self.ctx.storage.transactionSync(write)
                if s["status"] == "RUNNING":
                    await self.ctx.storage.setAlarm(due)
                else:
                    await self.ctx.storage.deleteAlarm()
                return response({"id": r})
            except (ValueError, TypeError, KeyError):
                return response({"detail": "Parâmetros inválidos"}, 422)
        export = path.startswith("/api/export/")
        try:
            run = (
                int(path.split("/")[-1])
                if export
                else int(parse_qs(url.query)["run"][0])
                if "run" in parse_qs(url.query)
                else None
            )
            r, s = self.current(run)
        except ValueError:
            return response({"detail": "Experimento inexistente"}, 404)
        events = self.rows(
            "SELECT * FROM events WHERE run=? "
            + (
                "ORDER BY id"
                if export
                else "AND kind!='tick' ORDER BY id DESC LIMIT 30"
            ),
            r,
        )
        for e in events:
            e["payload"] = json.loads(e["payload"])
        res = response(
            dict(
                **s,
                id=r,
                events=events,
                runs=[
                    x["id"] for x in self.rows("SELECT id FROM runs ORDER BY id DESC")
                ],
                roles=ROLES,
                hosting="cloudflare",
                failed=False,
            )
        )
        if export:
            res = Response(
                await res.text(),
                headers={
                    "Content-Type": "application/json",
                    "Cache-Control": "no-store",
                    "Content-Disposition": f'attachment; filename="kise-{r}.json"',
                },
            )
        return res


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        url = urlparse(request.url)
        path = url.path
        if path == "/api/health":
            return response(
                {"simulation": True, "hosting": "cloudflare", "failed": False}
            )
        if path.startswith("/api/"):
            if request.method not in ("GET", "POST"):
                return response({}, 405)
            if request.method == "POST":
                origin = request.headers.get("origin")
                if (
                    origin != f"{url.scheme}://{url.netloc}"
                    or request.headers.get("x-kise") != "local"
                ):
                    return response({}, 403)
                if int(request.headers.get("content-length") or 0) > 4096:
                    return response({}, 413)
            cookies = dict(
                p.strip().split("=", 1)
                for p in (request.headers.get("cookie") or "").split(";")
                if "=" in p
            )
            session = cookies.get("kise_session", "")
            try:
                valid = str(uuid.UUID(session)) == session
            except ValueError:
                valid = False
            if not valid:
                session = str(uuid.uuid4())
            stub = self.env.LABS.get(self.env.LABS.idFromName(session))
            res = await stub.fetch(request)
            headers = {"Content-Type": "application/json", "Cache-Control": "no-store"}
            if not valid:
                headers["Set-Cookie"] = (
                    f"kise_session={session}; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=31536000"
                )
            if path.startswith("/api/export/"):
                headers["Content-Disposition"] = (
                    f'attachment; filename="kise-{path.split("/")[-1]}.json"'
                )
            return Response(await res.text(), status=res.status, headers=headers)
        if request.method != "GET":
            return response({}, 405)
        asset = ASSETS.get(path)
        if not asset:
            return response({}, 404)
        body, mime = asset
        return Response(
            body,
            headers={
                "Content-Type": mime,
                "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'",
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "no-cache",
            },
        )

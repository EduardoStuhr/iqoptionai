const $ = (s) => document.querySelector(s),
  money = (n) =>
    (n / 100).toLocaleString("pt-BR", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }),
  price = (n) => (n / 100000).toFixed(5);
const names = {
  IDLE: "Pronto",
  RUNNING: "Em execução",
  PAUSED: "Pausado",
  STOPPED: "Interrompido",
  FINISHED: "Finalizado",
  start: "Início",
  pause: "Pausa",
  stop: "Parada",
  resume: "Retomada",
  recover: "Recuperação",
  failure: "Falha",
};
let state,
  draft,
  selected = "",
  serial = 0,
  busy = false;
function chart() {
  if (!state) return;
  const canvas = $("canvas"),
    ctx = canvas.getContext("2d"),
    w = canvas.clientWidth,
    h = canvas.clientHeight,
    d = devicePixelRatio,
    k = +$("#period").value;
  canvas.width = w * d;
  canvas.height = h * d;
  ctx.scale(d, d);
  const bars = [],
    p = state.prices;
  for (let j = 1; j < p.length; j += k) {
    const v = p.slice(j - 1, j + k);
    bars.push([v[0], Math.max(...v), Math.min(...v), v.at(-1)]);
  }
  const low = Math.min(...p),
    high = Math.max(...p),
    dx = (w - 62) / bars.length,
    Y = (v) => 10 + ((high - v) / (high - low || 1)) * (h - 44);
  function line(x, y, u, v, c) {
    ctx.strokeStyle = c;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(u, v);
    ctx.stroke();
  }
  ctx.font = "11px monospace";
  ctx.fillStyle = "#91a2b6";
  for (let i = 0; i < 6; i++) {
    let v = low + ((high - low) * i) / 5,
      y = Y(v);
    line(0, y, w - 62, y, "#23303d");
    ctx.fillText(price(v), w - 55, y + 4);
  }
  let last;
  bars.forEach(([o, a, b, c], i) => {
    let x = (i + 0.5) * dx,
      col = c >= o ? "#55d9af" : "#fb737e";
    if (i % Math.ceil(bars.length / (w < 500 ? 4 : 7)) === 0) {
      line(x, 10, x, h - 34, "#202934");
      ctx.fillStyle = "#91a2b6";
      ctx.fillText(state.t - 360 + i * k + "s", x, h - 7);
    }
    line(x, Y(a), x, Y(b), col);
    ctx.fillStyle = col;
    ctx.fillRect(
      x - dx * 0.33,
      Y(Math.max(o, c)),
      dx * 0.66,
      Math.max(1, Math.abs(Y(o) - Y(c))),
    );
    if (i >= 7) {
      let y = Y(bars.slice(i - 7, i + 1).reduce((s, v) => s + v[3], 0) / 8);
      if (last !== undefined) line(x - dx, last, x, y, "#b79aff");
      last = y;
    }
  });
}
function render(s) {
  state = s;
  const live = ["RUNNING", "PAUSED"].includes(s.status),
    c = live || selected ? s.config : draft || s.config;
  if (!live && !selected && draft && s.id === 0 && c.asset !== s.config.asset)
    $("#asset").textContent = s.config.asset + " · prévia";
  else $("#asset").textContent = s.config.asset;
  const backend = {local: "FastAPI local", cloudflare: "Cloudflare Worker"}[s.hosting];
  if (!backend || s.config.mode !== "simulation") throw Error("Origem inválida");
  const mode = s.hosting === "local" ? "Simulação local" : "Simulação no Cloudflare";
  $("#mode").textContent = mode + " — sem conexão com a IQ Option";
  $("#health").textContent = s.failed ? "● Falha no motor do Kise" : "● Kise · " + backend + " online";
  const options =
    '<option value="">Atual</option>' +
    s.runs
      .map((id) => '<option value="' + id + '">Ensaio #' + id + "</option>")
      .join("");
  if ($("#runs").innerHTML !== options) {
    $("#runs").innerHTML = options;
    $("#runs").value = selected;
  }
  $("#play").disabled = busy || !!selected || s.failed;
  $("#play").textContent = live
    ? s.status === "RUNNING"
      ? "Ⅱ  Pausar"
      : "▷  Retomar"
    : "▷  Iniciar experimento";
  $("#stop").disabled = !live || !!selected;
  $("#runs").disabled = live && !selected;
  $("#configure").disabled = live || !!selected;
  $("#configure").textContent = draft ? "Editar próximo" : "Configurar";
  $("#status").textContent = (s.id ? "#" + s.id + " · " : "") + names[s.status];
  $("#time").textContent = "T + " + s.t + " s";
  $("#price").textContent = price(s.prices.at(-1));
  let rows = Object.entries(s.accounts),
    balance = 0,
    count = 0,
    wins = 0;
  $("tbody").innerHTML = rows
    .map(([n, a]) => {
      balance += a.balance;
      wins += a.wins;
      count += a.count;
      let diff = a.balance - s.config.capital * 100,
        p = a.position;
      return (
        "<tr><td>" +
        n +
        "</td><td>" +
        s.roles[n] +
        '</td><td title="' +
        a.reason +
        '">' +
        (p
          ? (p.direction > 0 ? "↑ Alta" : "↓ Baixa") +
            " · " +
            (p.end - s.t) +
            "s"
          : a.reason === "Limite de perda"
            ? "Bloqueado"
            : "—") +
        "</td><td>" +
        money(a.balance) +
        '</td><td class="' +
        (diff < 0 ? "down" : "up") +
        '">' +
        money(diff) +
        "</td><td>" +
        a.count +
        "</td><td>" +
        (100 * a.dd).toFixed(2) +
        "%</td></tr>"
      );
    })
    .join("");
  $("#stats").innerHTML = Object.entries({
    "Banca virtual total": "US$ " + money(balance),
    "Resultado acumulado":
      "US$ " + money(balance - rows.length * s.config.capital * 100),
    "Taxa de acerto": count ? ((wins * 100) / count).toFixed(2) + "%" : "—",
    "Operações encerradas": count,
  })
    .map(([k, v]) => '<div class="metric">' + k + "<div>" + v + "</div></div>")
    .join("");
  $("#params").innerHTML = Object.entries({
    Ambiente: mode,
    Participantes: rows.length + " carteiras",
    Payout: s.config.payout + "%",
    Expiração: s.config.expiry + " s",
    "Valor fixo": "US$ " + s.config.stake,
    "Perda diária / total": s.config.daily + "% / " + s.config.total + "%",
    "Meta por carteira": s.config.target,
  })
    .map(([k, v]) => "<div><span>" + k + "</span>" + v + "</div>")
    .join("");
  $("#download").hidden = !s.id;
  $("#download").href = "/api/export/" + s.id;
  $("#events").innerHTML =
    s.events
      .map(
        (e) =>
          '<div title="' +
          (e.payload.reason || "") +
          '"><time>' +
          new Date(e.utc).toLocaleTimeString("pt-BR") +
          "</time>" +
          e.actor +
          " · " +
          (names[e.kind] || e.kind) +
          (e.payload.gain != null ? " " + money(e.payload.gain) : "") +
          "</div>",
      )
      .join("") ||
    "<p>As decisões aparecerão aqui quando o experimento começar.</p>";
  chart();
}
async function refresh() {
  const id = ++serial;
  try {
    const r = await fetch("/api/state" + (selected ? "?run=" + selected : ""), {
      signal: AbortSignal.timeout(4000),
    });
    if (!r.ok) throw Error();
    const s = await r.json();
    if (id === serial) render(s);
  } catch {
    if (id === serial) {
      $("#health").textContent = "● Kise indisponível · dados desatualizados";
      $("#play").disabled = true;
      $("#configure").disabled = true;
    }
  }
}
async function command(action) {
  $("#error").textContent = "";
  busy = true;
  $("#play").disabled = true;
  serial++;
  try {
    const r = await fetch("/api/" + action + "/" + state.id, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Kise": "local" },
      body: action === "start" ? JSON.stringify(draft || state.config) : null,
      signal: AbortSignal.timeout(5000),
    });
    if (!r.ok) throw Error((await r.json()).detail);
    draft = null;
  } catch (e) {
    $("#error").textContent =
      e.message || "Falha de comunicação. Confira o estado.";
  } finally {
    busy = false;
    await refresh();
  }
}
const fields = {
  capital: "Banca individual (US$)",
  stake: "Entrada (US$)",
  expiry: "Expiração (s)",
  payout: "Payout (%)",
  daily: "Perda diária (%)",
  total: "Perda total (%)",
  target: "Meta por carteira",
  seed: "Semente",
};
$("#configure").onclick = () => {
  let c = draft || state.config;
  $("#fields").innerHTML =
    '<label>Ativo sintético<select name="asset"><option>EUR/USD OTC</option><option>USD/BRL OTC</option></select></label>' +
    Object.entries(fields)
      .map(
        ([k, v]) =>
          "<label>" +
          v +
          '<input required name="' +
          k +
          '" type="number" min="' +
          (k === "seed" ? 0 : 1) +
          '" value="' +
          c[k] +
          '"></label>',
      )
      .join("");
  $("form").elements.asset.value = c.asset;
  $("#checks").innerHTML = Object.keys(state.roles)
    .map(
      (n) =>
        '<label><input type="checkbox" name="traders" value="' +
        n +
        '" ' +
        (c.traders.includes(n) ? "checked" : "") +
        "> " +
        n +
        "</label>",
    )
    .join("");
  $("dialog").showModal();
};
$("form").onsubmit = (e) => {
  e.preventDefault();
  let data = new FormData(e.target);
  draft = { asset: data.get("asset"), traders: data.getAll("traders") };
  for (let k in fields) draft[k] = Number(data.get(k));
  $("dialog").close();
  render(state);
  $("#error").textContent =
    "Próximo ensaio · " +
    draft.asset +
    " · " +
    draft.traders.length +
    " carteiras · US$ " +
    draft.stake +
    " por entrada · " +
    draft.expiry +
    " s. O painel mostra o estado atual até o início.";
};
$("#close").onclick = () => $("dialog").close();
$("#runs").onchange = (e) => {
  selected = e.target.value;
  $("#error").textContent = "";
  refresh();
};
$("#play").onclick = () =>
  command({ RUNNING: "pause", PAUSED: "resume" }[state.status] || "start");
$("#stop").onclick = () => command("stop");
$("#period").onchange = chart;
window.onresize = chart;
async function poll() {
  if (!busy) await refresh();
  setTimeout(poll, 1000);
}
poll();

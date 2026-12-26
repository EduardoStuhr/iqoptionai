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
  $("#health").textContent = s.failed ? "● Falha no motor" : "● API conectada";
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
    Ambiente: "Local · fictício",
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
      $("#health").textContent = "● Sem conexão";
      $("#play").disabled = true;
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
    '<label>Ativo sintético<select name="asset"><option>EUR/USD Sintético</option><option>USD/BRL Sintético</option></select></label>' +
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
  $("dialog:not([id]) form").elements.asset.value = c.asset;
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
$("dialog:not([id]) form").onsubmit = (e) => {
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
async function refreshDatasets() {
  try {
    const r = await fetch("/api/datasets", { signal: AbortSignal.timeout(4000) });
    if (!r.ok) throw Error();
    const s = await r.json();
    $("#dataset-rows").innerHTML =
      s.datasets
        .map(
          (d) =>
            "<tr><td>" +
            d.dataset_id +
            "</td><td>" +
            d.source_name +
            "</td><td>" +
            d.source_kind +
            "</td><td>" +
            d.instrument +
            "</td><td>" +
            d.record_count +
            "</td><td>" +
            d.status +
            "</td></tr>",
        )
        .join("") ||
      '<tr><td colspan="6">Nenhum dataset importado.</td></tr>';
  } catch {
    $("#dataset-rows").innerHTML =
      '<tr><td colspan="6">Não foi possível consultar datasets.</td></tr>';
  }
}
  async function refreshJobs() {
    try {
      const r = await fetch("/api/jobs", { signal: AbortSignal.timeout(4000) });
      if (!r.ok) throw Error();
      const s = await r.json();
      $("#job-rows").innerHTML =
        s.jobs
          .map(
            (j) =>
              "<tr><td>" +
              j.job_id +
              "</td><td>" +
              j.status +
              "</td><td>" +
              j.progress +
              "%</td><td>" +
              (j.experiment_id || "—") +
              "</td><td>" +
              (j.result ? j.result.status : j.error || "—") +
              "</td></tr>",
          )
          .join("") ||
        '<tr><td colspan="5">Nenhum job criado.</td></tr>';
    } catch {
      $("#job-rows").innerHTML =
        '<tr><td colspan="5">Não foi possível consultar jobs.</td></tr>';
    }
  }
  $("#start-job").onclick = async () => {
    const datasets = await fetch("/api/datasets").then((r) => r.json());
    const dataset = datasets.datasets.find((d) => d.status === "approved");
    if (!dataset) {
      $("#error").textContent =
        "Importe um dataset aprovado antes de iniciar um experimento.";
      return;
    }
    const r = await fetch("/api/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Kise": "local" },
      body: JSON.stringify({
        spec: {
          dataset_id: dataset.dataset_id,
          hypothesis_id: "trend-description",
          hypothesis_version: "1.0",
          method_version: "descriptive-close-v1",
          seed: 42,
          training_start: "2026-01-01T00:00:00Z",
          training_end: "2026-01-01T00:01:00Z",
          validation_start: "2026-01-01T00:01:00Z",
          validation_end: "2026-01-01T00:02:30Z",
          holdout_start: "2026-01-01T00:02:30Z",
          holdout_end: "2026-01-01T00:04:00Z",
          assumptions: ["close-to-close descriptive return"],
        },
      }),
    });
    if (!r.ok) {
      $("#error").textContent = (await r.json()).detail || "Falha ao iniciar job.";
      return;
    }
    await refreshJobs();
  };
$("#import-dataset").onclick = () => $("#dataset-dialog").showModal();
$("#dataset-close").onclick = () => $("#dataset-dialog").close();
$("#dataset-form").onsubmit = async (e) => {
  e.preventDefault();
  const data = new FormData(e.target);
  const file = data.get("dataset_file");
  if (!file || !file.size) {
    $("#error").textContent = "Selecione um arquivo CSV.";
    return;
  }
  const bytes = new Uint8Array(await file.arrayBuffer());
  let binary = "";
  bytes.forEach((b) => (binary += String.fromCharCode(b)));
  const r = await fetch("/api/datasets/import", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Kise": "local" },
    body: JSON.stringify({
      filename: file.name,
      content_base64: btoa(binary),
      source_name: data.get("source_name"),
      source_kind: data.get("source_kind"),
      source_reference: data.get("source_reference") || null,
      usage_rights: data.get("usage_rights") || null,
      instrument: data.get("instrument"),
      market_type: data.get("market_type"),
      timezone: data.get("timezone"),
    }),
  });
  const result = await r.json();
  if (!r.ok) {
    $("#error").textContent = result.detail || "Falha na importação.";
    return;
  }
  $("#dataset-dialog").close();
  $("#error").textContent =
    result.status === "approved"
      ? "Dataset aprovado: " + result.dataset_id
      : "Dataset em quarentena: " + result.dataset_id;
  await refreshDatasets();
};
async function refreshAssistantStatus() {
  const label = $("#assistant-status");
  try {
    const response = await fetch("/api/assistant/status", {
      signal: AbortSignal.timeout(4000),
    });
    if (!response.ok) throw Error("Falha ao consultar o auxiliar local.");
    const status = await response.json();
    label.textContent = status.enabled
      ? "Ativo · " + status.model + " · endpoint local"
      : "Desativado · modelo local não configurado";
  } catch (error) {
    label.textContent = error.message || "Status indisponível.";
  }
}
$("#assistant-form").onsubmit = async (e) => {
  e.preventDefault();
  const data = new FormData(e.target);
  const output = $("#assistant-result");
  output.textContent = "Consultando modelo local…";
  try {
    const response = await fetch("/api/assistant", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Kise": "local" },
      body: JSON.stringify({
        task: data.get("task"),
        content: data.get("content"),
        experiment_id: data.get("experiment_id") || null,
      }),
      signal: AbortSignal.timeout(25000),
    });
    const result = await response.json();
    if (!response.ok) throw Error(result.detail || "Falha no auxiliar local.");
    output.textContent =
      result.result +
      "\n\nComentário não autoritativo · relatório não alterado · modelo " +
      result.model;
  } catch (error) {
    output.textContent = error.message || "Falha ao consultar o modelo local.";
  }
};
refreshAssistantStatus();
async function poll() {
  if (!busy) await refresh();
  await refreshDatasets();
  await refreshJobs();
  setTimeout(poll, 1000);
}
poll();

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
async function refreshHypotheses() {
  try {
    const response = await fetch("/api/hypotheses", {
      signal: AbortSignal.timeout(4000),
    });
    if (!response.ok) throw Error("Falha ao consultar o catálogo.");
    const { hypotheses } = await response.json();
    const select = $("#experiment-hypothesis");
    const previous = select.value;
    select.replaceChildren();
    hypotheses.forEach((hypothesis) => {
      const option = new Option(
        `${hypothesis.title} · ${hypothesis.hypothesis_id} v${hypothesis.hypothesis_version} · não validada`,
        `${hypothesis.hypothesis_id}|${hypothesis.hypothesis_version}`,
      );
      option.dataset.id = hypothesis.hypothesis_id;
      option.dataset.version = hypothesis.hypothesis_version;
      select.add(option);
    });
    if (hypotheses.some(
      (hypothesis) =>
        `${hypothesis.hypothesis_id}|${hypothesis.hypothesis_version}` === previous,
    )) {
      select.value = previous;
    } else if (hypotheses.length) {
      const trend = hypotheses.find(
        (hypothesis) => hypothesis.hypothesis_id === "trend-description",
      );
      select.value = trend
        ? `${trend.hypothesis_id}|${trend.hypothesis_version}`
        : `${hypotheses[0].hypothesis_id}|${hypotheses[0].hypothesis_version}`;
    }
  } catch (error) {
    $("#error").textContent = error.message || "Catálogo indisponível.";
  }
}
async function refreshDatasets(preferredDatasetId = "") {
  try {
    const r = await fetch("/api/datasets", { signal: AbortSignal.timeout(4000) });
    if (!r.ok) throw Error();
    const s = await r.json();
    const table = $("#dataset-rows");
    table.replaceChildren();
    const choices = s.datasets.filter((d) => d.status === "approved");
    const select = $("#experiment-dataset");
    const previous = select.value;
    select.replaceChildren(new Option("Selecione dataset aprovado", ""));
    choices.forEach((d) => {
      select.add(new Option(
        `${d.dataset_id} · ${d.instrument} · ${d.source_kind} · ${d.record_count} registros`,
        d.dataset_id,
      ));
      const tr = document.createElement("tr");
      [
        d.dataset_id,
        d.source_name,
        d.source_kind,
        d.instrument,
        d.record_count,
        d.status,
      ].forEach((value) => {
        const cell = document.createElement("td");
        cell.textContent = String(value);
        tr.append(cell);
      });
      table.append(tr);
    });
    const rejected = s.datasets.filter((d) => d.status !== "approved");
    rejected.forEach((d) => {
      const tr = document.createElement("tr");
      [
        d.dataset_id,
        d.source_name,
        d.source_kind,
        d.instrument,
        d.record_count,
        `${d.status} · não utilizável`,
      ].forEach((value) => {
        const cell = document.createElement("td");
        cell.textContent = String(value);
        tr.append(cell);
      });
      table.append(tr);
    });
    if (!s.datasets.length) {
      const tr = document.createElement("tr");
      const cell = document.createElement("td");
      cell.colSpan = 6;
      cell.textContent = "Nenhum dataset importado.";
      tr.append(cell);
      table.append(tr);
    }
    if (choices.some((d) => d.dataset_id === preferredDatasetId)) {
      select.value = preferredDatasetId;
      await configurePeriods(preferredDatasetId);
    } else if (choices.some((d) => d.dataset_id === previous)) {
      select.value = previous;
    } else if (choices.length === 1 && !previous) {
      select.value = choices[0].dataset_id;
      await configurePeriods(choices[0].dataset_id);
    }
  } catch {
    $("#dataset-rows").textContent = "Não foi possível consultar datasets.";
  }
}
function localInputValue(timestamp) {
  const date = new Date(timestamp);
  const pad = (value) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
}
function inputAsUtc(value) {
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) throw Error("Informe todos os períodos.");
  return date.toISOString();
}
async function configurePeriods(datasetId) {
  if (!datasetId) return;
  try {
    const r = await fetch("/api/datasets/" + encodeURIComponent(datasetId), {
      signal: AbortSignal.timeout(4000),
    });
    if (!r.ok) throw Error((await r.json()).detail || "Falha ao consultar dataset.");
    const d = await r.json();
    $("#selected-dataset-meta").textContent =
      `${d.source_name} · ${d.source_kind} · ${d.instrument} / ${d.market_type} · ${d.observation_count} observações · ${d.interval_seconds ?? "cadência indisponível"} s · ${d.timezone} · referência declarada: ${d.source_reference || "não informada"} · direitos declarados: ${d.usage_rights || "não informados"} · SHA-256 ${d.sha256} · ${d.period_start} — ${d.period_end}. Procedência declarada pelo usuário; não verificada independentemente.`;
    const first = Date.parse(d.period_start);
    const interval = d.interval_seconds;
    const exclusiveEnd = Date.parse(d.period_end) + interval * 1000;
    if (!Number.isFinite(first) || !interval || exclusiveEnd <= first) {
      throw Error("Dataset sem período/cadência utilizável.");
    }
    const cut1 = first + Math.floor((exclusiveEnd - first) / 3);
    const cut2 = first + Math.floor(((exclusiveEnd - first) * 2) / 3);
    const boundaries = {
      training_start: first,
      training_end: cut1,
      validation_start: cut1,
      validation_end: cut2,
      holdout_start: cut2,
      holdout_end: exclusiveEnd,
    };
    Object.entries(boundaries).forEach(([name, value]) => {
      $(`[name=${name}]`).value = localInputValue(value);
    });
  } catch (error) {
    $("#selected-dataset-meta").textContent =
      error.message || "Falha ao preparar períodos.";
  }
}
$("#experiment-dataset").onchange = (e) => configurePeriods(e.target.value);
$("#experiment-form").onsubmit = async (e) => {
  e.preventDefault();
  const data = new FormData(e.target);
  let spec;
  try {
    const selectedHypothesis = $("#experiment-hypothesis").selectedOptions[0];
    if (!selectedHypothesis) throw Error("Selecione uma hipótese versionada.");
    spec = {
      dataset_id: $("#experiment-dataset").value,
      hypothesis_id: selectedHypothesis.dataset.id,
      hypothesis_version: selectedHypothesis.dataset.version,
      method_version: "retrospective-forecast-v1",
      seed: 42,
      training_start: inputAsUtc(data.get("training_start")),
      training_end: inputAsUtc(data.get("training_end")),
      validation_start: inputAsUtc(data.get("validation_start")),
      validation_end: inputAsUtc(data.get("validation_end")),
      holdout_start: inputAsUtc(data.get("holdout_start")),
      holdout_end: inputAsUtc(data.get("holdout_end")),
      assumptions: ["close-to-close descriptive return"],
    };
  } catch (error) {
    $("#error").textContent = error.message || "Períodos inválidos.";
    return;
  }
  if (!spec.dataset_id) {
    $("#error").textContent = "Selecione um dataset aprovado.";
    return;
  }
  try {
    const response = await fetch("/api/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Kise": "local" },
      body: JSON.stringify({ spec }),
    });
    const result = await response.json();
    if (!response.ok) {
      $("#error").textContent = result.detail || "Falha ao iniciar experimento.";
      return;
    }
    $("#error").textContent =
      "Job " + result.job_id + " iniciado. Conclusão não comprova hipótese.";
    await refreshJobs();
  } catch (error) {
    $("#error").textContent = error.message || "Falha ao iniciar experimento.";
  }
};
async function refreshJobs() {
  try {
    const r = await fetch("/api/jobs", { signal: AbortSignal.timeout(4000) });
    if (!r.ok) throw Error();
    const s = await r.json();
    const table = $("#job-rows");
    table.replaceChildren();
    s.jobs.forEach((job) => {
      const tr = document.createElement("tr");
      const resultLabel =
        job.status === "succeeded"
          ? "Relatório retrospectivo; hipótese não validada"
          : job.error || "—";
      [
        `${job.job_id} · tentativa ${job.attempt}`,
        job.status,
        `${job.progress}%`,
        job.experiment_id || "—",
        resultLabel,
      ].forEach((value) => {
        const cell = document.createElement("td");
        cell.textContent = String(value);
        tr.append(cell);
      });
      const actions = document.createElement("td");
      if (job.result) {
        const button = document.createElement("button");
        button.textContent = "Ver relatório";
        button.onclick = () => {
          $("#report-content").textContent = JSON.stringify(job.result, null, 2);
        };
        actions.append(button);
      }
      if (job.status === "queued" || job.status === "running") {
        const button = document.createElement("button");
        button.textContent = "Cancelar";
        button.onclick = async () => {
          button.disabled = true;
          try {
            const response = await fetch(
              `/api/jobs/${encodeURIComponent(job.job_id)}/cancel`,
              { method: "POST", headers: { "X-Kise": "local" } },
            );
            if (!response.ok) {
              $("#error").textContent =
                (await response.json()).detail || "Falha ao cancelar job.";
            }
          } catch (error) {
            $("#error").textContent =
              error.message || "Falha de comunicação ao cancelar job.";
          } finally {
            await refreshJobs();
          }
        };
        actions.append(button);
      }
      if (job.status === "failed" || job.status === "cancelled") {
        const button = document.createElement("button");
        button.textContent = "Tentar novamente";
        button.onclick = async () => {
          button.disabled = true;
          try {
            const response = await fetch(
              `/api/jobs/${encodeURIComponent(job.job_id)}/retry`,
              { method: "POST", headers: { "X-Kise": "local" } },
            );
            const result = await response.json();
            if (!response.ok) {
              $("#error").textContent =
                result.detail || "Falha ao repetir o job.";
              return;
            }
            $("#error").textContent =
              `Tentativa ${result.attempt} iniciada com a configuração original.`;
          } catch (error) {
            $("#error").textContent =
              error.message || "Falha de comunicação ao repetir o job.";
          } finally {
            await refreshJobs();
          }
        };
        actions.append(button);
      }
      tr.append(actions);
      table.append(tr);
    });
    if (!s.jobs.length) {
      const tr = document.createElement("tr");
      const cell = document.createElement("td");
      cell.colSpan = 6;
      cell.textContent = "Nenhum job criado.";
      tr.append(cell);
      table.append(tr);
    }
  } catch {
    $("#job-rows").textContent = "Não foi possível consultar jobs.";
  }
}
$("#import-dataset").onclick = () => $("#dataset-dialog").showModal();
$("#demo-dataset").onclick = async () => {
  const button = $("#demo-dataset");
  button.disabled = true;
  $("#error").textContent = "";
  try {
    const response = await fetch("/api/datasets/demo", {
      method: "POST",
      headers: { "X-Kise": "local" },
      signal: AbortSignal.timeout(10000),
    });
    const result = await response.json();
    if (!response.ok) throw Error(result.detail || "Falha ao carregar demonstração.");
    $("#error").textContent =
      `Fixture sintética ${result.dataset_id} preparada (${result.record_count} registros); selecione períodos e hipótese e inicie o job.`;
    await refreshDatasets(result.dataset_id);
  } catch (error) {
    $("#error").textContent =
      error.message || "Falha ao carregar demonstração sintética.";
  } finally {
    button.disabled = false;
  }
};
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
    label.textContent = !status.enabled
      ? "Desativado · modelo local não configurado"
      : status.available
        ? "Disponível · " + status.model + " · endpoint local"
        : status.reason === "model_unavailable"
          ? "Configurado · modelo não encontrado no serviço local"
          : status.reason === "invalid_response"
            ? "Configurado · resposta de disponibilidade inválida"
            : "Configurado · serviço local indisponível";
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
refreshHypotheses();
async function poll() {
  if (!busy) await refresh();
  await refreshDatasets();
  await refreshJobs();
  setTimeout(poll, 1000);
}
poll();

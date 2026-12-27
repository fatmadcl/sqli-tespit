"use strict";
// SQLi Kalkanı arayüzü: dört ekran, tek sayfa. Sorgu metinleri saldırı dizesi
// içerebildiği için DOM'a yalnızca textContent ile yazılır (innerHTML kullanılmaz).

const API = "/api";
const LEVELS = ["Yok", "Düşük", "Orta", "Yüksek", "Kritik"];
// Doğrulanmış kategorik palet (model sırası sabit; renk modele bağlı, sıralamaya değil)
const MODEL_COLORS = { logreg: "#257de0", linsvm: "#f47230", nb: "#00b894", rf: "#f2a600" };
const ICON_ATTACK = '<svg viewBox="0 0 24 24"><path fill="currentColor" d="M12 2 1 21h22L12 2Zm0 4.5L19.5 19h-15L12 6.5ZM11 10v4h2v-4h-2Zm0 6v2h2v-2h-2Z"/></svg>';
const ICON_SAFE = '<svg viewBox="0 0 24 24"><path fill="currentColor" d="M12 2 4 5v6c0 5 3.4 9.6 8 11 4.6-1.4 8-6 8-11V5l-8-3Zm-1.2 14.2-3.5-3.5 1.4-1.4 2.1 2.1 4.9-4.9 1.4 1.4-6.3 6.3Z"/></svg>';

const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];

function el(tag, attrs = {}, ...children) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v;
    else if (k === "text") n.textContent = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) n.setAttribute(k, v);
  }
  for (const c of children.flat()) if (c != null) n.append(c instanceof Node ? c : document.createTextNode(String(c)));
  return n;
}

const pct = (x, d = 1) => `%${(x * 100).toFixed(d).replace(".", ",")}`;
const num = (x, d = 4) => Number(x).toFixed(d).replace(".", ",");

async function api(path, opts = {}) {
  const res = await fetch(API + path, { headers: { "Content-Type": "application/json" }, ...opts });
  if (!res.ok) {
    let msg = res.statusText;
    try { const j = await res.json(); msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch {}
    throw new Error(`${res.status} ${msg}`);
  }
  return res.json();
}

function toast(msg) {
  const t = $("#toast"); t.textContent = msg; t.classList.add("show");
  clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.remove("show"), 2600);
}

function pill(isSqli) {
  return el("span", { class: `pill ${isSqli ? "attack" : "safe"}` },
    el("span", { class: "ic", text: isSqli ? "▲" : "✓" }), isSqli ? "SQLi var" : "Güvenli");
}
const lvlTag = (lvl) => el("span", { class: `lvl-tag l${lvl}`, text: LEVELS[lvl] });

// ------------------------------------------------------------- sekmeler
function show(screen) {
  $$(".tab").forEach((t) => { const on = t.dataset.screen === screen; t.classList.toggle("active", on); t.setAttribute("aria-selected", on); });
  $$(".screen").forEach((s) => s.classList.toggle("active", s.id === `screen-${screen}`));
  if (screen === "perf") loadPerformance();
  if (screen === "history") loadHistory();
  history.replaceState(null, "", `#${screen}`);
}
$$(".tab").forEach((t) => t.addEventListener("click", () => show(t.dataset.screen)));
$$("[data-goto]").forEach((b) => b.addEventListener("click", () => show(b.dataset.goto)));

// ------------------------------------------------------------- 4.1 Girdi Analiz
const input = $("#queryInput");
const wrap = $("#inputWrap");
let qcTimer = null, qcSeq = 0, lastLevel = 0;

function setLive(state) {
  const live = $("#liveState");
  live.className = "live-state" + (state ? ` lvl-${state.danger_level}` : "");
  wrap.classList.remove("lvl-0", "lvl-1", "lvl-2", "lvl-3", "lvl-4");
  const sig = $("#liveSignals"); sig.replaceChildren();
  if (!state) {
    $("#liveLabel").textContent = "Girdi bekleniyor";
    $("#liveMeter").style.width = "0"; $("#liveProb").textContent = "—"; $("#liveTime").textContent = "";
    lastLevel = 0; return;
  }
  wrap.classList.add(`lvl-${state.danger_level}`);
  const label = state.is_sqli ? `Tehlike: ${state.danger_label}` : (state.danger_level ? "Şüpheli kalıp var" : "Güvenli görünüyor");
  $("#liveLabel").textContent = label;
  const colors = ["var(--good)", "var(--warning)", "var(--serious)", "var(--critical)", "var(--critical)"];
  $("#liveMeter").style.width = `${Math.max(2, state.probability * 100)}%`;
  $("#liveMeter").style.background = colors[state.danger_level];
  $("#liveProb").textContent = `SQLi olasılığı ${pct(state.probability)}`;
  state.signals.forEach((s) => sig.append(el("span", { class: "chip warn", text: s })));
  $("#liveTime").textContent = `${num(state.elapsed_ms, 1)} ms`;
  // Tehlike seviyesi "Orta" veya üstüne çıktığı anda titreşim efekti
  if (state.danger_level >= 2 && state.danger_level > lastLevel) {
    wrap.classList.remove("shake"); void wrap.offsetWidth; wrap.classList.add("shake");
    if (navigator.vibrate) navigator.vibrate(120);
  }
  lastLevel = state.danger_level;
}

async function quickCheck() {
  const q = input.value;
  const seq = ++qcSeq;
  if (!q.trim()) { setLive(null); return; }
  try {
    const r = await api("/quick-check", { method: "POST", body: JSON.stringify({ query: q }) });
    if (seq === qcSeq) setLive(r); // eski yanıtlar yeni girdinin üzerine yazmasın
  } catch (e) { if (seq === qcSeq) $("#liveLabel").textContent = `Hata: ${e.message}`; }
}

input.addEventListener("input", () => {
  $("#analyzeBtn").disabled = !input.value.trim();
  clearTimeout(qcTimer);
  qcTimer = setTimeout(quickCheck, 220);
});
input.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.ctrlKey && input.value.trim()) runAnalysis(); });
$("#analyzeBtn").addEventListener("click", runAnalysis);

async function runAnalysis() {
  const btn = $("#analyzeBtn");
  btn.disabled = true; btn.textContent = "Analiz ediliyor…";
  try {
    const r = await api("/analyze", { method: "POST", body: JSON.stringify({ query: input.value }) });
    renderResult(r);
    show("result");
  } catch (e) { toast(`Analiz başarısız: ${e.message}`); }
  finally { btn.disabled = !input.value.trim(); btn.textContent = "Tam Analizi Başlat"; }
}

async function loadExamples() {
  const box = $("#examples");
  const { examples } = await api("/examples");
  examples.forEach((ex) => box.append(el("button", {
    class: "example", title: ex.query, text: ex.query,
    onclick: () => { input.value = ex.query; input.dispatchEvent(new Event("input")); input.focus(); },
  })));
}

// ------------------------------------------------------------- 4.2 Analiz Sonuç
function renderResult(r) {
  $("#resultEmpty").hidden = true; $("#resultBody").hidden = false;
  const v = $("#verdict");
  v.className = `verdict ${r.is_sqli ? "attack" : "safe"}`;
  $("#verdictIcon").innerHTML = r.is_sqli ? ICON_ATTACK : ICON_SAFE; // sabit SVG, kullanıcı verisi değil
  $("#verdictTitle").textContent = r.is_sqli ? "SQL Injection saldırısı tespit edildi" : "Saldırı tespit edilmedi";
  $("#verdictSub").textContent = r.query.length > 160 ? r.query.slice(0, 160) + "…" : r.query;

  $("#confValue").textContent = pct(r.confidence);
  $("#confMeter").style.width = `${r.confidence * 100}%`;
  $("#confNote").textContent = `Model "${r.is_sqli ? "SQLi" : "normal"}" kararına ${pct(r.confidence)} güveniyor (SQLi olasılığı ${pct(r.probability, 2)}).`;

  const sc = $("#severityScale"); sc.replaceChildren();
  LEVELS.forEach((l, i) => sc.append(el("div", { class: `sev s${i}${i === r.danger_level ? " on" : ""}`, text: l })));
  const maxSig = Math.max(0, ...r.details.signatures.map((s) => s.severity));
  $("#severityNote").textContent = r.danger_level === 0
    ? "Model saldırı görmüyor ve dikkat çekici bir imza yok."
    : r.is_sqli
      ? (maxSig > 0 && maxSig >= r.danger_level
          ? `Seviye, eşleşen en ciddi imzadan (${LEVELS[maxSig]}) belirlendi.`
          : `Seviye, model olasılığından (${pct(r.probability)}) belirlendi.`)
      : "Model saldırı demiyor ama sorguda şüpheli bir kalıp var; dikkatle incelenmeli.";

  const meta = $("#resultMeta"); meta.replaceChildren();
  [["Kayıt no", `#${r.id}`], ["Zaman", r.created_at.replace("T", " ")], ["Model", r.model],
   ["Süre", `${num(r.details.elapsed_ms, 2)} ms`], ["Uzunluk", `${r.query.length} karakter`]]
    .forEach(([k, val]) => meta.append(el("dt", { text: k }), el("dd", { text: val })));

  const hl = $("#highlighted"); hl.replaceChildren();
  const segs = r.details.explanation.segments;
  segs.forEach((s) => hl.append(s.suspicious ? el("mark", { title: `katkı ${num(s.score, 3)}`, text: s.text }) : document.createTextNode(s.text)));
  if (!segs.some((s) => s.suspicious)) hl.append(el("div", { class: "muted small", text: "\nModel saldırı demediği için şüpheli bölge işaretlenmedi." }));

  const ng = $("#topNgrams"); ng.replaceChildren();
  const top = r.details.explanation.top_ngrams;
  if (!top.length) ng.append(el("span", { class: "muted small", text: "SQLi yönünde katkı veren n-gram yok." }));
  top.forEach((g) => ng.append(el("span", { class: "chip mono", title: `ağırlık ${g.weight}`, text: `“${g.ngram}”  +${num(g.weight, 3)}` })));

  const st = $("#sigTable"); st.replaceChildren();
  const sigs = r.details.signatures;
  if (!sigs.length) { st.append(el("p", { class: "muted small", text: "Hiçbir kural imzası eşleşmedi." })); return; }
  const tbody = el("tbody");
  sigs.sort((a, b) => b.severity - a.severity).forEach((s) => tbody.append(el("tr", {},
    el("td", {}, el("strong", { text: s.category })), el("td", { text: s.description }),
    el("td", { class: "q", title: s.matches.join("  |  "), text: s.matches.join("  |  ") }),
    el("td", {}, lvlTag(s.severity)))));
  st.append(el("div", { class: "table-scroll" }, el("table", { class: "data" },
    el("thead", {}, el("tr", {}, ["Teknik", "Açıklama", "Eşleşen kısım", "Ciddiyet"].map((h) => el("th", { text: h })))), tbody)));
}

// ------------------------------------------------------------- 4.3 Model Performans
let perfLoaded = false;
const charts = {};
async function loadPerformance() {
  if (perfLoaded) return;
  try {
    const m = await api("/models/metrics");
    perfLoaded = true;
    renderPerformance(m);
  } catch (e) { toast(`Metrikler alınamadı: ${e.message}`); }
}

function renderPerformance(m) {
  const keys = Object.keys(m.models);
  const R = m.models, best = R[m.best_model];
  $("#bestCard").replaceChildren(
    el("div", { class: "best-title" }, el("span", { class: "badge", text: "EN İYİ MODEL" }), best.name),
    el("p", { text: m.best_reason }),
    el("p", { class: "muted small", text: `Seçim kuralı: 5 katlı çapraz doğrulamada en yüksek ortalama F1. Bir standart sapma içinde kalan modeller arasında canlı servis için en hızlı olan tercih edilir. Eğitim: ${m.n_train.toLocaleString("tr-TR")} örnek, test: ${m.n_test.toLocaleString("tr-TR")} örnek.` }),
  );
  $("#perfInfo").textContent = "Test kümesi değerleri; en iyi değer altı çizili.";

  const cols = [
    ["CV F1", (r) => r.cv.f1.mean, (r) => `${num(r.cv.f1.mean)} ± ${num(r.cv.f1.std)}`, "max"],
    ["Accuracy", (r) => r.test.accuracy, null, "max"], ["Precision", (r) => r.test.precision, null, "max"],
    ["Recall", (r) => r.test.recall, null, "max"], ["F1", (r) => r.test.f1, null, "max"],
    ["ROC-AUC", (r) => r.test.roc_auc, null, "max"], ["PR-AUC", (r) => r.test.pr_auc, null, "max"],
    ["FP", (r) => r.test.fp, (r) => r.test.fp, "min"], ["FN", (r) => r.test.fn, (r) => r.test.fn, "min"],
    ["Gecikme (ms)", (r) => r.latency_ms, (r) => num(r.latency_ms, 2), "min"],
    ["Eğitim (s)", (r) => r.fit_seconds, (r) => num(r.fit_seconds, 1), "min"],
  ];
  const head = el("tr", {}, el("th", { text: "Model" }), cols.map(([h]) => el("th", { class: "num", text: h })));
  const body = el("tbody");
  keys.forEach((k) => {
    const r = R[k];
    body.append(el("tr", { class: k === m.best_model ? "best-row" : "" },
      el("td", {}, el("span", { style: `display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:7px;background:${MODEL_COLORS[k]}` }), r.name),
      cols.map(([, get, fmt, dir]) => {
        const vals = keys.map((kk) => get(R[kk]));
        const target = dir === "max" ? Math.max(...vals) : Math.min(...vals);
        const txt = fmt ? fmt(r) : num(get(r));
        return el("td", { class: "num" }, get(r) === target ? el("span", { class: "best-max", text: txt }) : txt);
      })));
  });
  $("#perfTable").replaceChildren(el("thead", {}, head), body);

  Chart.defaults.font.family = "'Segoe UI', system-ui, sans-serif";
  Chart.defaults.color = "#5f6670";
  const grid = { color: "#e7e7e7" };
  const names = keys.map((k) => R[k].name);
  const bar = { borderRadius: 4, borderSkipped: "start", borderColor: "#ffffff", borderWidth: 2 };
  Object.values(charts).forEach((c) => c.destroy());

  const metrics = [["Precision", "precision"], ["Recall", "recall"], ["F1", "f1"], ["PR-AUC", "pr_auc"]];
  charts.metric = new Chart($("#metricChart"), {
    type: "bar",
    data: { labels: metrics.map(([l]) => l), datasets: keys.map((k) => ({ label: R[k].name, data: metrics.map(([, f]) => R[k].test[f]), backgroundColor: MODEL_COLORS[k], ...bar })) },
    options: { maintainAspectRatio: false, scales: { y: { min: 0.85, max: 1, grid }, x: { grid: { display: false } } },
      plugins: { legend: { position: "bottom" }, tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${num(c.raw)}` } } } },
  });
  charts.error = new Chart($("#errorChart"), {
    type: "bar",
    data: { labels: names, datasets: [
      { label: "FP (yanlış alarm)", data: keys.map((k) => R[k].test.fp), backgroundColor: "#6a4ce2", ...bar },
      { label: "FN (kaçırılan saldırı)", data: keys.map((k) => R[k].test.fn), backgroundColor: "#ec4647", ...bar }] },
    options: { maintainAspectRatio: false, scales: { y: { type: "logarithmic", grid, title: { display: true, text: "adet (log ölçek)" } }, x: { grid: { display: false } } },
      plugins: { legend: { position: "bottom" } } },
  });
  charts.cv = new Chart($("#cvChart"), {
    type: "bar",
    data: { labels: names, datasets: [{ label: "CV F1 ortalaması", data: keys.map((k) => R[k].cv.f1.mean), backgroundColor: keys.map((k) => MODEL_COLORS[k]), ...bar, barPercentage: 0.5 }] },
    options: { maintainAspectRatio: false, scales: { y: { min: 0.92, max: 1, grid }, x: { grid: { display: false } } },
      plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => { const r = R[keys[c.dataIndex]]; return `F1 ${num(r.cv.f1.mean)} ± ${num(r.cv.f1.std)}`; } } } } },
    plugins: [{ id: "errbars", afterDatasetsDraw(chart) {
      const { ctx, scales: { y } } = chart; const meta = chart.getDatasetMeta(0);
      ctx.save(); ctx.strokeStyle = "#191919"; ctx.lineWidth = 2;
      meta.data.forEach((b, i) => { const r = R[keys[i]].cv.f1; const top = y.getPixelForValue(r.mean + r.std), bot = y.getPixelForValue(r.mean - r.std);
        ctx.beginPath(); ctx.moveTo(b.x, top); ctx.lineTo(b.x, bot); ctx.moveTo(b.x - 7, top); ctx.lineTo(b.x + 7, top); ctx.moveTo(b.x - 7, bot); ctx.lineTo(b.x + 7, bot); ctx.stroke(); });
      ctx.restore(); } }],
  });
  charts.latency = new Chart($("#latencyChart"), {
    type: "bar",
    data: { labels: names, datasets: [{ label: "ms / sorgu", data: keys.map((k) => R[k].latency_ms), backgroundColor: keys.map((k) => MODEL_COLORS[k]), ...bar, borderSkipped: "left" }] },
    options: { indexAxis: "y", maintainAspectRatio: false, scales: { x: { grid, beginAtZero: true }, y: { grid: { display: false } } },
      plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => `${num(c.raw, 2)} ms` } } } },
  });

  const ab = m.ablation || [];
  const at = $("#ablationTable");
  if (!ab.length) { at.replaceChildren(el("tbody", {}, el("tr", {}, el("td", { text: "Ablasyon sonucu yok (notebook 02 çalıştırılmamış)." })))); return; }
  at.replaceChildren(
    el("thead", {}, el("tr", {}, ["Model", "Test kümesi", "F1", "Precision", "Recall", "FP", "FN"].map((h, i) => el("th", { class: i > 1 ? "num" : "", text: h })))),
    el("tbody", {}, ab.map((a) => el("tr", {}, el("td", { text: a.Model }), el("td", { text: a.Test }),
      el("td", { class: "num", text: num(a.F1) }), el("td", { class: "num", text: num(a.Precision) }),
      el("td", { class: "num", text: num(a.Recall) }), el("td", { class: "num", text: a.FP }), el("td", { class: "num", text: a.FN }))))
  );
}

// ------------------------------------------------------------- 4.4 Analiz Geçmişi
let histFilter = "all", histTimer = null;
$("#histSearch").addEventListener("input", () => { clearTimeout(histTimer); histTimer = setTimeout(loadHistory, 200); });
$$(".seg-btn").forEach((b) => b.addEventListener("click", () => {
  histFilter = b.dataset.filter;
  $$(".seg-btn").forEach((x) => x.classList.toggle("active", x === b));
  loadHistory();
}));

async function loadHistory() {
  const q = $("#histSearch").value.trim();
  let data;
  try { data = await api(`/history?q=${encodeURIComponent(q)}&result=${histFilter}`); }
  catch (e) { toast(`Geçmiş alınamadı: ${e.message}`); return; }
  $("#histCounts").textContent = `Toplam ${data.total} kayıt (${data.total_sqli} SQLi, ${data.total_safe} güvenli) · gösterilen: ${data.returned}`;
  $("#histEmpty").hidden = data.items.length > 0;
  $("#histEmpty").textContent = data.total === 0 ? "Henüz analiz yapılmadı." : "Aramaya / filtreye uyan kayıt yok.";
  const tbody = el("tbody");
  data.items.forEach((it) => tbody.append(el("tr", { onclick: () => { renderResult(it); show("result"); }, title: "Sonucu göster" },
    el("td", { class: "num", text: `#${it.id}` }),
    el("td", { text: it.created_at.replace("T", " ") }),
    el("td", { class: "q", text: it.query }),
    el("td", {}, pill(it.is_sqli)),
    el("td", { class: "num", text: pct(it.confidence) }),
    el("td", {}, lvlTag(it.danger_level)),
    el("td", {}, el("button", { class: "btn small", title: "Bu kaydı sil", text: "Sil", onclick: async (e) => {
      e.stopPropagation();
      await api(`/history/${it.id}`, { method: "DELETE" }); toast(`#${it.id} silindi`); loadHistory();
    } })))));
  $("#histTable").replaceChildren(
    data.items.length ? el("thead", {}, el("tr", {}, ["No", "Zaman", "Sorgu", "Sonuç", "Güven", "Tehlike", ""].map((h) => el("th", { text: h })))) : "",
    tbody);
}

$("#clearHist").addEventListener("click", async () => {
  const d = await api("/history?limit=1");
  if (!d.total) { toast("Geçmiş zaten boş"); return; }
  $("#confirmText").textContent = `${d.total} kayıt kalıcı olarak silinecek. Bu işlem geri alınamaz.`;
  const dlg = $("#confirmDlg");
  dlg.returnValue = "";
  dlg.showModal();
  dlg.addEventListener("close", async () => {
    if (dlg.returnValue !== "ok") return;
    const r = await api("/history", { method: "DELETE" });
    toast(`${r.deleted} kayıt silindi`); loadHistory();
  }, { once: true });
});

// ------------------------------------------------------------- başlangıç
(async function init() {
  try {
    const h = await api("/health");
    $("#apiStatus").textContent = `Servis çalışıyor · ${h.model}`; $("#apiStatus").className = "status ok";
  } catch { $("#apiStatus").textContent = "Servise ulaşılamıyor"; $("#apiStatus").className = "status err"; }
  loadExamples().catch(() => {});
  const start = location.hash.slice(1);
  if (["input", "result", "perf", "history"].includes(start)) show(start);
})();

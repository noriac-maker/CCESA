"use strict";
/* ============ utilidades ============ */
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (n, d = 1) => n == null ? "—" : Number(n).toFixed(d);
const cls = v => String(v || "").replace(/[\s_]+/g, m => m === " " ? "" : m);
const pill = (v, t) => `<span class="pill ${cls(v)}">${esc(t ?? String(v).replace(/_/g, " "))}</span>`;
const tc = s => String(s || "").toLowerCase().replace(/(^|\s)\S/g, m => m.toUpperCase());
const iniciales = n => String(n || "?").split(/\s+/).slice(0, 2).map(x => x[0]).join("").toUpperCase();
const fdate = s => { if (!s) return ""; const [y, m, d] = String(s).slice(0, 10).split("-"); return d ? `${d}/${m}/${y}` : s; };
const colNota = n => n == null ? "var(--mut)" : n < 70 ? "var(--bad)" : n < 85 ? "#F59E0B" : "var(--ok)";
const nivCol = { Deficiente: "var(--bad)", Aceptable: "#F59E0B", Excelente: "var(--ok)" };
const ICO = {
  home: '<path d="M3 11l9-8 9 8"/><path d="M5 10v10h14V10"/>', users: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c0-3.6 2.9-6 6.5-6s6.5 2.4 6.5 6"/><path d="M16 4.5a3.5 3.5 0 010 7M18 14c2.2.6 3.5 2.5 3.5 6"/>',
  chart: '<path d="M4 20V11M10 20V4M16 20v-6M22 20H2"/>', plus: '<path d="M12 5v14M5 12h14"/>', inbox: '<path d="M4 13l3-8h10l3 8v6H4z"/><path d="M4 13h5l1 2h4l1-2h5"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>', file: '<path d="M14 3H7a2 2 0 00-2 2v14a2 2 0 002 2h10a2 2 0 002-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>', up: '<path d="M12 16V4M7 9l5-5 5 5M4 20h16"/>', out: '<path d="M9 4H5a2 2 0 00-2 2v12a2 2 0 002 2h4M16 8l4 4-4 4M20 12H9"/>',
  left: '<path d="M15 6l-6 6 6 6"/>', search: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>', moon: '<path d="M21 13A9 9 0 1111 3a7 7 0 0010 10z"/>',
  alert: '<path d="M12 3l10 18H2z"/><path d="M12 10v5M12 18h.01"/>', check: '<path d="M5 12l5 5 9-10"/>', trash: '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>'
};
const ico = n => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${ICO[n] || ""}</svg>`;
const S = { user: null, rol: null, auth: true, meta: null, theme: null };
let RT = 0, TOAST;

async function api(path, body) {
  const r = await fetch(path, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const j = await r.json().catch(() => ({ error: "Respuesta inválida del servidor" }));
  if (r.status === 401 && path !== "/api/login") { S.user = null; vLogin(); throw new Error("Sesión expirada"); }
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
function toast(m, err) { clearTimeout(TOAST); $$(".toast").forEach(e => e.remove()); const d = document.createElement("div"); d.className = "toast" + (err ? " err" : ""); d.textContent = m; document.body.appendChild(d); TOAST = setTimeout(() => d.remove(), err ? 6500 : 3200); }
/* Descargas de reportes: con fetch, para mostrar el error del servidor en vez de guardar un JSON como «descarga fallida». */
document.addEventListener("click", async e => {
  const a = e.target.closest && e.target.closest('a[download][href^="/api/reporte."]'); if (!a || e.button || e.ctrlKey || e.metaKey || e.shiftKey) return;
  e.preventDefault(); if (a.dataset.bajando) return; a.dataset.bajando = "1"; toast("Generando el informe…");
  try {
    const r = await fetch(a.getAttribute("href"));
    if (r.status === 401) { S.user = null; vLogin(); throw new Error("tu sesión expiró; vuelve a ingresar y descárgalo de nuevo"); }
    if (!r.ok) { const j = await r.json().catch(() => ({})); throw new Error(j.error || `el servidor respondió ${r.status}`); }
    const m = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(r.headers.get("Content-Disposition") || ""), nom = m ? decodeURIComponent(m[1]) : a.getAttribute("href").split("?")[0].split("/").pop();
    const url = URL.createObjectURL(await r.blob()), x = document.createElement("a"); x.href = url; x.download = nom; document.body.appendChild(x); x.click(); x.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60000); toast("Informe descargado: " + nom);
  } catch (er) { toast("No se pudo generar el informe: " + er.message, 1); } finally { delete a.dataset.bajando; }
});
function modal(html) { const m = document.createElement("div"); m.className = "mask"; m.innerHTML = `<div class="modal">${html}</div>`; m.onclick = e => { if (e.target === m) m.remove(); }; document.body.appendChild(m); return m; }
const view = h => { const v = $("#view"); if (v) { v.innerHTML = h; window.scrollTo(0, 0); } };
const skel = () => `<div class="grid g3"><div class="card"><div class="sk" style="width:60%"></div><div class="sk mt" style="height:34px"></div></div><div class="card"><div class="sk" style="width:50%"></div><div class="sk mt" style="height:34px"></div></div><div class="card"><div class="sk" style="width:70%"></div><div class="sk mt" style="height:34px"></div></div></div>`;
const volver = (href, txt) => `<a class="back" href="${href}">${ico("left")} ${txt}</a>`;

/* ============ gráficos ============ */
function gauge(n, etq) {
  const v = Math.max(0, Math.min(100, n || 0)), arco = "M10 64A50 50 0 0 1 110 64";
  return `<svg class="gauge" viewBox="0 0 120 78" role="img" aria-label="Nota ${fmt(n)}"><path d="${arco}" fill="none" stroke="var(--line)" stroke-width="11" stroke-linecap="round"/><path d="${arco}" fill="none" stroke="${colNota(n)}" stroke-width="11" stroke-linecap="round" pathLength="100" stroke-dasharray="${v} 100"/><text x="60" y="58" text-anchor="middle" font-size="26" font-weight="800" fill="var(--ink)">${n == null ? "—" : fmt(n)}</text><text x="60" y="74" text-anchor="middle" font-size="8" fill="var(--mut)">${esc(etq || "")}</text></svg>`;
}
function donut(segs) {
  let off = 25;
  const c = segs.map(([v, col]) => { const s = `<circle cx="21" cy="21" r="15.9155" fill="none" stroke="${col}" stroke-width="6" stroke-dasharray="${v} ${100 - v}" stroke-dashoffset="${off}"/>`; off -= v; return s; }).join("");
  return `<svg class="donut" viewBox="0 0 42 42"><circle cx="21" cy="21" r="15.9155" fill="none" stroke="var(--line)" stroke-width="6"/>${c}</svg>`;
}
function hbars(items, { max = 100, suf = "%" } = {}) {
  return items.map(i => `<div class="hb"><span title="${esc(i.label)}">${esc(i.label)}${i.sub ? ` <small>${esc(i.sub)}</small>` : ""}</span><div class="bar"><i style="width:${Math.max(0, Math.min(100, i.value / max * 100))}%;background:${i.color || "var(--brand)"}"></i></div><b>${fmt(i.value)}${suf}</b></div>`).join("") || '<div class="empty">Sin datos</div>';
}
let GID = 0;
function linea(pts) {
  if (!pts.length) return '<div class="empty">Sin datos</div>';
  const id = "g" + (++GID), W = 560, H = 210, p = 34, ys = pts.map(x => x.y);
  const lo = Math.max(0, Math.floor((Math.min(...ys, 70) - 6) / 5) * 5), hi = Math.min(100, Math.ceil((Math.max(...ys, 85) + 3) / 5) * 5);
  const X = i => p + (pts.length === 1 ? (W - 2 * p) / 2 : i * (W - 2 * p) / (pts.length - 1)), Y = v => H - 30 - (v - lo) / (hi - lo || 1) * (H - 54);
  const ref = [[70, "var(--bad)"], [85, "var(--ok)"]].filter(([v]) => v > lo && v < hi).map(([v, c]) => `<line x1="${p}" x2="${W - p + 10}" y1="${Y(v)}" y2="${Y(v)}" stroke="${c}" stroke-dasharray="4 4" opacity=".55"/><text x="${p - 6}" y="${Y(v) + 4}" text-anchor="end" font-size="10.5" fill="var(--mut)">${v}</text>`).join("");
  const d = pts.map((x, i) => `${i ? "L" : "M"}${X(i)},${Y(x.y)}`).join(" ");
  const area = `${d} L${X(pts.length - 1)},${H - 30} L${X(0)},${H - 30} Z`;
  const every = Math.ceil(pts.length / 6);
  const dots = pts.map((x, i) => `<circle cx="${X(i)}" cy="${Y(x.y)}" r="4.5" fill="var(--card)" stroke="${colNota(x.y)}" stroke-width="2.5"><title>${esc(x.t || x.x)}: ${fmt(x.y)}</title></circle>${pts.length <= 8 ? `<text x="${X(i)}" y="${Y(x.y) - 10}" text-anchor="middle" font-size="11" font-weight="700" fill="var(--ink)">${fmt(x.y, 0)}</text>` : ""}${i % every === 0 ? `<text x="${X(i)}" y="${H - 9}" text-anchor="middle" font-size="10.5" fill="var(--mut)">${esc(x.x)}</text>` : ""}`).join("");
  return `<svg viewBox="0 0 ${W} ${H}" width="100%" role="img"><defs><linearGradient id="${id}" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#F08012" stop-opacity=".28"/><stop offset="1" stop-color="#F08012" stop-opacity="0"/></linearGradient></defs>${ref}<path d="${area}" fill="url(#${id})"/><path d="${d}" fill="none" stroke="var(--brand)" stroke-width="2.8" stroke-linejoin="round"/>${dots}</svg>`;
}
const nivelLeyenda = d => `<div class="leg">${[["Deficiente", d.pct_deficiente], ["Aceptable", d.pct_aceptable], ["Excelente", d.pct_excelente]].map(([k, v]) => `<span><span class="dot" style="background:${nivCol[k]}"></span>${k} <b>${v}%</b></span>`).join("")}</div>`;
const nivelDonut = d => donut([[d.pct_deficiente, nivCol.Deficiente], [d.pct_aceptable, nivCol.Aceptable], [d.pct_excelente, nivCol.Excelente]]);

/* ============ ASESOR (perfil e historial) ============ */
async function vAsesor(ctx, id) {
  const d = await api("/api/asesor/" + id); if (!ctx.ok()) return;
  const a = d.asesor, dif = d.nota != null && d.equipo != null ? d.nota - d.equipo : null;
  view(`${esSup() ? volver("#/asesores", "Asesores") : ""}
   <div class="card"><div class="row" style="gap:18px;align-items:center"><div class="av ${d.nivel || "nn"}" style="width:64px;height:64px;font-size:22px;border-radius:18px">${esc(iniciales(a.nombre))}</div>
    <div style="flex:1;min-width:200px"><h1 style="margin:0">${esc(tc(a.nombre))}</h1><div class="mini">Supervisor: ${esc(tc(a.supervisor || "—"))} · DNI ${esc(a.dni || "—")}</div><div class="row" style="margin-top:8px">${d.nivel ? pill(d.nivel) : ""}${d.muestra_pequena ? pill("warn", "muestra pequeña") : ""}</div></div>
    ${gauge(d.nota, "nota promedio")}</div></div>
   ${d.muestra_pequena ? `<div class="banner w mt">${ico("alert")}<div>Este asesor tiene solo <b>${d.n}</b> venta(s) auditada(s) (mínimo recomendado: ${d.min_muestra}). Úsalo como alerta; no sostiene una conclusión individual.</div></div>` : ""}
   <div class="grid g4 mt"><div class="card kpi"><div class="l">Ventas auditadas</div><div class="v">${d.n}</div><div class="s">${d.historial.length} llamadas en total</div></div>
    <div class="card kpi"><div class="l">Frente al equipo</div><div class="v" style="color:${dif == null ? "inherit" : dif < 0 ? "var(--bad)" : "var(--ok)"}">${dif == null ? "—" : (dif > 0 ? "+" : "") + fmt(dif)}</div><div class="s">equipo ${fmt(d.equipo)}</div></div>
    <div class="card kpi"><div class="l">Deficiente (&lt; 70)</div><div class="v" style="color:var(--bad)">${d.pct_deficiente}%</div></div>
    <div class="card kpi"><div class="l">Excelente (≥ 85)</div><div class="v" style="color:var(--ok)">${d.pct_excelente}%</div></div></div>
   <div class="grid gs mt"><div class="card"><h2>Evolución de la nota</h2>${linea(d.evolucion.map(e => ({ x: fdate(e.fecha).slice(0, 5), y: e.nota, t: fdate(e.fecha) })))}<p class="mini" style="margin:6px 0 0">Una marca por venta auditada. Líneas punteadas: 70 (deficiente) y 85 (excelente).</p></div>
    <div class="card"><h2>Cumplimiento por pilar</h2>${hbars(d.pilares.map(p => ({ label: p.modelo, sub: `${p.peso} pts`, value: p.cumplimiento, color: p.cumplimiento < 85 ? "#F59E0B" : "var(--ok)" })))}</div></div>
   <div class="card mt"><h2>Qué reforzar</h2>${d.coaching.length ? d.coaching.map(c => `<div class="cl"><div class="h"><b>${esc(c.nombre)}</b>${pill("NO", c.no + " de " + c.aplicables + " en NO")}</div><div class="mini">${esc(c.pilar)} · el equipo falla ${fmt(c.equipo)}% de las veces; este asesor ${fmt(c.pct_no)}%</div></div>`).join("") : '<div class="empty">Sin quiebres en las ventas auditadas.</div>'}</div>
   <div class="card mt"><h2>Historial de auditorías</h2>${d.historial.length ? d.historial.map(h => `<div class="item" style="cursor:default"><div class="mn"><div class="tt">Llamada ${esc(h.llamada)}</div><div class="mini">${fdate(h.fecha)} · ${h.venta ? "Venta" : "Sin venta"}</div></div>
    <div class="nt" style="color:${colNota(h.nota)}">${fmt(h.nota)}</div><div class="sd">${h.nivel ? pill(h.nivel) : ""}${pill(h.estado)}${h.pauta ? pill(h.pauta.replace(" ", ""), "Pauta: " + h.pauta.toLowerCase()) : ""}</div></div>`).join("") : '<div class="empty">Sin auditorías</div>'}</div>`);
}



/* ============ v3: dos interfaces (supervisor / asesor) ============ */
Object.assign(ICO, {
  ok: '<circle cx="12" cy="12" r="9"/><path d="M8 12l3 3 5-6"/>', x: '<circle cx="12" cy="12" r="9"/><path d="M9 9l6 6M15 9l-6 6"/>',
  bell: '<path d="M6 8a6 6 0 0112 0c0 7 3 8 3 8H3s3-1 3-8M10 20a2 2 0 004 0"/>', bulb: '<path d="M9 18h6M10 21h4M12 3a6 6 0 00-4 10c1 1 1 2 1 3h6c0-1 0-2 1-3a6 6 0 00-4-10z"/>',
  target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>', chev: '<path d="M9 6l6 6-6 6"/>', shield: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
  mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0014 0M12 18v3"/>', sun: '<circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6l1.4 1.4M17 17l1.4 1.4M5.6 18.4L7 17M17 7l1.4-1.4"/>'
});
const esSup = () => S.rol === "admin" || S.rol === "supervisor";
const esAdmin = () => S.rol === "admin";
const EST = { APROBADO: ["Aprobada", "ok", "ok", "El contrato se leyó correctamente. Esta venta puede subirse al sistema de ventas."], OBSERVADO: ["Observada", "alert", "warn", "El bot tiene dudas. El supervisor debe revisarla y decidir."], RECHAZADO: ["Rechazada", "x", "bad", "No cumple el contrato. No se puede subir al sistema de ventas: corrige y vuelve a enviar."] };
const pillE = e => pill(e, (EST[e] || [e])[0]);
const ph = (t, s, right = "") => `<div class="ph"><div><h1>${t}</h1><p class="sub">${s}</p></div><span class="sp"></span>${right}</div>`;
const kc = (l, v, i, tone, sub, delta = "") => `<div class="kc"><div class="kh"><span>${l}</span><div class="kic ${tone}">${ico(i)}</div></div><div class="kv">${v}</div>${delta}<div class="ks">${sub}</div></div>`;
const pc = (t, body, extra = "") => `<div class="pc"><div class="pt"><h2>${t}</h2>${extra}</div><div class="pb">${body}</div></div>`;
const meter = (t, v, min, exp) => `<div class="card mtr"><div class="ml">${t}</div><div class="mv" style="color:${v == null ? "var(--mut)" : min == null || v >= min ? "var(--ok)" : "var(--bad)"}">${v == null ? "—" : fmt(v, 0) + "%"}</div><div class="mbar"><i style="width:${v || 0}%"></i>${min != null ? `<u style="left:${min}%"></u>` : ""}</div><div class="mini">${min != null ? `Mínimo ${min}%. ` : ""}${exp}</div></div>`;
/* ============ v4: auditoría de calidad por audio, contratos, dashboard con metas, reportes y base de datos ============ */
const metaE = n => n == null ? "Sin datos" : n >= S.meta.metas.superada ? "Superada" : n >= S.meta.metas.nota ? "Cumplida" : "Por debajo";
const NAVS = { admin: [["asesores", "users", "Asesores"], ["dashboard", "chart", "Dashboard"], ["auditorias", "list", "Auditoría de calidad"], ["ventas", "inbox", "Auditoría legal"], ["reportes", "file", "Reportes"], ["base", "shield", "Base y Google Sheets"], ["reglas", "info", "Cómo se califica"]],
  asesor: [["subir", "up", "Auditoría legal"], ["ventas", "inbox", "Mis ventas"], ["mi", "chart", "Mi desempeño"], ["reglas", "info", "Cómo se valida"]] };
NAVS.supervisor = NAVS.admin.filter(n => n[0] !== "base");
const dmy = s => s ? fdate(s) : "—";

/* ---------- audio: se escucha en segundo plano; la transcripción NO se muestra ---------- */
const AUD = { canales: null, ncan: 0, file: null, lectura: null };
const audioBox = () => `<input type="file" id="audio" accept="audio/*,.mp3,.wav,.m4a,.ogg,.aac,.flac,.webm" hidden>
  <div class="drop" id="drop" tabindex="0" role="button">${ico("up")}<b id="dn">Toca para elegir el audio o arrástralo aquí</b><span class="mini" id="di">MP3, WAV, M4A u OGG</span></div>
  <div class="fl mt" id="aopt" hidden><label class="f">Calidad de reconocimiento de voz<select id="msel"><option value="Xenova/whisper-tiny">Rápida</option><option value="Xenova/whisper-base" selected>Equilibrada</option><option value="Xenova/whisper-small">Precisa (más lenta)</option></select></label>
   <label class="f" id="csw" hidden>Audio estéreo: canal del asesor<select id="csel"><option value="0">Izquierdo = asesor</option><option value="1">Derecho = asesor</option><option value="mix">Mezclar (sin separar)</option></select></label></div>
  <div class="mini" id="vz" style="margin-top:6px"></div><div class="prog" id="prog" hidden><i id="progi"></i></div><div class="mini" id="ast" style="margin-top:6px"></div>
  <details class="tr" style="margin-top:12px"><summary class="mini">¿Problemas con el audio? Usar una transcripción escrita</summary><textarea id="tx" style="min-height:130px;margin-top:8px" placeholder="ASESOR: …&#10;CLIENTE: …"></textarea></details>`;
function audioInit() {
  const drop = $("#drop"), inp = $("#audio"); AUD.canales = null; AUD.file = null; AUD.lectura = null;
  drop.onclick = () => inp.click(); drop.onkeydown = e => { if (e.key === "Enter" || e.key === " ") inp.click(); };
  drop.ondragover = e => { e.preventDefault(); drop.classList.add("on"); }; drop.ondragleave = () => drop.classList.remove("on");
  drop.ondrop = e => { e.preventDefault(); drop.classList.remove("on"); if (e.dataTransfer.files[0]) cargarAudio(e.dataTransfer.files[0]); };
  inp.onchange = e => { if (e.target.files[0]) cargarAudio(e.target.files[0]); };
  $("#msel").onchange = () => precargar();
}
/* Un solo motor de voz (worker) para toda la sesión: el modelo se descarga y carga una vez, y empieza a prepararse al elegir el audio o la calidad. */
const RAPIDO = "Xenova/whisper-tiny", ETAPA = { carga: "carga del motor de voz", descarga: "descarga del modelo de voz", transcripcion: "transcripción" };
const VOZ = { w: null, n: 0, listos: {}, oyentes: new Set() };
const fmtSeg = s => s < 60 ? `${Math.max(1, Math.round(s))} s` : `${Math.floor(s / 60)} min ${Math.floor(s % 60)} s`;
function motorVoz() {
  if (VOZ.w) return VOZ.w;
  const w = new Worker("/asr-worker.js", { type: "module" });
  w.onmessage = e => { const d = e.data; if (d.tipo === "cargado") VOZ.listos[d.modelo] = 1; VOZ.oyentes.forEach(f => f(d)); avisoVoz(d); };
  w.onerror = e => { if (e.preventDefault) e.preventDefault(); apagarVoz(); const d = { tipo: "error", todos: true, etapa: "carga", mensaje: e.message || "no se pudo cargar el motor de voz (¿hay internet?)" }; VOZ.oyentes.forEach(f => f(d)); avisoVoz(d); };
  return VOZ.w = w;
}
function apagarVoz() { if (VOZ.w) VOZ.w.terminate(); VOZ.w = null; VOZ.listos = {}; }
function precargar() { if ((S.meta && S.meta.asr) || !$("#msel")) return; try { motorVoz().postMessage({ tipo: "cargar", modelo: $("#msel").value }); } catch (e) { } }
function avisoVoz(d) {   // estado de la precarga, solo si no hay una transcripción en curso (esa usa la barra de progreso)
  const z = $("#vz"); if (!z || VOZ.oyentes.size || !$("#msel") || (d.modelo && d.modelo !== $("#msel").value)) return;
  if (d.tipo === "descarga") z.textContent = `Preparando el reconocimiento de voz: ${d.mb.toFixed(0)} de ${d.total.toFixed(0)} MB (solo la primera vez)`;
  else if (d.tipo === "cargado") z.textContent = "Reconocimiento de voz listo.";
  else if (d.tipo === "error") z.textContent = "No se pudo preparar el reconocimiento de voz; se reintentará al analizar.";
}
async function a16k(file) {   // decodifica a 16 kHz; Safari puede ignorar sampleRate y entonces se remuestrea
  const Ctx = window.AudioContext || window.webkitAudioContext; let c, buf; try { c = new Ctx({ sampleRate: 16000 }); } catch (e) { c = new Ctx(); }
  try { buf = await c.decodeAudioData(await file.arrayBuffer()); } finally { if (c.close) c.close(); }
  if (buf.sampleRate === 16000) return buf;
  const O = window.OfflineAudioContext || window.webkitOfflineAudioContext, o = new O(buf.numberOfChannels, Math.ceil(buf.duration * 16000), 16000), s = o.createBufferSource();
  s.buffer = buf; s.connect(o.destination); s.start(0); return o.startRendering();
}
function cargarAudio(file) {
  AUD.file = file; AUD.canales = null; AUD.identicos = false; $("#dn").textContent = file.name; $("#di").textContent = "Leyendo audio…"; precargar();
  const yo = AUD.lectura = a16k(file).then(buf => {
    if (AUD.lectura !== yo) return;
    AUD.ncan = Math.min(buf.numberOfChannels, 2); AUD.canales = Array.from({ length: AUD.ncan }, (_, i) => buf.getChannelData(i).slice()); AUD.identicos = false;
    if (AUD.ncan === 2) { const a = AUD.canales[0], b = AUD.canales[1]; let sab = 0, saa = 0, sbb = 0; for (let i = 0; i < a.length; i += 40) { sab += a[i] * b[i]; saa += a[i] * a[i]; sbb += b[i] * b[i]; }
      if (sab / Math.sqrt(saa * sbb + 1e-12) > 0.98) { AUD.ncan = 1; AUD.canales = [a]; AUD.identicos = true; } }          // estéreo con el mismo sonido en ambos canales = mono
    if (!$("#di")) return;
    $("#di").textContent = `${Math.floor(buf.duration / 60)} min ${Math.round(buf.duration % 60)} s · ${(file.size / 1048576).toFixed(1)} MB · ${AUD.identicos ? "estéreo con canales idénticos (se trata como mono)" : AUD.ncan === 2 ? "estéreo" : "mono"}`;
    $("#aopt").hidden = false; $("#csw").hidden = AUD.ncan < 2;
    if (AUD.identicos) $("#ast").textContent = "Asesor y cliente están en el mismo canal: el bot estimará quién habla por el contenido y marcará la venta para que el supervisor la confirme.";
  }).catch(() => { if (AUD.lectura === yo && $("#di")) $("#di").textContent = "No se pudo leer este audio. Prueba con MP3, WAV o M4A."; });
}
function progreso(txt, pct) { if (!$("#prog")) return; $("#prog").hidden = false; $("#progi").style.width = Math.max(3, Math.min(100, pct)) + "%"; $("#ast").textContent = txt; }
async function escuchar() {
  const manual = ($("#tx") && $("#tx").value || "").trim();
  if (manual) return manual;
  if (!AUD.file) throw new Error("Sube el audio de la llamada");
  if (AUD.lectura) { progreso("Leyendo el audio…", 2); await AUD.lectura; }       // espera a que termine de decodificarse
  if (S.meta && S.meta.asr) {
    try { progreso("Escuchando el audio en el servidor…", 40);
      const r = await fetch("/api/transcribir", { method: "POST", headers: { "X-Filename": AUD.file.name, "X-Canal-Asesor": AUD.identicos ? "mix" : ($("#csel") ? $("#csel").value : "0") }, body: AUD.file });
      const j = await r.json().catch(() => ({})); if (!r.ok) throw new Error(j.error || `el servidor respondió ${r.status}`); return j.texto;
    } catch (e) { if (!AUD.canales) throw e; toast(`El servidor no pudo transcribir (${e.message}): se escuchará en este equipo.`, 1); }   // plan B: el navegador
  }
  if (!AUD.canales) throw new Error("no se pudo leer este audio; prueba con MP3, WAV o M4A");
  const sel = AUD.ncan === 2 ? $("#csel").value : "mix", sep = AUD.ncan === 2 && sel !== "mix"; let canales = AUD.canales;
  if (!sep) { const n = canales[0].length, mono = new Float32Array(n); for (let i = 0; i < n; i++) { let t = 0; for (const c of canales) t += c[i]; mono[i] = t / canales.length; } canales = [mono]; }
  const ventanas = canales.map(c => Transcripcion.segmentar(c, 16000)), unir = r => Transcripcion.unirCanales(r, sep ? +sel : null);
  if (!ventanas.some(v => v.length)) throw new Error("no se detectó voz en el audio");
  const modelo = $("#msel").value;
  try { return unir(await oirEnNavegador(canales, ventanas, modelo)); } catch (e) {
    if (modelo === RAPIDO) throw e;
    apagarVoz(); toast(`Falló la ${e.message}. Reintentando con la calidad «Rápida»…`, 1);
    try { return unir(await oirEnNavegador(canales, ventanas, RAPIDO)); } catch (e2) { throw new Error(`${e2.message}; también falló con la calidad «Rápida»`); }
  }
}
function oirEnNavegador(canales, ventanas, modelo) {
  return new Promise((res, rej) => {
    let w; try { w = motorVoz(); } catch (e) { return rej(new Error(`${ETAPA.carga}: ${e.message || e}`)); }
    const id = ++VOZ.n, rap = modelo === RAPIDO ? " (Rápida)" : ""; let etapa = VOZ.listos[modelo] ? "transcripcion" : "descarga", ult = Date.now(), t0 = ult, nv = 0, timer = 0;
    const fin = (f, x) => { clearInterval(timer); VOZ.oyentes.delete(oir); f(x); };
    const oir = d => {
      if (d.tipo === "descarga") { if (d.modelo === modelo) { ult = Date.now(); progreso(`Descargando el reconocimiento de voz${rap}: ${d.mb.toFixed(0)} de ${d.total.toFixed(0)} MB (solo la primera vez)`, 3 + d.pct * .27); } }
      else if (d.tipo === "error") { if (d.todos || d.id === id) fin(rej, new Error(`${ETAPA[d.etapa] || d.etapa}: ${d.mensaje}`)); }
      else if (d.id !== id) return;
      else if (d.tipo === "estado") { etapa = "transcripcion"; ult = t0 = Date.now(); progreso(`Escuchando ${fmtSeg(d.total)} de voz${rap}…`, 30); }
      else if (d.tipo === "avance") { ult = Date.now(); nv++; const falta = d.hecho ? (d.total - d.hecho) * (ult - t0) / 1000 / d.hecho : 0;
        progreso(`Escuchando el audio${d.ncan > 1 ? ` (canal ${d.canal + 1} de ${d.ncan})` : ""}${rap}: ${fmtSeg(d.hecho)} de ${fmtSeg(d.total)} de voz · faltan ~${fmtSeg(falta)}`, 30 + 58 * d.hecho / (d.total || 1)); }
      else if (d.tipo === "listo") fin(res, d.resultados);
    };
    VOZ.oyentes.add(oir);
    timer = setInterval(() => {   // vigilante: si el motor deja de dar señales, se detiene y se informa la etapa
      const lim = etapa === "transcripcion" ? Math.max(90, nv ? 6 * (ult - t0) / 1000 / nv : 0) : 120;
      if ((Date.now() - ult) / 1000 > lim) { apagarVoz(); fin(rej, new Error(`${ETAPA[etapa]}: sin respuesta en ${Math.round(lim)} s`)); }
    }, 2000);
    w.postMessage({ tipo: "transcribir", id, modelo, canales, ventanas, sr: 16000 });
  });
}
const fallaAudio = e => new Error("No se pudo escuchar el audio (" + (e.message || e) + "). Revisa tu conexión —el reconocimiento de voz se descarga la primera vez— o usa la transcripción escrita.");

const critHtml = (cs, edit) => cs.map(c => { const act = c.valor_final || c.valor_bot, rev = c.valor_bot === "REVISAR" && !c.valor_final;
  return `<div class="cr crit" data-id="${c.id_criterio}" style="${rev ? "background:linear-gradient(90deg,var(--revb),transparent);margin:0 -24px;padding:16px 24px" : ""}"><div class="mn"><b>${esc(c.nombre)}</b> <span class="mini">· ${esc(c.pilar)}</span>
   ${c.valor_bot ? `<div class="mini">El bot propuso ${pill(c.valor_bot)} · confianza ${fmt(c.confianza_bot, 2)}</div>` : ""}${c.evidencia ? `<div class="ev">En el audio: <q>${esc(c.evidencia)}</q></div>` : ""}${c.observacion ? `<div class="ev">${c.valor_bot ? "Observación (estilo auditor)" : "Observación del auditor"}: ${esc(c.observacion)}</div>` : ""}</div>
   ${edit ? `<select class="sv" style="width:150px" aria-label="${esc(c.nombre)}">${["REVISAR", "SI", "NO", "No Aplica", "Sin contacto"].map(v => `<option value="${v}" ${act === v ? "selected" : ""} ${v === "REVISAR" && act !== "REVISAR" ? "hidden" : ""}>${v === "REVISAR" ? "— resolver —" : v}</option>`).join("")}</select>` : pill(act)}</div>`; }).join("");

function shell() {
  const nav = NAVS[S.rol] || NAVS.asesor, rt = esAdmin() ? "Administrador · todos los equipos" : esSup() ? "Supervisor de equipo" : "Asesor";
  const tools = `<button class="ib js-tema" title="Cambiar tema" aria-label="Cambiar tema">${ico("sun")}</button><button class="ib js-salir" title="Cerrar sesión" aria-label="Cerrar sesión">${ico("out")}</button>`;
  $("#root").innerHTML = `<header class="top"><div class="in"><a class="brand" href="#/${nav[0][0]}"><img src="/assets/logo.png" alt="WIN"><div>Auditoría de calidad</div></a><div class="tools">${tools}</div></div></header>
    <div class="shell"><aside class="sidebar"><a class="brandb" href="#/${nav[0][0]}"><img src="/assets/logo.png" alt="WIN"><div><b>Auditoría de calidad</b><small>WIN · Ventas por llamada</small></div></a>
    <nav class="snav">${nav.map(([k, i, t]) => `<a href="#/${k}" data-k="${k}">${ico(i)}<span>${t}</span>${k === "ventas" && esSup() ? '<span class="badge" data-pend hidden></span>' : ""}</a>`).join("")}</nav>
    <div class="hcard"><div class="hic">${ico("shield")}</div><b>${esSup() ? "Un solo criterio para todos" : "Sube tu venta y listo"}</b><p>${esSup() ? "Cada venta se valida contra el contrato con las mismas reglas." : "El bot revisa la lectura del contrato; no esperas a nadie."}</p><a class="btn sm sec" href="#/reglas">${esSup() ? "Ver cómo se califica" : "Ver cómo se valida"}</a></div>
    <div class="who"><div class="av nn" style="width:40px;height:40px;font-size:13px;border-radius:12px">${esc(iniciales(S.user))}</div><div class="sp"><b>${esc(tc(S.user))}</b><small>${rt}</small></div>${tools}</div></aside><div class="page" id="view"></div></div>
    <nav class="bnav">${nav.slice(0, esSup() ? 5 : 4).map(([k, i, t], n) => `<a href="#/${k}" data-k="${k}" class="${!esSup() && n === 0 ? "mid" : ""}">${!esSup() && n === 0 ? `<span class="c">${ico(i)}</span>` : ico(i)}<span>${t.replace("Auditoría de calidad", "Calidad").replace("Auditoría legal", "Legal").replace("Mis ventas", "Mis ventas").replace("Base y Google Sheets", "Base")}</span>${k === "ventas" && esSup() ? '<span class="badge" data-pend hidden></span>' : ""}</a>`).join("")}</nav>`;
  $$(".js-tema").forEach(b => b.onclick = () => { const t = document.documentElement.dataset.theme === "dark" ? "light" : "dark"; document.documentElement.dataset.theme = t; try { localStorage.setItem("tema", t); } catch (e) { } });
  $$(".js-salir").forEach(b => b.onclick = async () => { await fetch("/api/logout", { method: "POST" }); S.user = null; location.hash = ""; vLogin(); });
}
async function badgePend() { if (!esSup()) return; try { const r = await api("/api/resumen"), n = r.validaciones.por_revisar; $$("[data-pend]").forEach(b => { b.hidden = !n; b.textContent = n; }); } catch (e) { } }

function vLogin() {
  const T = [["up", "Sube tu audio", "Un solo lugar para cada venta"], ["shield", "Validación automática", "El bot revisa el contrato"], ["ok", "Aprobación clara", "Sabes si se puede subir"], ["chart", "Reportes del equipo", "Calidad por asesor"]];
  $("#root").innerHTML = `<div class="lg"><div class="lgl"><img src="/assets/icon-192.png" alt="WIN"><h1>Cada venta, <em>validada</em> contra el contrato.</h1><p>Sube el audio y tu plantilla del cliente: el bot revisa la lectura del contrato y los datos, y te dice si la venta puede subir al sistema.</p>
    <div class="lgt">${T.map(([i, t, d]) => `<div class="lti"><div class="hic">${ico(i)}</div><b>${t}</b><span>${d}</span></div>`).join("")}</div></div>
    <div class="lgr"><div class="card"><h1 style="font-size:26px">Bienvenido</h1><p class="sub">Ingresa con tu usuario para continuar.</p>
    <form id="lf" style="display:grid;gap:14px"><label class="f">Usuario<input id="lu" autocomplete="username" autocapitalize="characters" required></label><label class="f">Contraseña<input id="lp" type="password" autocomplete="current-password" required></label>
    <div id="le" class="mini" style="color:var(--bad);min-height:18px"></div><button class="btn block" type="submit">Ingresar</button></form><p class="mini" style="margin:16px 0 0">Asesores: usa tu nombre completo en mayúsculas.</p></div></div></div>`;
  $("#lu").focus();
  $("#lf").onsubmit = async e => { e.preventDefault(); try { const r = await api("/api/login", { usuario: $("#lu").value, clave: $("#lp").value }); S.user = r.usuario; S.rol = r.rol; S.ida = r.id_asesor; S.ids = r.id_supervisor; arrancar(); } catch (x) { $("#le").textContent = x.message; } };
}

const R = { asesores: vAsesores, asesor: vAsesor, dashboard: vDashboard, auditorias: vAuditorias, nueva: vNueva, auditoria: vAuditoria, ventas: vVentas, venta: vVenta, subir: vSubir, mi: vMiLegal, contrato: vContrato, reportes: vReportes, base: vBase, reglas: vReglas };
const PERMITE = { admin: ["asesores", "asesor", "dashboard", "auditorias", "nueva", "auditoria", "ventas", "venta", "contrato", "reportes", "base", "reglas"], supervisor: ["asesores", "asesor", "dashboard", "auditorias", "nueva", "auditoria", "ventas", "venta", "contrato", "reportes", "reglas"], asesor: ["subir", "mi", "ventas", "venta", "reglas"] };
const ACT = { asesor: "asesores", venta: "ventas", nueva: "auditorias", auditoria: "auditorias", contrato: "ventas" };
async function router() {
  if (!S.user) return;
  let [k, arg] = location.hash.replace(/^#\/?/, "").split("/");
  if (!(PERMITE[S.rol] || PERMITE.asesor).includes(k)) { k = esSup() ? "asesores" : "subir"; }
  const my = ++RT, ctx = { ok: () => my === RT };
  $$("[data-k]").forEach(a => a.classList.toggle("on", a.dataset.k === (ACT[k] || k)));
  view(skel());
  try { await R[k](ctx, arg); } catch (e) { if (ctx.ok() && e.message !== "Sesión expirada") view(`<div class="card"><h2>No se pudo cargar</h2><p>${esc(e.message)}</p></div>`); }
  if (ctx.ok()) badgePend();
}
window.addEventListener("hashchange", router);

/* ---------- ASESORES (supervisor) ---------- */
const FA = { q: "", supervisor: "", orden: "nombre" };
async function vAsesores(ctx) {
  if (!S.meta) S.meta = await api("/api/meta"); if (!ctx.ok()) return;
  const fl = S.meta.filtros;
  view(`${ph("Asesores", "Elige un asesor para ver su historial, su nota y qué debe reforzar.")}
  <div class="bar2"><div class="sr">${ico("search")}<input id="aq" placeholder="Buscar asesor por nombre…" value="${esc(FA.q)}" autocomplete="off"></div>
   <select id="as"><option value="">Todos los supervisores</option>${fl.supervisores.map(x => `<option value="${esc(x)}" ${x === FA.supervisor ? "selected" : ""}>${esc(tc(x))}</option>`).join("")}</select>
   <select id="ao">${[["nombre", "Ordenar: nombre (A–Z)"], ["nota_asc", "Ordenar: nota más baja"], ["nota_desc", "Ordenar: nota más alta"], ["def", "Ordenar: más ventas con nota baja"]].map(([v, t]) => `<option value="${v}" ${FA.orden === v ? "selected" : ""}>${t}</option>`).join("")}</select></div>
  <div id="al">${skel()}</div>`);
  const carga = async () => {
    const r = await api("/api/asesores?" + new URLSearchParams(Object.entries(FA).filter(([, v]) => v))); if (!ctx.ok()) return;
    $("#al").innerHTML = `<div class="pc"><div class="lh"><span>Asesor</span><span class="hm">Supervisor</span><span class="hm">Ventas auditadas</span><span>Nota promedio</span><span class="hm">Meta</span><span class="hm"></span></div>
    ${r.asesores.map(a => `<a class="lr" href="#/asesor/${a.id}"><div class="who2"><div class="av ${a.nivel || "nn"}">${esc(iniciales(a.nombre))}</div><div style="min-width:0"><div class="nm">${esc(tc(a.nombre))}</div><div class="mini">${esc(tc(a.campana || ""))}${a.pend ? " · " + a.pend + " pendiente(s)" : ""}</div></div></div>
      <div class="hm">${esc(tc(a.supervisor || "—"))}</div><div class="hm">${a.n}</div><div><b style="font-size:19px;color:${colNota(a.nota)}">${fmt(a.nota)}</b><div class="nbar"><i style="width:${a.nota || 0}%;background:${colNota(a.nota)}"></i></div></div>
      <div class="hm">${pill(metaE(a.nota))}</div><div class="hm ch">${ico("chev")}</div></a>`).join("") || '<div class="empty">Ningún asesor coincide con la búsqueda.</div>'}</div>
    <p class="mini" style="margin:14px 4px 0">${r.total} asesores · la meta es una nota promedio de 85 o más (90 la supera).</p>`;
  };
  let tm; $("#aq").oninput = e => { FA.q = e.target.value; clearTimeout(tm); tm = setTimeout(carga, 250); }; $("#as").onchange = e => { FA.supervisor = e.target.value; carga(); }; $("#ao").onchange = e => { FA.orden = e.target.value; carga(); };
  carga();
}

/* ---------- VENTAS ENVIADAS / MIS VENTAS ---------- */
let FV = "";
async function vVentas(ctx) {
  const lista = await api("/api/validaciones" + (FV ? "?estado=" + FV : "")), todas = FV ? await api("/api/validaciones") : lista; if (!ctx.ok()) return;
  const n = e => todas.filter(v => v.final === e).length, T = [["", "Todas", todas.length], ["APROBADO", "Aprobadas", n("APROBADO")], ["OBSERVADO", "Observadas", n("OBSERVADO")], ["RECHAZADO", "Rechazadas", n("RECHAZADO")]];
  view(`${ph(esSup() ? "Auditoría legal · ventas enviadas" : "Mis ventas", esSup() ? "Ventas que los asesores subieron y el bot validó contra el contrato. Decide las observadas." : "Las ventas que subiste y el resultado de la validación.", esSup() ? "" : `<a class="btn" href="#/subir">${ico("plus")} Subir contrato</a>`)}
  <div class="tabs">${T.map(([k, t, c]) => `<button data-e="${k}" class="${FV === k ? "on" : ""}">${t} (${c})</button>`).join("")}</div>
  <div class="pc"><div class="lh vr"><span>${esSup() ? "Asesor" : "Cliente"}</span><span class="hm">Fecha</span><span>Estado</span><span class="hm">Contrato</span><span class="hm">Cliente entendible</span><span class="hm"></span></div>
  ${lista.map(v => `<a class="lr vr" href="#/venta/${v.id}"><div><div class="nm">${esc(tc(esSup() ? v.asesor : (v.cliente || "Cliente")))}</div><div class="mini">${esSup() ? "Cliente: " + esc(tc(v.cliente || "—")) : "Venta #" + v.id}</div></div><div class="hm">${esc(String(v.fecha).slice(0, 16))}</div><div>${pillE(v.final)}</div><div class="hm"><b>${fmt(v.pct_contrato, 0)}%</b></div><div class="hm"><b>${v.claridad == null ? "—" : fmt(v.claridad, 0) + "%"}</b></div><div class="hm ch">${ico("chev")}</div></a>`).join("") || `<div class="empty">${FV ? "No hay ventas con ese estado." : "Todavía no hay ventas enviadas."}${esSup() ? "" : `<br><a class="btn mt" href="#/subir">${ico("plus")} Subir mi primer contrato</a>`}</div>`}</div>`);
  $$(".tabs button").forEach(b => b.onclick = () => { FV = b.dataset.e; vVentas(ctx); });
}

/* ---------- DETALLE DE UNA VENTA ---------- */
async function vVenta(ctx, id) {
  const d = await api("/api/validacion/" + id); if (!ctx.ok()) return;
  const r = d.resultado, e = EST[d.final], cl = r.clausulas, resp = cl.filter(c => c.tipo.startsWith("resp")), lect = cl.filter(c => !c.tipo.startsWith("resp")), decidida = d.decision && d.decision !== d.estado;
  const tx = esc(d.transcripcion || "").replace(/^(ASESOR[A]?:|AGENTE:)/gmi, '<span class="a">$1</span>').replace(/^(CLIENTE:)/gmi, '<span class="c">$1</span>');
  view(`<a class="back" href="#/ventas">${ico("left")} ${esSup() ? "Auditoría legal" : "Mis ventas"}</a>${ph("Venta #" + d.id_validacion, `Cliente: ${esc(tc(d.cliente || "—"))} · enviada por ${esc(tc(d.asesor))} el ${esc(String(d.fecha).slice(0, 16))}`)}
  <div class="stack"><div class="vb ${e[2]}"><div class="vic">${ico(e[1])}</div><div><h2>${e[0].toUpperCase()}</h2><p>${decidida ? `Decisión del supervisor (${esc(d.revisado_por)}): ${e[0].toLowerCase()}.${d.motivo_decision ? " " + esc(d.motivo_decision) : ""}` : e[3]}</p>${r.motivos.length ? `<ul class="m">${r.motivos.map(m => `<li>${esc(m)}</li>`).join("")}</ul>` : ""}</div></div>
  ${esSup() && d.estado === "OBSERVADO" && !d.decision ? `<div class="card"><h2>Tu decisión</h2><p class="mini" style="margin-top:-6px">Escucha el audio si es necesario y decide si la venta puede subir al sistema de ventas.</p><label class="f">Comentario (opcional)<input id="dm" placeholder="Ej.: escuché el audio y el cliente aceptó"></label><div class="row mt"><button class="btn" id="dok">Aprobar venta</button><button class="btn sec" id="dno">Rechazar venta</button></div></div>` : ""}
  <div class="grid g3" style="gap:20px">${meter("Cumplimiento del contrato", r.pct_contrato, r.umbrales.contrato, "Qué parte del contrato leyó el asesor.")}${meter("Respuestas del cliente que se entienden", r.claridad, r.umbrales.claridad, "Respuestas claras del cliente en la llamada.")}${meter("Datos del cliente leídos bien", r.pct_datos, null, "Coinciden con la plantilla que subió el asesor.")}</div>
  ${pc("Respuestas clave del cliente", resp.map(c => `<div class="cr"><div class="mn"><b>${esc(c.nombre.replace("Cliente responde: ", ""))}</b>${c.evidencia ? `<div class="ev">Dijo: <q>${esc(c.evidencia)}</q></div>` : ""}${c.faltantes.length ? `<div class="ev">${esc(c.faltantes[0])}</div>` : ""}</div>${c.estado === "CUMPLE" ? pill(c.valor, c.valor === "SI" ? "Dijo SÍ" : "Dijo NO") : pill("NO_CUMPLE", "No confirmado")}</div>`).join(""))}
  <div class="two2">${pc("Datos del cliente: plantilla vs. lo leído", r.datos.length ? r.datos.map(x => `<div class="cr"><div class="mn"><b>${esc(x.etiqueta)}</b><div class="mini">${esc(x.esperado)}</div></div>${pill(x.estado, { CORRECTO: "Leído bien", PARCIAL: "Parcial", NO_LEIDO: "No coincide" }[x.estado])}</div>`).join("") : '<div class="empty">No se recibió plantilla.</div>')}
   ${pc("Lectura del contrato", lect.map(c => `<div class="cr"><div class="mn"><b>${esc(c.nombre)}${c.critica ? ' <span class="mini">· crítica</span>' : ""}</b>${c.evidencia ? `<div class="ev">Dijo: <q>${esc(c.evidencia)}</q></div>` : ""}${c.faltantes.length ? `<div class="ev">Falta: ${esc(c.faltantes.join(", "))}</div>` : ""}</div>${pill(c.estado, { CUMPLE: "Cumple", PARCIAL: "Parcial", NO_CUMPLE: "No cumple" }[c.estado])}</div>`).join(""))}</div>
  </div>`);
  if ($("#dok")) { const dec = async x => { try { await api(`/api/validacion/${id}/decidir`, { decision: x, motivo: $("#dm").value }); toast("Decisión guardada"); vVenta(ctx, id); badgePend(); } catch (er) { toast(er.message, 1); } }; $("#dok").onclick = () => dec("APROBADO"); $("#dno").onclick = () => dec("RECHAZADO"); }
}

/* ---------- CONTRATO (supervisor) ---------- */
async function vContrato(ctx) {
  const r = await api("/api/pauta"); if (!ctx.ok()) return; const T = { lectura: "Lo lee el asesor", datos: "Datos del cliente", resp_si: "Responde el cliente: debe ser SÍ", resp_libre: "Responde el cliente: SÍ o NO" };
  view(`${ph("Contrato que valida la auditoría legal", "Estas son las partes del contrato de voz que el asesor debe leer. El bot las busca en la llamada y marca si se cumplieron.")}
  <div class="stack"><div class="tip"><div class="hic">${ico("info")}</div><div>Las cifras <b>{mbps}</b> y <b>{asegurada}</b> salen de la plantilla de cada cliente (la velocidad asegurada es el 70% de la contratada).</div></div>
  ${pc("Partes del contrato", r.clausulas.map((c, i) => `<div class="cr"><span class="hic" style="background:var(--brand-soft);color:var(--brand-d);width:32px;height:32px;border-radius:10px;font-weight:800;flex:none">${i + 1}</span><div class="mn"><b>${esc(c.nombre)}</b> ${c.critica ? pill("NO", "Crítica") : ""}<div class="mini" style="margin:3px 0 6px"><span class="chip2">${T[c.tipo] || c.tipo}</span> · pesa ${c.peso}</div><div style="font-size:13.5px;line-height:1.55">${esc(c.texto_referencia)}</div></div></div>`).join(""))}</div>`);
}

/* ---------- DASHBOARD ---------- */
let FD = { ventas: "1" }, SERIE = "diario";
async function vDashboard(ctx) {
  if (!S.meta) S.meta = await api("/api/meta"); if (!ctx.ok()) return; const fl = S.meta.filtros, o = (arr, v, t) => `<option value="">${t}</option>` + arr.map(x => `<option value="${esc(x)}" ${x === v ? "selected" : ""}>${esc(tc(x))}</option>`).join("");
  view(`${ph("Dashboard", "Cómo va la calidad de las ventas: por fecha, supervisor y asesor, frente a las metas.", `<div class="row"><a class="btn sec" id="dx" download>${ico("file")} Excel</a><a class="btn" id="dp" download>${ico("file")} PDF</a></div>`)}
  <div class="pc"><div class="pb" style="padding-top:22px"><div class="fa"><label class="f">Desde<input type="date" id="fd" value="${FD.desde || ""}" min="${fl.fecha_min}" max="${fl.fecha_max}"></label><label class="f">Hasta<input type="date" id="fh" value="${FD.hasta || ""}" min="${fl.fecha_min}" max="${fl.fecha_max}"></label>
   <label class="f">Supervisor<select id="fs">${o(fl.supervisores, FD.supervisor, "Todos")}</select></label><label class="f">Campaña<select id="fc">${o(fl.campanas, FD.campana, "Todas")}</select></label>
   <label class="f">Asesor<select id="fa">${o(fl.asesores, FD.asesor, "Todos")}</select></label><label class="f">&nbsp;<button class="btn sec" id="fr">Limpiar filtros</button></label></div></div></div><div id="pd" class="stack" style="margin-top:24px">${skel()}</div>`);
  const qs = () => new URLSearchParams(Object.entries(FD).filter(([, v]) => v)).toString(), links = () => { $("#dx").href = "/api/reporte.xlsx?" + qs(); $("#dp").href = "/api/reporte.pdf?" + qs(); };
  const draw = async () => {
    links(); const d = await api("/api/panorama?" + qs()); if (!ctx.ok()) return; if (!d.n) { $("#pd").innerHTML = '<div class="card empty">No hay ventas auditadas con esos filtros.</div>'; return; }
    const m = d.metas, tot = m.asesores || 1, W = k => 100 * k / tot, DESC = { Conquistar: "Cómo abre la llamada", Conocer: "Cómo detecta la necesidad", Convencer: "Cómo resuelve dudas e informa", Concretar: "Cómo cierra y registra" };
    const serie = (SERIE === "diario" ? d.diario : d.semanal).map(x => ({ x: fdate(x.fecha || x.semana).slice(0, 5), y: x.nota, t: (x.fecha ? "" : "Semana del ") + fdate(x.fecha || x.semana) + " · " + x.n + " ventas" }));
    $("#pd").innerHTML = `<div class="kg">${kc("Ventas auditadas", d.n, "list", "o", `Del ${dmy(d.periodo[0])} al ${dmy(d.periodo[1])}.`)}
      ${kc("Nota promedio", d.nota, "target", "b", `Meta: ${m.nota} o más.`, `<div class="kd ${d.nota >= m.nota ? "up" : "dn"}">${d.nota >= m.nota ? "▲ Cumple la meta" : "▼ " + fmt(m.nota - d.nota) + " pts por debajo"}</div>`)}
      ${kc("Ventas con nota baja", d.pct_deficiente + "%", "alert", "r", `Nota menor a 70. Meta: máximo ${m.deficientes}%.`, `<div class="kd ${m.cumple_deficientes ? "up" : "dn"}">${m.cumple_deficientes ? "▲ Cumple" : "▼ No cumple"}</div>`)}
      ${kc("Asesores que cumplen la meta", `${m.superan + m.cumplen} de ${m.asesores}`, "users", "g", `${m.superan} la superan (≥ ${m.superada}) · ${m.cumplen} la cumplen.`)}</div>
    ${pc("Metas por asesor", `<div class="seg"><i style="width:${W(m.superan)}%;background:var(--ok)"></i><i style="width:${W(m.cumplen)}%;background:#4C6FE0"></i><i style="width:${W(m.bajo)}%;background:var(--bad)"></i></div>
      <div class="leg" style="margin-top:12px"><span><span class="dot" style="background:var(--ok)"></span>Superan la meta <b>${m.superan}</b></span><span><span class="dot" style="background:#4C6FE0"></span>Cumplen <b>${m.cumplen}</b></span><span><span class="dot" style="background:var(--bad)"></span>Por debajo <b>${m.bajo}</b></span></div>
      <p class="mini" style="margin:12px 0 0">Meta cumplida: nota promedio de ${m.nota} o más. Superada: ${m.superada} o más. Se calcula con las ventas auditadas de cada asesor.</p>`)}
    ${pc("Evolución de la nota", `<div class="tabs2" style="margin-bottom:10px"><button data-s="diario" class="${SERIE === "diario" ? "on" : ""}">Por día</button><button data-s="semanal" class="${SERIE === "semanal" ? "on" : ""}">Por semana</button></div>${linea(serie)}<p class="mini" style="margin:6px 0 0">Líneas punteadas: 70 (deficiente) y 85 (excelente).</p>`)}
    <div class="two2">${pc("Por supervisor", `<div class="lh sg" style="padding-left:0;padding-right:0"><span>Supervisor</span><span class="hm">Asesores</span><span class="hm">Ventas</span><span>Nota</span><span class="hm">% nota baja</span><span class="hm">Meta</span></div>${d.supervisores.map(x => `<div class="lr sg" style="padding-left:0;padding-right:0"><div><div class="nm" style="font-size:14px">${esc(tc(x.nombre))}</div></div><div class="hm">${x.asesores}</div><div class="hm">${x.n}</div><div><b style="color:${colNota(x.nota)}">${fmt(x.nota)}</b><div class="nbar"><i style="width:${x.nota}%;background:${colNota(x.nota)}"></i></div></div><div class="hm">${x.pct_deficiente}%</div><div class="hm">${pill(x.estado_meta)}</div></div>`).join("")}`)}
     ${pc("Calidad por pilar", d.pilares.map(p => `<div style="margin:14px 0"><div class="row" style="justify-content:space-between"><b>${p.modelo}</b><b style="color:${colNota(p.cumplimiento)}">${fmt(p.cumplimiento)}%</b></div><div class="nbar" style="max-width:none"><i style="width:${p.cumplimiento}%;background:${colNota(p.cumplimiento)}"></i></div><div class="mini" style="margin-top:4px">${DESC[p.modelo]} · vale ${p.peso} puntos</div></div>`).join(""))}</div>
    ${pc(`Por asesor (${d.asesores.length})`, `<div class="lh ag" style="padding-left:0;padding-right:0"><span>Asesor</span><span class="hm">Supervisor</span><span class="hm">Ventas</span><span>Nota</span><span class="hm">Meta</span><span class="hm"></span></div>${(window.__todos ? d.asesores : d.asesores.slice(0, 10)).map(a => `<a class="lr ag" href="#/asesor/${a.id}" style="padding-left:0;padding-right:0"><div class="nm" style="font-size:14px">${esc(tc(a.nombre))}</div><div class="hm">${esc(tc(a.supervisor))}</div><div class="hm">${a.n}</div><div><b style="color:${colNota(a.nota)}">${fmt(a.nota)}</b></div><div class="hm">${pill(a.estado_meta)}</div><div class="hm ch">${ico("chev")}</div></a>`).join("")}
      <div class="row mt"><span class="mini sp">${window.__todos ? "Mostrando todos, de menor a mayor nota." : "Los 10 con menor nota."} Con pocas ventas por asesor, úsalo como alerta.</span><button class="btn sec sm" id="vt">${window.__todos ? "Ver solo 10" : "Ver todos"}</button></div>`)}
    ${pc("Criterios que más se incumplen", `<p class="mini" style="margin-top:0">Qué falla más, cuánto baja la nota y cómo lo justifican los auditores en la base.</p>${d.criterios.slice(0, 7).map(c => `<div class="cr"><div class="mn"><b>${esc(c.nombre)}</b> <span class="mini">· ${esc(c.pilar)}</span><div class="nbar" style="max-width:260px"><i style="width:${Math.min(100, c.pct_no * 3)}%;background:var(--bad)"></i></div>${c.motivo ? `<div class="ev">Motivo más frecuente: ${esc(c.motivo)}</div>` : ""}</div><div style="text-align:right"><b>${c.pct_no}%</b><div class="mini">resta ${c.impacto ?? "—"} pts</div></div></div>`).join("")}`)}
    ${pc("Auditoría legal: ventas validadas por el bot", `<div class="grid g4" style="gap:12px"><div><div class="mini">Enviados</div><b style="font-size:26px">${d.contratos.enviadas}</b></div><div><div class="mini">Aprobados</div><b style="font-size:26px;color:var(--ok)">${d.contratos.aprobadas}</b></div><div><div class="mini">Rechazados</div><b style="font-size:26px;color:var(--bad)">${d.contratos.rechazadas}</b></div><div><div class="mini">Esperan decisión</div><b style="font-size:26px">${d.contratos.por_revisar}</b></div></div>`, `<a class="btn ghost sm" href="#/ventas">Ver auditoría legal</a>`)}
    ${d.simulados ? `<div class="banner w">${ico("alert")}<div>Esta base incluye datos <b>simulados con IA</b>. Al cargar la base real en «Base de datos», todo el panel se recalcula.</div></div>` : ""}`;
    $$(".tabs2 button").forEach(b => b.onclick = () => { SERIE = b.dataset.s; draw(); }); $("#vt").onclick = () => { window.__todos = !window.__todos; draw(); };
  };
  $$("#fd,#fh,#fs,#fc,#fa").forEach(e => e.onchange = () => { FD = { ...FD, desde: $("#fd").value, hasta: $("#fh").value, supervisor: $("#fs").value, campana: $("#fc").value, asesor: $("#fa").value }; draw(); });
  $("#fr").onclick = () => { FD = { ventas: "1" }; vDashboard(ctx); }; draw();
}

/* ---------- AUDITORÍA DE CALIDAD ---------- */
let FQ = "bot";
async function vAuditorias(ctx) {
  const par = FQ === "bot" ? "origen=bot" : FQ === "pend" ? "estado=PRE_LLENADA" : "origen=historico", [r, ap] = await Promise.all([api(`/api/auditorias?ventas=0&limite=60&${par}`), api("/api/aprendizaje")]); if (!ctx.ok()) return;
  view(`${ph("Auditoría de calidad", "Sube el audio de cualquier llamada de venta (con o sin contrato). El bot la escucha, evalúa los 15 criterios y propone la nota; tú la confirmas.", `<a class="btn" href="#/nueva">${ico("plus")} Nueva auditoría</a>`)}
  <div class="tip" style="margin-bottom:18px"><div class="hic">${ico("bulb")}</div><div><b>El bot aprende contigo</b><div class="mini" style="color:var(--ink)">${ap.audios_confirmados ? `Ya aprendió de <b>${ap.audios_confirmados}</b> audios que confirmaste${ap.acierto != null ? ` y acierta <b>${ap.acierto}%</b> de lo que propone` : ""}. Resuelve solo ${ap.criterios_activos} de 15 criterios; cada audio que confirmes lo mejora.` : "Cada audio que confirmes o corrijas le enseña al bot. Con 12 o más audios empieza a resolver solo los criterios que hoy deja en duda."}</div></div></div>
  <div class="tabs">${[["bot", "Analizadas por el bot"], ["pend", "Por confirmar"], ["hist", "Historial de la base"]].map(([k, t]) => `<button data-q="${k}" class="${FQ === k ? "on" : ""}">${t}</button>`).join("")}</div>
  <div class="pc">${r.filas.map(f => `<a class="lr vr" href="#/auditoria/${f.id}"><div><div class="nm">${esc(tc(f.asesor))}</div><div class="mini">Llamada ${esc(f.llamada)} · ${f.venta ? "con venta" : "sin venta"}</div></div><div class="hm">${fdate(f.fecha)}</div><div>${pill(f.estado)}</div><div class="hm"><b style="color:${colNota(f.nota ?? f.nota_bot)}">${fmt(f.nota ?? f.nota_bot)}</b></div><div class="hm">${(f.nivel || f.nivel_bot) ? pill(f.nivel || f.nivel_bot) : ""}</div><div class="hm ch">${ico("chev")}</div></a>`).join("") || `<div class="empty">${FQ === "hist" ? "La base está vacía." : "Todavía no hay llamadas analizadas.<br>"}${FQ === "hist" ? "" : `<a class="btn mt" href="#/nueva">${ico("plus")} Analizar una llamada</a>`}</div>`}</div>`);
  $$(".tabs button").forEach(b => b.onclick = () => { FQ = b.dataset.q; vAuditorias(ctx); });
}
async function vNueva(ctx) {
  if (!S.meta) S.meta = await api("/api/meta"); const fl = S.meta.filtros;
  view(`<a class="back" href="#/auditorias">${ico("left")} Auditoría de calidad</a>${ph("Nueva auditoría de calidad", "Elige al asesor, sube el audio y el bot hace el resto: escucha la llamada y evalúa los 15 criterios.")}
  <div class="two2" style="align-items:start"><div class="stack"><div class="card"><h2>Audio de la llamada</h2>${audioBox()}</div>
   <div class="card"><h2>Datos de la llamada</h2><div class="fl"><label class="f">Asesor *<select id="case"><option value="">Elegir asesor…</option>${fl.asesores.map(a => `<option value="${esc(a)}">${esc(tc(a))}</option>`).join("")}</select></label>
    <label class="f">Campaña<select id="ccam"><option value="">Sin campaña</option>${fl.campanas.map(a => `<option value="${esc(a)}">${esc(tc(a))}</option>`).join("")}</select></label>
    <label class="f">¿Terminó en venta?<select id="cv"><option value="">Que lo detecte el bot</option><option value="1">Sí</option><option value="0">No</option></select></label><label class="f">ID de grabación<input id="cid" placeholder="(automático)"></label></div>
    <details class="tr" style="margin-top:14px"><summary class="mini">Datos del CRM (opcional)</summary><div class="fl mt"><label class="f">Registro en Inconcert<select id="sinc"><option value="">Sin dato</option><option value="1">Registrado</option><option value="0">No registrado</option></select></label>
    <label class="f">Portabilidad<select id="sport"><option value="">Sin dato</option><option value="1">Registrada</option><option value="0">Registrada mal</option><option value="na">No es portabilidad</option></select></label></div><p class="mini">Estos dos criterios salen del CRM, no del audio. Sin el dato, el bot no los inventa: los deja para que los resuelvas.</p></details></div>
   <button class="btn block" id="go" style="min-height:54px;font-size:16px">Analizar llamada</button></div>
  <div class="stack"><div class="card"><h2>Cómo trabaja el bot</h2><ol class="rl">${["Escucha el audio y separa lo que dijo el asesor y el cliente.", "Evalúa cada criterio con lo que realmente se escuchó y cita la frase como evidencia.", "Usa lo aprendido de la base: qué criterios aplican si hay o no venta y cómo redactan los auditores cada «NO».", "Si no está seguro, lo marca para que lo resuelvas tú: no inventa."].map((t, i) => `<li><span class="hic">${i + 1}</span><span>${t}</span></li>`).join("")}</ol></div></div></div>`);
  audioInit(); const t = v => v === "" ? null : v === "1";
  $("#go").onclick = async () => { const ase = $("#case").value; if (!ase) return toast("Elige al asesor de la llamada", 1);
    try { $("#go").disabled = true; const texto = await escuchar().catch(e => { throw fallaAudio(e); }); progreso("Analizando la llamada…", 90); const sp = $("#sport").value;
      const r = await api("/api/auditoria", { transcripcion: texto, es_venta: t($("#cv").value), motor_asr: AUD.file ? "whisper" : "texto", datos_sistema: { registro_inconcert: t($("#sinc").value), registro_portabilidad: sp === "na" ? null : t(sp), ...(sp === "na" ? { es_portabilidad: false } : {}) }, contexto: { asesor: ase, campana: $("#ccam").value, id_llamada: $("#cid").value } });
      toast("Llamada analizada"); location.hash = "#/auditoria/" + r.id_auditoria; } catch (e) { toast(e.message, 1); $("#go").disabled = false; $("#prog").hidden = true; } };
}
async function vAuditoria(ctx, id) {
  const d = await api("/api/auditoria/" + id); if (!ctx.ok()) return; const pend = d.estado === "PRE_LLENADA", nota = d.nota ?? d.nota_bot;
  view(`<a class="back" href="#/auditorias">${ico("left")} Auditoría de calidad</a>${ph("Auditoría #" + d.id_auditoria, `Llamada ${esc(d.id_llamada)} · ${esc(tc(d.asesor || ""))} · ${esc(tc(d.campana || ""))} · ${d.venta_concretada ? "con venta" : "sin venta"}`, pill(d.estado))}
  <div class="stack"><div class="card"><div class="row" style="gap:24px;align-items:flex-start"><div id="gg" style="width:210px">${gauge(nota, pend ? "nota propuesta por el bot" : "nota final")}</div><div style="flex:1;min-width:240px"><div id="nv">${pill(d.nivel || d.nivel_bot || "—")}</div>
    ${d.ruta ? `<p style="margin:12px 0 4px">${d.ruta === "VALIDAR_PROPUESTA" ? "<b>El bot está seguro.</b> Solo confirma la propuesta." : "<b>Requiere tu revisión completa.</b>"}</p>` : ""}${d.motivos_ruta.length ? `<ul class="m">${d.motivos_ruta.map(m => `<li>${esc(m)}</li>`).join("")}</ul>` : ""}</div><div style="flex:1;min-width:240px" id="pil"></div></div></div>
  ${pc(pend ? "Criterios propuestos por el bot" : "Criterios", critHtml(d.criterios, esSup()) + (esSup() ? `<div class="fl mt"><label class="f" style="grid-column:1/-1">Comentario (opcional)<input id="mot" placeholder="Ej.: corregí el saludo tras revisar"></label></div><div class="row mt"><button class="btn" id="rv">${pend ? "Confirmar auditoría" : "Guardar cambios"}</button><span class="mini">La nota se recalcula con las reglas y cada cambio queda en el historial.</span></div>` : ""))}
  ${d.historial.length ? pc("Historial de cambios", d.historial.map(h => `<div class="cr"><div class="mn"><b>${esc(h.criterio)}</b><div class="mini">${esc(h.usuario)} · ${esc(String(h.fecha).slice(0, 16))}${h.motivo ? " · " + esc(h.motivo) : ""}</div></div>${pill(h.valor_anterior)} → ${pill(h.valor_nuevo)}</div>`).join("")) : ""}</div>`);
  if (!esSup()) return; const vals = () => Object.fromEntries($$(".crit").map(r => [r.dataset.id, $(".sv", r).value])); let tm;
  const recalc = async () => { try { const r = await api("/api/calcular", { valores: Object.fromEntries(Object.entries(vals()).map(([k, x]) => [k, x === "REVISAR" ? "NO" : x])), regla: d.regla }); $("#gg").innerHTML = gauge(r.nota, pend ? "nota resultante" : "nota final"); $("#nv").innerHTML = r.nivel ? pill(r.nivel) : pill("Sin contacto");
    $("#pil").innerHTML = r.auditable ? hbars(Object.entries(r.pilares).map(([k, x]) => ({ label: S.meta.pilares[k].modelo, sub: `${r.quiebres[k]} quiebre(s)`, value: x, color: colNota(x) }))) : ""; } catch (e) { } };
  $$(".sv").forEach(s => s.onchange = () => { clearTimeout(tm); tm = setTimeout(recalc, 80); }); recalc();
  $("#rv").onclick = async () => { try { const r = await api(`/api/auditoria/${id}/revisar`, { valores: vals(), motivo: $("#mot").value }); toast(`Guardada: ${r.estado} · nota ${fmt(r.nota)}`); vAuditoria(ctx, id); } catch (e) { toast(e.message, 1); } };
}

/* ---------- SUBIR CONTRATO (asesor): audio + plantilla, sin mostrar transcripción ---------- */
async function vSubir(ctx) {
  view(`${ph("Auditoría legal: subir una venta", "Sube el audio de la lectura del contrato y la plantilla del cliente. El bot escucha la llamada, comprueba los datos y la confirmación, y te dice si puede subir al sistema de ventas.")}
  <div class="two2" style="align-items:start"><div class="stack"><div class="card"><div class="steps"><span class="n">1</span><h2 style="margin:0">Audio de la llamada</h2></div>${audioBox()}</div>
   <div class="card"><div class="steps"><span class="n">2</span><h2 style="margin:0">Plantilla del cliente</h2></div><p class="mini" style="margin-top:0">Pégala tal como la copias. El bot ya sabe qué datos debe escuchar (nombre, DNI, nacimiento, correo, teléfono, dirección e internet) y los busca en el audio, los diga el cliente o el asesor.</p>
    <textarea id="pl" style="min-height:190px" placeholder="Nombres completos: …&#10;DNI: …&#10;Lugar y fecha nacimiento: …&#10;Correo electrónico: …&#10;Número de teléfono: …&#10;Dirección: …&#10;Internet MBPS: …"></textarea></div>
   <button class="btn block" id="go" style="min-height:54px;font-size:16px">Validar con el contrato</button></div>
  <div class="stack"><div class="card"><h2>Qué revisa el bot</h2><ol class="rl">${["Que los datos que se escuchan coinciden con tu plantilla.", "Que se leyó todo el contrato, con las cifras correctas.", "Que el cliente dijo «sí acepto» y respondió las dos preguntas finales.", "Que el contrato cumple 70% o más y 80% o más de las respuestas del cliente se entienden."].map((t, i) => `<li><span class="hic">${i + 1}</span><span>${t}</span></li>`).join("")}</ol></div>
   <div class="card"><h2>Probar con una venta de ejemplo</h2><select id="ej"><option value="">Elegir un ejemplo…</option></select></div></div></div>`);
  audioInit(); api("/api/ejemplos-ventas").then(ej => { window.EV = ej; if ($("#ej")) $("#ej").innerHTML += ej.map((e, i) => `<option value="${i}">${esc(e.titulo)}</option>`).join(""); }).catch(() => { });
  $("#ej").onchange = e => { const x = (window.EV || [])[e.target.value]; if (x) { $("#tx").value = x.transcripcion; $("#pl").value = x.plantilla; $("#tx").closest("details").open = false; toast("Ejemplo cargado: pulsa «Validar con el contrato»"); } };
  $("#go").onclick = async () => { if (!$("#pl").value.trim()) return toast("Pega la plantilla del cliente", 1);
    try { $("#go").disabled = true; $("#go").textContent = "Escuchando el audio…"; const texto = await escuchar().catch(e => { throw fallaAudio(e); }); progreso("Validando con el contrato…", 92);
      const r = await api("/api/validar", { transcripcion: texto, plantilla: $("#pl").value }); toast("Contrato validado"); location.hash = "#/venta/" + r.id; } catch (e) { toast(e.message, 1); $("#go").disabled = false; $("#go").textContent = "Validar con el contrato"; $("#prog").hidden = true; } };
}

/* ---------- REPORTES: diario, semanal o mensual ---------- */
let RP = { periodo: "semanal", fecha: "", supervisor: "" };
async function vReportes(ctx) {
  if (!S.meta) S.meta = await api("/api/meta"); const fl = S.meta.filtros;
  const rg = () => api(`/api/reporte/rango?periodo=${RP.periodo}${RP.fecha ? "&fecha=" + RP.fecha : ""}`);
  let info = await rg(); if (!ctx.ok()) return; if (!RP.fecha) RP.fecha = info.ultima_fecha;
  view(`${ph("Reportes", "Descarga el informe para gerencia: diario, semanal o mensual, con comparación frente al periodo anterior, metas, hallazgos y recomendaciones.")}
  <div class="stack"><div class="card"><h2>1. Elige el periodo</h2><div class="tabs2">${[["diario", "Diario"], ["semanal", "Semanal"], ["mensual", "Mensual"]].map(([k, t]) => `<button data-p="${k}" class="${RP.periodo === k ? "on" : ""}">${t}</button>`).join("")}</div>
   <div class="fa" style="margin-top:16px"><label class="f">Fecha de referencia<input type="date" id="rf" value="${RP.fecha}" min="${fl.fecha_min}" max="${fl.fecha_max}"></label>
    ${esAdmin() ? `<label class="f">Supervisor<select id="rs"><option value="">Todos los equipos</option>${fl.supervisores.map(x => `<option value="${esc(x)}" ${x === RP.supervisor ? "selected" : ""}>${esc(tc(x))}</option>`).join("")}</select></label>` : `<div class="mini" style="align-self:end">Alcance: <b>tu equipo</b></div>`}</div>
   <div class="hint" id="rr"></div><p class="mini" style="margin:0">El reporte toma el periodo que contiene la fecha elegida. Último día con datos en la base: <b>${dmy(info.ultima_fecha)}</b>.</p></div>
  <div class="grid g2" style="gap:24px"><div class="card dl"><div class="hic">${ico("file")}</div><div style="flex:1"><h2>2. Informe en Excel</h2><p class="mini" style="margin:0 0 12px">Resumen ejecutivo, Supervisores, Asesores, Tendencia, Criterios y causas, Auditoría legal y Metodología. Fechas reales y gráficos.</p><a class="btn" id="bx" download>Descargar Excel</a></div></div>
   <div class="card dl"><div class="hic">${ico("file")}</div><div style="flex:1"><h2>2. Informe en PDF</h2><p class="mini" style="margin:0 0 12px">Documento listo para enviar: resumen ejecutivo, hallazgos, scorecards, auditoría legal y recomendaciones.</p><a class="btn" id="bp" download>Descargar PDF</a></div></div></div>
  ${pc("Qué incluye cada informe", `<ul class="rl">${["Resumen ejecutivo: indicadores del periodo frente al anterior y a la meta, con estado.", "Hallazgos clave redactados a partir de los datos.", "Scorecard por supervisor y por asesor, con variación.", "Criterios que más se incumplen y la causa más frecuente según los auditores.", "Auditoría legal: contratos enviados, aprobados, observados y cláusulas más falladas.", "Recomendaciones accionables y metodología."].map(t => `<li><span class="hic">${ico("ok")}</span><span>${t}</span></li>`).join("")}</ul>`)}
  ${esAdmin() ? `<div class="row"><a class="btn sec" href="#/base">${ico("shield")} Base de datos y Google Sheets</a><a class="btn sec" href="#/reglas">${ico("info")} Cómo se califica</a></div>` : ""}</div>`);
  const pintar = () => { const q = new URLSearchParams(Object.entries({ periodo: RP.periodo, fecha: RP.fecha, supervisor: RP.supervisor }).filter(([, v]) => v)).toString(); $("#bx").href = "/api/reporte.xlsx?" + q; $("#bp").href = "/api/reporte.pdf?" + q;
    $("#rr").innerHTML = `<b>${esc(info.etiqueta)}</b> · ${dmy(info.desde)} a ${dmy(info.hasta)}<br><span class="mini">Se compara con el periodo anterior: ${dmy(info.ant_desde)} a ${dmy(info.ant_hasta)}</span>`; };
  const act = async () => { info = await rg(); pintar(); }; pintar();
  $$(".tabs2 button").forEach(b => b.onclick = async () => { RP.periodo = b.dataset.p; $$(".tabs2 button").forEach(x => x.classList.toggle("on", x === b)); await act(); });
  $("#rf").onchange = async e => { RP.fecha = e.target.value || RP.fecha; await act(); }; if ($("#rs")) $("#rs").onchange = e => { RP.supervisor = e.target.value; pintar(); };
}

/* ---------- BASE DE DATOS, GOOGLE SHEETS Y APRENDIZAJE (administrador) ---------- */
async function vBase(ctx) {
  const [k, hs, ap] = await Promise.all([api("/api/conocimiento"), api("/api/hojas/estado"), api("/api/aprendizaje")]); if (!ctx.ok()) return; const top = [...k.criterios].filter(c => c.impacto != null).sort((a, b) => b.impacto - a.impacto).slice(0, 6);
  view(`${ph("Base de datos, Google Sheets y aprendizaje", "La base crece con cada auditoría: se guarda aquí y se envía a Google Sheets. El bot aprende de lo que el supervisor confirma.")}
  <div class="stack"><div class="kg">${kc("Auditorías en la base", k.n_auditorias, "list", "o", `Del ${dmy(k.periodo[0])} al ${dmy(k.periodo[1])}.`)}${kc("Con venta", k.n_ventas, "target", "g", "Las que cuentan para la nota de calidad.")}${kc("Asesores", k.n_asesores, "users", "b", "Distintos asesores auditados.")}${kc("Nota promedio", k.nota_promedio ?? "—", "chart", "o", "Promedio de toda la base.")}</div>
  ${pc("Google Sheets", `<div class="row" style="margin-bottom:12px">${hs.configurado ? pill("APROBADO", "Conectado") : pill("OBSERVADO", "Sin configurar")}<span class="mini">${hs.configurado ? `Calidad: ${hs.calidad ? "sí" : "no"} · Legal: ${hs.legal ? "sí" : "no"} · Pendientes de envío: <b>${hs.pendientes}</b>${hs.ultima_sync ? " · Última sincronización: " + esc(hs.ultima_sync) : ""}` : "Cada auditoría confirmada y cada venta validada se enviará sola a tus hojas."}</span></div>
   ${hs.ultimo_error ? `<div class="banner w">${ico("alert")}<div>Último error de Google: ${esc(hs.ultimo_error)}. El sistema reintenta solo; no se pierde nada.</div></div>` : ""}
   <p class="mini" style="margin-top:0"><b>Hoja de Calidad:</b> Auditorías · Supervisores · Asesores · Criterios. <b>Hoja Legal:</b> Ventas auditadas · Detalle de cláusulas · Resumen por asesor. No se envían datos personales del cliente.</p>
   ${hs.configurado ? `<div class="row"><button class="btn" data-h="sincronizar">Sincronizar ahora</button><button class="btn sec" data-h="sembrar">Enviar toda la base a Google Sheets</button><button class="btn sec" data-h="traer">Traer filas nuevas desde Google Sheets</button></div>`
     : `<div class="hint">Para conectarla: crea las dos hojas en tu carpeta de Drive, pega el script de <b>google_apps_script/Code.gs</b> en cada una y define en Render <b>SHEETS_CALIDAD_URL</b>, <b>SHEETS_LEGAL_URL</b> y <b>SHEETS_SECRETO</b>. Pasos en <b>GOOGLE_SHEETS.md</b>.</div>`}`)}
  ${pc("El bot aprende con cada audio", `<div class="grid g4" style="gap:14px"><div><div class="mini">Audios confirmados</div><b style="font-size:26px">${ap.audios_confirmados}</b></div><div><div class="mini">Acierto del bot</div><b style="font-size:26px">${ap.acierto ?? "—"}${ap.acierto != null ? "%" : ""}</b></div><div><div class="mini">Criterios que ya decide solo</div><b style="font-size:26px">${ap.criterios_activos} de 15</b></div><div><div class="mini">Palabras de clientes aprendidas</div><b style="font-size:26px">${ap.legal.palabras_aprendidas}</b></div></div>
   ${ap.curva.length > 1 ? `<h3 style="margin-top:18px">Acierto acumulado a medida que se confirman audios</h3>${linea(ap.curva.map(c => ({ x: String(c.audios), y: c.acierto ?? 0, t: c.audios + " audios" })))}` : `<p class="mini" style="margin:14px 0 0">Todavía no hay suficientes audios confirmados para mostrar la curva. Cada auditoría que el supervisor confirme o corrija enseña al bot.</p>`}
   <p class="mini" style="margin:12px 0 0">Con ${ap.minimo_ejemplos} o más audios confirmados por criterio, el bot empieza a resolver solo lo que antes dejaba en duda y avisa cuando sus audios anteriores contradicen una regla. Las correcciones del supervisor siempre mandan.</p>`)}
  ${pc("Lo que el bot aprendió de la base", `<ul class="rl">${k.reglas.map(r => `<li><span class="hic">${ico("bulb")}</span><span>${esc(r)}</span></li>`).join("")}</ul>`)}
  <div class="two2">${pc("Qué criterios más bajan la nota", `<p class="mini" style="margin-top:0">Puntos que pierde la nota cuando el criterio se incumple.</p>${hbars(top.map(c => ({ label: c.nombre, sub: c.pilar, value: c.impacto, color: "var(--bad)" })), { max: Math.max(20, top[0] ? top[0].impacto : 20), suf: " pts" })}`)}
   ${pc("Cómo justifican los auditores un «NO»", k.criterios.filter(c => c.motivos.length).sort((a, b) => b.tasa_no - a.tasa_no).slice(0, 4).map(c => `<div class="cr"><div class="mn"><b>${esc(c.nombre)}</b><div class="ev">${c.motivos.slice(0, 3).map(m => `«${esc(m.texto)}» (${m.n})`).join("<br>")}</div></div></div>`).join(""))}</div>
  <div class="card"><h2>Cargar otra base de datos</h2><p class="mini" style="margin-top:-4px">Sube un Excel (.xlsx) o CSV con auditorías. Si las columnas cambian de nombre o de orden, el bot las reconoce y te muestra qué entendió antes de importar.</p>
   <input type="file" id="bf" accept=".xlsx,.xlsm,.csv" hidden><div class="drop" id="bd">${ico("up")}<b>Elegir archivo Excel o CSV</b><span class="mini">Máximo 60 MB</span></div><div id="bp"></div></div></div>`);
  $$("[data-h]").forEach(b => b.onclick = async () => { b.disabled = true; try { const r = await api("/api/hojas/" + b.dataset.h, {}); toast(b.dataset.h === "traer" ? `Filas leídas ${r.filas_leidas} · nuevas ${r.insertadas}` : b.dataset.h === "sembrar" ? `Enviadas ${r.auditorias} auditorías` : `Enviados ${r.enviados} · pestañas actualizadas ${r.pestanas_actualizadas}`); vBase(ctx); } catch (e) { toast(e.message, 1); b.disabled = false; } });
  $("#bd").onclick = () => $("#bf").click();
  $("#bf").onchange = async e => { const f = e.target.files[0]; if (!f) return; $("#bp").innerHTML = '<div class="mini mt">Leyendo el archivo…</div>';
    try { const r = await fetch("/api/base/analizar", { method: "POST", headers: { "X-Filename": f.name }, body: f }), a = await r.json(); if (!r.ok) throw new Error(a.error);
      $("#bp").innerHTML = `<div class="hint"><b>${esc(f.name)}</b> · hoja «${esc(a.hoja)}» · ${a.filas} filas</div>
       ${a.valida ? `<div class="banner i">${ico("ok")}<div>Entendí la estructura de esta base. Revisa las columnas detectadas y confirma.</div></div>` : `<div class="banner w">${ico("alert")}<div><b>No puedo importar esta base todavía.</b>${a.faltan.length ? `<br>Faltan columnas obligatorias: ${a.faltan.map(esc).join(", ")}.` : ""}${a.criterios_sin_columna.length ? `<br>No encontré los criterios: ${a.criterios_sin_columna.map(esc).join(", ")}.` : ""}</div></div>`}
       ${a.advertencias.map(w => `<div class="mini" style="color:var(--warn)">• ${esc(w)}</div>`).join("")}<details class="tr mt"><summary>Ver las ${a.columnas.length} columnas detectadas</summary>${a.columnas.map(c => `<div class="cr" style="padding:8px 0"><div class="mn"><b>${esc(c.campo)}</b></div><span class="mini">← «${esc(c.columna)}» (${Math.round(c.confianza * 100)}%)</span></div>`).join("")}</details>
       ${a.valida ? `<div class="row mt"><button class="btn" id="ia">Agregar a la base actual</button><button class="btn sec" id="ir">Reemplazar la base actual</button></div>` : ""}`;
      const imp = async modo => { if (modo === "reemplazar" && !confirm("Se reemplazarán las auditorías históricas actuales. ¿Continuar?")) return; try { const x = await api("/api/base/importar", { token: a.token, modo }); toast(`Importadas ${x.insertadas} auditorías` + (x.coincide_nota != null ? ` · la nota recalculada coincide en ${x.coincide_nota}%` : "")); vBase(ctx); } catch (er) { toast(er.message, 1); } };
      if ($("#ia")) { $("#ia").onclick = () => imp("agregar"); $("#ir").onclick = () => imp("reemplazar"); } } catch (er) { $("#bp").innerHTML = `<div class="banner w">${ico("alert")}<div>${esc(er.message)}</div></div>`; } };
}

/* ---------- MI DESEMPEÑO (asesor): auditoría legal ---------- */
async function vMiLegal(ctx) {
  const d = await api("/api/mi/legal"); if (!ctx.ok()) return;
  view(`${ph("Mi desempeño", "Cómo te va en la auditoría legal: ventas que subiste y qué corregir para que se aprueben a la primera.", `<a class="btn" href="#/subir">${ico("plus")} Subir una venta</a>`)}
  <div class="stack"><div class="kg">${kc("Ventas enviadas", d.total, "inbox", "o", "Las que subiste a la auditoría legal.")}${kc("Aprobadas", d.pct_aprobadas == null ? "—" : d.pct_aprobadas + "%", "shield", "g", `${d.aprobadas} de ${d.total} se aprobaron a la primera.`)}
   ${kc("Contrato leído", d.contrato_prom == null ? "—" : d.contrato_prom + "%", "target", "b", "Promedio de cumplimiento. Mínimo para aprobar: 70%.")}${kc("Cliente entendible", d.claridad_prom == null ? "—" : d.claridad_prom + "%", "bell", "o", "Promedio de respuestas claras. Mínimo: 80%.")}</div>
  ${d.total ? pc("Qué reforzar", d.clausulas_falladas.length ? d.clausulas_falladas.map(c => `<div class="cr"><div class="mn"><b>${esc(c.nombre)}</b><div class="mini">No se cumplió por completo en ${c.n} venta(s).</div></div></div>`).join("") : '<div class="empty">¡Todas tus ventas cumplieron todas las partes del contrato!</div>') : ""}
  ${pc("Mis últimas ventas", d.ultimas.length ? d.ultimas.map(v => `<a class="cr" href="#/venta/${v.id}"><div class="mn"><b>Cliente: ${esc(tc(v.cliente || "—"))}</b><div class="mini">${esc(String(v.fecha).slice(0, 16))} · contrato ${fmt(v.pct_contrato, 0)}%</div></div>${pillE(v.final)}</a>`).join("") : `<div class="empty">Todavía no has subido ventas.<br><a class="btn mt" href="#/subir">${ico("plus")} Subir mi primera venta</a></div>`)}</div>`);
}

/* ---------- REGLAS ---------- */
async function vReglas(ctx) {
  if (!S.meta) S.meta = await api("/api/meta"); if (!ctx.ok()) return; const m = S.meta, mt = m.metas;
  view(`${ph(esSup() ? "Cómo se califica" : "Cómo se valida", "Las reglas que usa el sistema, explicadas sin tecnicismos.")}
  <div class="stack">${pc("Dos paneles, dos objetivos", `<div class="grid g2" style="gap:16px"><div class="card" style="box-shadow:none"><b>Auditoría de calidad</b> <span class="mini">· supervisor</span><p style="margin:8px 0 0;font-size:13.5px">El supervisor sube el audio de cualquier llamada. El bot evalúa 15 criterios y propone la <b>nota de calidad (0 a 100)</b>. Solo este panel usa esa nota.</p></div>
    <div class="card" style="box-shadow:none"><b>Auditoría legal</b> <span class="mini">· asesor y supervisor</span><p style="margin:8px 0 0;font-size:13.5px">El asesor sube el audio de la lectura del contrato y su plantilla. El bot valida y decide si la venta <b>puede subir al sistema de ventas</b>. El supervisor resuelve las observadas.</p></div></div>`)}
  ${pc("Auditoría legal: ¿la venta puede subir al sistema de ventas?", `<div class="grid g3" style="gap:16px">${[["APROBADO", "Cumple 70% o más del contrato, al menos 80% de las respuestas del cliente se entienden y el cliente dijo «sí acepto» y autorizó el uso de sus datos."], ["OBSERVADO", "Cumple 70% o más, pero el cliente se entiende poco o algo quedó a medias. El supervisor escucha y decide."], ["RECHAZADO", "Cumple menos de 70%, o el cliente no dijo «sí acepto», o no autorizó el uso de sus datos."]].map(([e, t]) => `<div class="card" style="box-shadow:none">${pillE(e)}<p style="margin:10px 0 0;font-size:13.5px">${t}</p></div>`).join("")}</div>`)}
  ${esSup() ? pc("Nota de calidad de la llamada (0 a 100)", `<p class="mini" style="margin-top:0">15 criterios en 4 pilares. Excelente: 85 o más · Aceptable: 70 a 84 · Deficiente: menos de 70.</p>${Object.entries(m.pilares).map(([k, p]) => `<div class="cr"><div class="mn"><b>${p.modelo}</b><div class="mini">${m.criterios.filter(c => c.pilar === k).map(c => esc(c.nombre)).join(" · ")}</div></div><b>${Math.round(p.peso * 100)} pts</b></div>`).join("")}`) +
   pc("Metas de gestión", `<ul class="m"><li><b>Meta cumplida:</b> nota promedio de ${mt.nota} o más.</li><li><b>Meta superada:</b> ${mt.superada} o más.</li><li><b>Ventas con nota baja:</b> máximo ${mt.deficientes}% de las ventas auditadas con nota menor a 70.</li></ul>`) : ""}
  ${pc("El bot aprende", `<p style="margin:0;font-size:13.5px">Cada auditoría que el supervisor confirma o corrige enseña al bot: con más audios resuelve solo más criterios y entiende mejor cómo hablan los clientes. Las correcciones del supervisor siempre mandan.</p>`)}
  ${pc("Qué falta validar", `<ul class="m"><li>El reconocimiento de voz y las validaciones se probaron con conversaciones de ejemplo; falta medirlos con audios reales.</li><li>«Respuestas del cliente que se entienden» es una medida aproximada hasta contrastarla con audios reales.</li><li>Si la base cargada es simulada, el sistema lo avisa en el Dashboard y en los reportes.</li></ul>`)}</div>`);
}

/* ============ arranque ============ */
async function arrancar() {
  shell(); S.meta = null;
  try { S.meta = await api("/api/meta"); } catch (e) { return; }
  const h = location.hash.replace(/^#\/?/, "");
  if (!h) location.hash = "#/" + (esSup() ? "asesores" : "subir"); else router();
  badgePend();
}
(async () => {
  try { const yo = await fetch("/api/yo").then(r => r.json()); S.auth = yo.auth; if (yo.usuario) { S.user = yo.usuario; S.rol = yo.rol; S.ida = yo.id_asesor; S.ids = yo.id_supervisor; arrancar(); } else vLogin(); }
  catch (e) { $("#root").innerHTML = '<div class="lg"><div class="lgr"><div class="card">No se pudo conectar con el servidor.</div></div></div>'; }
})();

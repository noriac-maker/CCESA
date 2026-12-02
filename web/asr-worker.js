/* Transcripción en el navegador (Whisper vía transformers.js). El audio NO sale del equipo del usuario;
   solo se descarga el modelo la primera vez (queda en caché). Requiere internet para cargar la librería y el modelo.
   Worker persistente. Mensajes:  {tipo:"cargar", modelo}  ·  {tipo:"transcribir", id, modelo, canales, ventanas, sr}
   Responde: descarga {modelo, mb, total, pct} · cargado {modelo} · estado {id, etapa} · avance {id, hecho, total} · listo {id, resultados} · error {id, etapa, mensaje} */
import { pipeline } from "https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.0.2";

const CACHE = {};   // modelo -> promesa del pipeline (compartida entre la precarga y la transcripción)
function cargar(modelo) {
  if (!CACHE[modelo]) {
    const arch = {};
    CACHE[modelo] = pipeline("automatic-speech-recognition", modelo, {
      progress_callback: (p) => {
        if (!p.file || (p.status !== "progress" && p.status !== "done")) return;
        const a = arch[p.file] || (arch[p.file] = { loaded: 0, total: 0 });
        if (p.status === "progress") { a.loaded = p.loaded || 0; a.total = p.total || a.total; } else a.loaded = a.total;
        let l = 0, t = 0; for (const x of Object.values(arch)) { l += x.loaded; t += x.total; }
        self.postMessage({ tipo: "descarga", modelo, mb: l / 1048576, total: t / 1048576, pct: t ? 100 * l / t : 0 });
      },
    }).then(asr => { self.postMessage({ tipo: "cargado", modelo }); return asr; },
      err => { delete CACHE[modelo]; throw err; });
  }
  return CACHE[modelo];
}

const texto = (o) => String((o && o.text) || "").trim();
async function transcribir({ id, modelo, canales, ventanas, sr }) {
  let etapa = "descarga";
  try {
    const asr = await cargar(modelo);
    etapa = "transcripcion";
    const total = ventanas.reduce((s, vs) => s + vs.reduce((t, v) => t + (v.fin - v.ini), 0), 0); let hecho = 0;
    self.postMessage({ tipo: "estado", id, etapa, total });
    const resultados = [];
    for (let i = 0; i < canales.length; i++) {
      const segs = [];
      for (const v of ventanas[i]) {
        const trozo = canales[i].subarray(Math.floor(v.ini * sr), Math.ceil(v.fin * sr)), dur = v.fin - v.ini;
        try {         // ventana ≤ 28 s: entra entera en Whisper, sin unir trozos (chunking)
          const out = await asr(trozo, { language: "spanish", task: "transcribe", return_timestamps: true });
          if (out.chunks && out.chunks.length) for (const c of out.chunks) {
            const ts = c.timestamp || [], a = ts[0] == null ? 0 : ts[0], b = ts[1] == null ? dur : ts[1];
            segs.push({ ini: v.ini + a, fin: v.ini + Math.min(b, dur), texto: String(c.text || "").trim() });
          } else segs.push({ ini: v.ini, fin: v.fin, texto: texto(out) });
        } catch (e) {  // plan B: la misma ventana sin marcas de tiempo; la marca es el inicio de la ventana
          segs.push({ ini: v.ini, fin: v.fin, texto: texto(await asr(trozo, { language: "spanish", task: "transcribe" })) });
        }
        hecho += dur;
        self.postMessage({ tipo: "avance", id, hecho, total, canal: i, ncan: canales.length });
      }
      resultados.push(segs.filter(s => s.texto));
    }
    self.postMessage({ tipo: "listo", id, resultados });
  } catch (err) {
    self.postMessage({ tipo: "error", id, etapa, modelo, mensaje: String((err && err.message) || err) });
  }
}

self.onmessage = (e) => {
  const d = e.data || {};
  if (d.tipo === "cargar") cargar(d.modelo).catch(err => self.postMessage({ tipo: "error", id: null, etapa: "descarga", modelo: d.modelo, mensaje: String((err && err.message) || err) }));
  else if (d.tipo === "transcribir") transcribir(d);
};

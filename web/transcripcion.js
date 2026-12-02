/* Ayudas puras de transcripción (sin DOM): se usan en la app y se prueban con node. */
(function (root) {
  const ROL = /^\s*(ASESOR|ASESORA|AGENTE|EJECUTIV[OA]|VENDEDOR|CLIENTE)\s*:/i;
  function tieneEtiquetas(t) { return /^\s*(ASESOR|ASESORA|AGENTE|CLIENTE)\s*:/im.test(t || ""); }
  /** resultados: [[{ini,fin,texto}]] por canal. canalAsesor: índice del canal del asesor o null (mono / mezcla). */
  function unirCanales(resultados, canalAsesor) {
    if (resultados.length === 1 || canalAsesor == null) {
      return resultados[0].map(s => s.texto).filter(Boolean).join("\n");
    }
    const seg = [];
    resultados.forEach((canal, i) => canal.forEach(s => {
      if (s.texto) seg.push({ ini: s.ini || 0, rol: i === canalAsesor ? "ASESOR" : "CLIENTE", texto: s.texto });
    }));
    seg.sort((a, b) => a.ini - b.ini);
    const lineas = [];
    for (const s of seg) {
      const u = lineas[lineas.length - 1];
      if (u && u.rol === s.rol) u.texto += " " + s.texto; else lineas.push({ ...s });
    }
    return lineas.map(l => `${l.rol}: ${l.texto}`).join("\n");
  }
  function alternar(texto) {
    if (tieneEtiquetas(texto)) return texto;
    return texto.split(/\n+/).filter(l => l.trim()).map((l, i) => `${i % 2 ? "CLIENTE" : "ASESOR"}: ${l.trim()}`).join("\n");
  }
  function invertir(texto) {
    return texto.split("\n").map(l => /^\s*ASESOR[A]?\s*:/i.test(l) ? l.replace(/^\s*ASESOR[A]?\s*:/i, "CLIENTE:")
      : /^\s*CLIENTE\s*:/i.test(l) ? l.replace(/^\s*CLIENTE\s*:/i, "ASESOR:") : l).join("\n");
  }
  /** Detecta dónde hay voz para que Whisper no procese silencios (ahí inventa texto y se vuelve lento).
      pcm: Float32Array mono; sr: muestras por segundo. Devuelve ventanas [{ini, fin}] en segundos, de 28 s como máximo. */
  function segmentar(pcm, sr) {
    const paso = Math.max(1, Math.round(sr * 0.02)), nm = Math.floor(pcm.length / paso), dur = pcm.length / sr, db = new Float32Array(nm);
    let pico = 0;
    for (let k = 0; k < nm; k++) {
      let s = 0; for (let i = k * paso, f = i + paso; i < f; i++) { const v = pcm[i]; s += v * v; if (v > pico) pico = v; else if (-v > pico) pico = -v; }
      db[k] = 10 * Math.log10(s / paso + 1e-12);
    }
    for (let i = nm * paso; i < pcm.length; i++) pico = Math.max(pico, Math.abs(pcm[i]));
    const fijas = () => { const v = []; for (let t = 0; t < dur; t += 28) v.push({ ini: t, fin: Math.min(dur, t + 28) }); return v; };
    if (!nm) return 20 * Math.log10(pico + 1e-12) > -45 ? fijas() : [];
    const ord = Float32Array.from(db).sort(), pct = p => ord[Math.min(nm - 1, Math.floor(p / 100 * nm))];
    const umbral = Math.max(pct(15) + 8, pct(95) - 40, -55), t = paso / sr, MARGEN = 0.25, HUECO = 0.8, MAX = 28, CORTE = 4;
    const voz = [];                       // tramos con voz (con margen y uniendo huecos cortos)
    for (let k = 0; k < nm; k++) {
      if (db[k] <= umbral) continue;
      let j = k; while (j + 1 < nm && db[j + 1] > umbral) j++;
      const a = Math.max(0, k * t - MARGEN), b = Math.min(dur, (j + 1) * t + MARGEN), u = voz[voz.length - 1];
      if (u && a - u.fin < HUECO) u.fin = Math.max(u.fin, b); else voz.push({ ini: a, fin: b });
      k = j;
    }
    if (!voz.length) return 20 * Math.log10(pico + 1e-12) > -45 ? fijas() : [];
    const ven = [];                       // ventanas contiguas de hasta 28 s; ventana nueva si el silencio supera 4 s
    for (const v of voz) {
      let a = v.ini;
      while (a < v.fin) {
        const u = ven[ven.length - 1];
        if (u && a - u.fin <= CORTE && u.fin - u.ini < MAX) { const b = Math.min(v.fin, u.ini + MAX); if (b > u.fin) { u.fin = b; a = b; continue; } }
        const b = Math.min(v.fin, a + MAX); ven.push({ ini: a, fin: b }); a = b;
      }
    }
    return ven.map(v => ({ ini: Math.round(v.ini * 1000) / 1000, fin: Math.round(v.fin * 1000) / 1000 }));
  }
  const api = { tieneEtiquetas, unirCanales, alternar, invertir, segmentar };
  if (typeof module !== "undefined") module.exports = api; else root.Transcripcion = api;
})(typeof self !== "undefined" ? self : this);

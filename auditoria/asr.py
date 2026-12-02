"""Transcripción de audio (ASR) y cálculo de WER. Requiere `pip install faster-whisper` (opcional)."""
import re

_modelo = None


def disponible():
    try:
        import faster_whisper  # noqa: F401
        return True
    except ImportError:
        return False


def transcribir(ruta_audio, modelo="small", idioma="es"):
    """Devuelve texto plano. Whisper no separa hablantes: el auditor (o un módulo de diarización) debe
    etiquetar ASESOR:/CLIENTE: para que el extractor pueda atribuir cada frase."""
    global _modelo
    if not disponible():
        raise RuntimeError("faster-whisper no está instalado: pip install faster-whisper")
    from faster_whisper import WhisperModel
    if _modelo is None:
        _modelo = WhisperModel(modelo, device="cpu", compute_type="int8")
    segs, _ = _modelo.transcribe(ruta_audio, language=idioma, vad_filter=True, beam_size=1, condition_on_previous_text=False)
    return "\n".join(s.text.strip() for s in segs)


def wer(referencia, hipotesis):
    """Tasa de error de palabras (distancia de edición a nivel de palabra)."""
    r = re.findall(r"\w+", referencia.lower())
    h = re.findall(r"\w+", hipotesis.lower())
    if not r:
        return 0.0 if not h else 1.0
    prev = list(range(len(h) + 1))
    for i, rw in enumerate(r, 1):
        cur = [i]
        for j, hw in enumerate(h, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (rw != hw)))
        prev = cur
    return prev[-1] / len(r)


_ALUCINA = re.compile(r"subtitulos realizados|amara\.org|gracias por ver|suscribete|no olvides suscribirte|dotsub|www\.", re.I)


def depurar(texto):
    """Quita lo que el reconocedor INVENTA cuando hay silencio o ruido (frases de subtítulos, repeticiones en bucle):
    el bot solo debe analizar lo que realmente se escuchó."""
    import unicodedata
    out, vistos = [], {}
    for l in (texto or "").splitlines():
        n = "".join(c for c in unicodedata.normalize("NFD", l.lower()) if unicodedata.category(c) != "Mn")
        if not l.strip() or _ALUCINA.search(n):
            continue
        k = re.sub(r"^\s*(asesor|cliente)\s*:\s*", "", n).strip()
        vistos[k] = vistos.get(k, 0) + 1
        if vistos[k] <= 2:
            out.append(l)
    return "\n".join(out)


# ---------------------------------------------------------------- audio por canales (servidor; requiere ffmpeg y, para transcribir, faster-whisper)
import array, math, subprocess


def _pcm(ruta, canal=None):
    """Audio a 16 kHz, mono, float32. canal=0/1 extrae ese canal; None mezcla ambos."""
    af = f"pan=mono|c0=c{canal}" if canal is not None else "pan=mono|c0=0.5*c0+0.5*c1"
    out = subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", ruta, "-af", af, "-ar", "16000", "-f", "f32le", "pipe:1"], capture_output=True, check=True).stdout
    a = array.array("f"); a.frombytes(out); return a


def num_canales(ruta):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=channels", "-of", "csv=p=0", ruta], capture_output=True, text=True)
    return int(r.stdout.strip() or 1)


def correlacion(a, b, paso=40):
    n = min(len(a), len(b)); sab = saa = sbb = 0.0
    for i in range(0, n, paso):
        sab += a[i] * b[i]; saa += a[i] * a[i]; sbb += b[i] * b[i]
    return sab / math.sqrt(saa * sbb + 1e-12)


def canales_identicos(ruta, umbral=0.98):
    """True si el audio es estéreo pero ambos canales son el mismo sonido (no hay asesor y cliente por separado)."""
    return num_canales(ruta) >= 2 and correlacion(_pcm(ruta, 0), _pcm(ruta, 1)) > umbral


def unir_canales(resultados, canal_asesor):
    """resultados: [[{ini,fin,texto}]] por canal. Con un solo canal devuelve las líneas sin etiquetar (la atribución la hace hablantes.py)."""
    if len(resultados) == 1 or canal_asesor is None:
        return "\n".join(s["texto"] for s in resultados[0] if s["texto"])
    seg = sorted(({"ini": s["ini"], "rol": "ASESOR" if i == canal_asesor else "CLIENTE", "texto": s["texto"]} for i, c in enumerate(resultados) for s in c if s["texto"]), key=lambda x: x["ini"])
    lineas = []
    for s in seg:
        if lineas and lineas[-1]["rol"] == s["rol"]: lineas[-1]["texto"] += " " + s["texto"]
        else: lineas.append(dict(s))
    return "\n".join(f"{l['rol']}: {l['texto']}" for l in lineas)


def _whisper(modelo="small"):
    global _modelo
    if not disponible(): raise RuntimeError("faster-whisper no está instalado en el servidor")
    from faster_whisper import WhisperModel
    import numpy as np
    if _modelo is None: _modelo = WhisperModel(modelo, device="cpu", compute_type="int8")
    def f(pcm):
        segs, _ = _modelo.transcribe(np.frombuffer(pcm.tobytes(), dtype="float32"), language="es", vad_filter=True,
                                      beam_size=1, condition_on_previous_text=False)   # más rápido y sin repetir texto inventado
        return [dict(ini=s.start, fin=s.end, texto=s.text.strip()) for s in segs]
    return f


def transcribir_estereo(ruta, canal_asesor=0, modelo="small", transcriptor=None):
    """Transcribe lo que SE ESCUCHA. Con canales realmente separados etiqueta ASESOR/CLIENTE; con canales idénticos o mono
    transcribe una sola vez y deja las líneas sin etiquetar. Devuelve (texto, separado_por_canal)."""
    tr = transcriptor or _whisper(modelo)
    if num_canales(ruta) >= 2 and not canales_identicos(ruta) and canal_asesor in (0, 1):
        return unir_canales([tr(_pcm(ruta, 0)), tr(_pcm(ruta, 1))], canal_asesor), True
    return unir_canales([tr(_pcm(ruta))], None), False

"""El bot APRENDE con cada audio que el supervisor confirma o corrige.
  * Calidad: clasificador Naive Bayes por criterio (explicable) entrenado con las transcripciones de las auditorías confirmadas.
    Resuelve los criterios en REVISAR cuando ya tiene evidencia suficiente y avisa cuando sus audios anteriores contradicen una regla.
  * Legal: vocabulario real de los clientes (palabras de las ventas que el supervisor aprobó) para medir mejor si el cliente se entiende.
Sin audios confirmados el bot usa solo reglas; cuantos más se suben, más decide por sí mismo."""
import math, re
from . import config as C, extractor

MIN_EJ, MIN_CLASE, UMBRAL_RESOLVER, UMBRAL_DUDA = 12, 3, 0.85, 0.90
_STOP = set("de la el en y a que es se lo un una por con para al del los las su mi me le ya o".split())
_CACHE = {"n": -1, "m": None, "db": None}


def _feats(texto):
    toks = [t for t in re.findall(r"[a-z0-9]+", extractor._norm(texto)) if (len(t) > 2 or t in ("no", "si")) and t not in _STOP]
    return set(toks) | {a + "_" + b for a, b in zip(toks, toks[1:])}


def texto_asesor(transcripcion):
    t = extractor.parsear(transcripcion or "")
    return " ".join([x["raw"] for x in t if x["rol"] == "A"] or [x["raw"] for x in t])


class Modelo:
    def __init__(self, datos):
        self.n = len(datos); self.cl = {}
        for f, etiquetas in datos:
            for cid, y in etiquetas.items():
                d = self.cl.setdefault(cid, {"n": {}, "df": {}}); d["n"][y] = d["n"].get(y, 0) + 1
                for x in f: d["df"].setdefault(y, {})[x] = d["df"].get(y, {}).get(x, 0) + 1

    def ejemplos(self, cid):
        return sum(self.cl.get(cid, {"n": {}})["n"].values())

    def activo(self, cid):
        d = self.cl.get(cid)
        return bool(d) and sum(d["n"].values()) >= MIN_EJ and sum(1 for v in d["n"].values() if v >= MIN_CLASE) >= 2

    def predecir(self, cid, f):
        if not self.activo(cid):
            return None
        d = self.cl[cid]; clases = [y for y, v in d["n"].items() if v >= MIN_CLASE]; tot = sum(d["n"][y] for y in clases)
        conocidas = [x for x in f if any(x in d["df"].get(y, {}) for y in clases)]
        T = max(1.0, math.sqrt(len(conocidas) / 8))                      # modera la sobreconfianza de Naive Bayes
        sc = {y: (math.log(d["n"][y] / tot) + sum(math.log((d["df"].get(y, {}).get(x, 0) + 1) / (d["n"][y] + 2)) for x in conocidas)) / T for y in clases}
        m = max(sc.values()); e = {y: math.exp(v - m) for y, v in sc.items()}; z = sum(e.values()); p = {y: v / z for y, v in e.items()}
        y = max(p, key=p.get); return y, round(p[y], 3)


def _clave_db(con):
    return con.execute("PRAGMA database_list").fetchone()[2]


def modelo(con):
    n = con.execute("""SELECT COUNT(*) FROM auditoria a WHERE a.origen='bot' AND a.estado IN ('VALIDADA','CORREGIDA')
        AND EXISTS(SELECT 1 FROM transcripcion t WHERE t.id_llamada=a.id_llamada)""").fetchone()[0]
    if _CACHE["n"] == n and _CACHE["m"] is not None and _CACHE["db"] == _clave_db(con):
        return _CACHE["m"]
    datos = []
    for a in con.execute("""SELECT a.id_auditoria ida, t.texto FROM auditoria a JOIN transcripcion t ON t.id_llamada=a.id_llamada
            WHERE a.origen='bot' AND a.estado IN ('VALIDADA','CORREGIDA') GROUP BY a.id_auditoria"""):
        et = {r[0]: r[1] for r in con.execute("SELECT id_criterio, valor_final FROM auditoria_criterio WHERE id_auditoria=? AND valor_final IN ('SI','NO','No Aplica')", (a["ida"],))}
        datos.append((_feats(texto_asesor(a["texto"])), et))
    m = Modelo(datos); _CACHE.update(n=n, m=m, db=_clave_db(con)); return m


def ajustar(m, transcripcion, criterios):
    """Aplica lo aprendido sobre la propuesta por reglas. Devuelve cuántos criterios cambió o puso en duda."""
    f = _feats(texto_asesor(transcripcion)); cambios = 0
    for cid, r in criterios.items():
        if r["valor"] == "Sin contacto":
            continue
        pr = m.predecir(cid, f)
        if not pr:
            continue
        y, p = pr
        if r["valor"] == C.REVISAR and p >= UMBRAL_RESOLVER:
            criterios[cid] = dict(r, valor=y, confianza=min(0.8, p), razon=f"Aprendido de {m.ejemplos(cid)} audios confirmados por el supervisor", aprendido=True); cambios += 1
        elif r["valor"] in ("SI", "NO", "No Aplica") and y != r["valor"] and p >= UMBRAL_DUDA:
            r["confianza"] = min(r["confianza"], 0.5); r["razon"] = (r.get("razon") or "") + f" · Atención: en audios confirmados, conversaciones parecidas se calificaron «{y}»"; r["duda_aprendida"] = True; cambios += 1
    return cambios


def estadisticas(con, id_supervisor=None):
    m = modelo(con)
    filtro = " AND a.id_llamada IN (SELECT l.id_llamada FROM llamada l JOIN asesor s ON s.id_asesor=l.id_asesor WHERE s.id_supervisor=%d)" % int(id_supervisor) if id_supervisor else ""
    aud = con.execute(f"SELECT a.id_auditoria id FROM auditoria a WHERE a.origen='bot' AND a.estado IN ('VALIDADA','CORREGIDA'){filtro} ORDER BY a.id_auditoria").fetchall()
    curva, acum_ok, acum_t = [], 0, 0
    for i, a in enumerate(aud, 1):
        r = con.execute("SELECT COUNT(*) t, SUM(valor_bot=valor_final) k FROM auditoria_criterio WHERE id_auditoria=? AND valor_bot IS NOT NULL AND valor_bot!='REVISAR'", (a["id"],)).fetchone()
        acum_ok += r["k"] or 0; acum_t += r["t"] or 0
        if i % 5 == 0 or i == len(aud):
            curva.append(dict(audios=i, acierto=round(100 * acum_ok / acum_t, 1) if acum_t else None))
    leg = con.execute("""SELECT COUNT(*) n, SUM(estado='OBSERVADO') ob, SUM(estado='OBSERVADO' AND decision='APROBADO') oa, SUM(estado='OBSERVADO' AND decision IS NOT NULL) od FROM validacion""").fetchone()
    return dict(audios_confirmados=len(aud), minimo_ejemplos=MIN_EJ, criterios_activos=sum(1 for c in C.CRITERIOS if m.activo(c["id"])),
                criterios=[dict(id=c["id"], nombre=c["nombre"], ejemplos=m.ejemplos(c["id"]), activo=m.activo(c["id"])) for c in C.CRITERIOS],
                acierto=curva[-1]["acierto"] if curva else None, curva=curva,
                legal=dict(enviadas=leg["n"] or 0, observadas=leg["ob"] or 0, decididas=leg["od"] or 0,
                           observadas_aprobadas_pct=round(100 * (leg["oa"] or 0) / leg["od"], 1) if leg["od"] else None,
                           palabras_aprendidas=con.execute("SELECT COUNT(*) FROM vocabulario WHERE n>=3").fetchone()[0]))

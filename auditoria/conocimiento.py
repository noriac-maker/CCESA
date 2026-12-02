"""Lo que el bot APRENDE de la base de auditorías. No es una caja negra: son estadísticas y reglas explicables que se
recalculan cada vez que entra una base nueva, de modo que el bot razona con los datos que tiene y no con un patrón fijo.
  * Aplicabilidad: en qué criterios el auditor marca «No Aplica» según haya o no venta.
  * Motivos: con qué palabras los auditores justifican cada «NO» (el bot redacta igual).
  * Impacto: cuántos puntos de nota se pierden cuando se incumple cada criterio.
  * Tasa de incumplimiento por criterio."""
import re
from . import config as C, extractor

MIN_BASE = 30      # auditorías mínimas para que el bot confíe en lo aprendido


def aprender(con):
    base = ("FROM auditoria_criterio ac JOIN auditoria a ON a.id_auditoria=ac.id_auditoria JOIN llamada l ON l.id_llamada=a.id_llamada "
            "WHERE a.nota IS NOT NULL AND a.auditable=1 AND a.origen='historico'")
    g = con.execute(f"""SELECT COUNT(DISTINCT a.id_auditoria) n, COUNT(DISTINCT CASE WHEN l.venta_concretada=1 THEN a.id_auditoria END) nv,
        COUNT(DISTINCT l.id_asesor) na, MIN(l.fecha_monitoreo) d0, MAX(l.fecha_monitoreo) d1 {base}""").fetchone()
    nota = con.execute(f"SELECT AVG(a.nota) FROM auditoria a JOIN llamada l ON l.id_llamada=a.id_llamada WHERE a.nota IS NOT NULL AND a.origen='historico'").fetchone()[0]
    crit = []
    for c in C.CRITERIOS:
        r = con.execute(f"""SELECT SUM(l.venta_concretada=1) nv, SUM(l.venta_concretada=0) nn,
            SUM(l.venta_concretada=1 AND ac.valor_final='No Aplica') nav, SUM(l.venta_concretada=0 AND ac.valor_final='No Aplica') nan,
            SUM(ac.valor_final='NO') no, SUM(ac.valor_final IN ('SI','NO')) ap,
            AVG(CASE WHEN ac.valor_final='SI' THEN a.nota END) ns, AVG(CASE WHEN ac.valor_final='NO' THEN a.nota END) nno {base} AND ac.id_criterio=?""", (c["id"],)).fetchone()
        mot = [dict(texto=t, n=n) for t, n in con.execute(f"""SELECT ac.observacion, COUNT(*) {base} AND ac.id_criterio=? AND ac.valor_final='NO'
            AND ac.observacion IS NOT NULL GROUP BY ac.observacion ORDER BY 2 DESC LIMIT 6""", (c["id"],))]
        crit.append(dict(id=c["id"], nombre=c["nombre"], pilar=c["pilar"], n_venta=r["nv"] or 0, n_no_venta=r["nn"] or 0,
                         na_venta=round((r["nav"] or 0) / r["nv"], 3) if r["nv"] else 0, na_no_venta=round((r["nan"] or 0) / r["nn"], 3) if r["nn"] else 0,
                         tasa_no=round(100 * (r["no"] or 0) / r["ap"], 1) if r["ap"] else 0,
                         impacto=round(r["ns"] - r["nno"], 1) if r["ns"] is not None and r["nno"] is not None else None, motivos=mot))
    pct = lambda x: f"{round(100 * x)}%"
    reglas = []
    if g["n"]:
        reglas.append(f"{round(100 * g['nv'] / g['n'])}% de las {g['n']} llamadas terminaron en venta: solo esas se evalúan en el resumen de calidad.")
    for c in crit:
        if c["na_no_venta"] >= .9 and c["n_no_venta"] >= 20:
            reglas.append(f"«{c['nombre']}» no aplica en {pct(c['na_no_venta'])} de las llamadas sin venta: el bot lo omite cuando no hay venta.")
    top = sorted(crit, key=lambda c: -c["tasa_no"])[:2]
    for c in top:
        reglas.append(f"«{c['nombre']}» es de los criterios que más se incumplen ({c['tasa_no']}% de las veces que aplica).")
    for c in sorted([c for c in crit if c["impacto"] is not None], key=lambda c: -c["impacto"])[:3]:
        reglas.append(f"Cuando «{c['nombre']}» se incumple, la nota baja en promedio {c['impacto']} puntos.")
    return dict(suficiente=bool(g["n"] and g["n"] >= MIN_BASE), n_auditorias=g["n"] or 0, n_ventas=g["nv"] or 0, n_asesores=g["na"] or 0,
                periodo=[g["d0"], g["d1"]], nota_promedio=round(nota, 1) if nota else None, criterios=crit, reglas=reglas)


def aplicar(conocimiento, es_venta, criterios):
    """Ajusta lo que propuso el extractor con lo aprendido (aplicabilidad) y redacta los NO como los auditores."""
    if not conocimiento or not conocimiento["suficiente"]:
        return criterios
    por_id = {c["id"]: c for c in conocimiento["criterios"]}
    for i, r in criterios.items():
        k = por_id.get(i)
        if not k:
            continue
        if es_venta is False and k["na_no_venta"] >= .9 and k["n_no_venta"] >= 20 and r["valor"] != "Sin contacto":
            criterios[i] = dict(valor="No Aplica", confianza=0.9, evidencia=None,
                                razon=f"Aprendido de la base: no aplicó en {round(100 * k['na_no_venta'])}% de {k['n_no_venta']} llamadas sin venta")
        elif r["valor"] == "NO" and k["motivos"]:
            toks = set(re.findall(r"[a-z]{4,}", extractor._norm(r.get("razon") or "")))
            mejor = max(k["motivos"], key=lambda m: (len(toks & set(re.findall(r"[a-z]{4,}", extractor._norm(m["texto"])))), m["n"]))
            r["observacion"] = mejor["texto"]
    return criterios

"""Sincronización con Google Sheets mediante un Apps Script (sin claves de Google ni librerías extra).
Cada auditoría confirmada y cada venta validada se encola y se envía a su hoja; si Google no responde, se reintenta solo.
  Hoja «WIN – Auditoría de Calidad»: Auditorías · Supervisores · Asesores · Criterios      (SHEETS_CALIDAD_URL)
  Hoja «WIN – Auditoría Legal»:      Ventas auditadas · Detalle de cláusulas · Resumen por asesor   (SHEETS_LEGAL_URL)
Privacidad (Ley 29733): no se envían datos personales del cliente (DNI, teléfono, correo, dirección) ni frases del audio."""
import csv, io, json, os, threading, time, urllib.parse, urllib.request
from . import config as C

HDR_CAL = (["ID DE GRABACION", "FECHA DE MONITOREO", "Nombre Asesor", "SUPERVISOR", "CAMPAÑA", "Venta Concretada"] + [c["columna"] for c in C.CRITERIOS]
           + ["Nota Final", "Nivel de calidad", "Estado", "Origen", "Confirmado por", "Fecha de confirmación"])
HDR_LEG = ["ID VENTA", "FECHA", "HORA", "Asesor", "Supervisor", "Cliente", "Estado del bot", "Decisión del supervisor", "Estado final", "Contrato %", "Cliente entendible %", "Datos %", "Críticas incumplidas", "Motivos", "Decidido por"]
HDR_CLA = ["CLAVE", "ID VENTA", "N°", "Cláusula", "Crítica", "Resultado", "Detalle"]
ESTADO_CL = {"CUMPLE": "Cumple", "PARCIAL": "Parcial", "NO_CUMPLE": "No cumple"}


def _cfg():
    return dict(calidad=os.environ.get("SHEETS_CALIDAD_URL", "").strip(), legal=os.environ.get("SHEETS_LEGAL_URL", "").strip(), secreto=os.environ.get("SHEETS_SECRETO", ""))


def configurado():
    c = _cfg(); return bool(c["calidad"] or c["legal"])


def _post(url, payload, timeout=30):
    body = json.dumps(dict(payload, secreto=_cfg()["secreto"])).encode()
    r = json.load(urllib.request.urlopen(urllib.request.Request(url, data=body, headers={"Content-Type": "text/plain;charset=utf-8"}), timeout=timeout))
    if not r.get("ok"):
        raise RuntimeError(r.get("error") or "Google Sheets rechazó la solicitud")
    return r


def _get(url, params, timeout=60):
    r = json.load(urllib.request.urlopen(url + ("&" if "?" in url else "?") + urllib.parse.urlencode(dict(params, secreto=_cfg()["secreto"])), timeout=timeout))
    if not r.get("ok"):
        raise RuntimeError(r.get("error") or "Google Sheets rechazó la solicitud")
    return r


def fila_auditoria(con, ida):
    a = con.execute("""SELECT a.*, l.fecha_monitoreo f, l.venta_concretada v, ase.nombre asesor, COALESCE(s.nombre,'') sup, COALESCE(c.nombre,'') camp
        FROM auditoria a JOIN llamada l ON l.id_llamada=a.id_llamada JOIN asesor ase ON ase.id_asesor=l.id_asesor LEFT JOIN supervisor s ON s.id_supervisor=ase.id_supervisor
        LEFT JOIN campana c ON c.id_campana=l.id_campana WHERE a.id_auditoria=?""", (ida,)).fetchone()
    vals = {r[0]: r[1] for r in con.execute("SELECT id_criterio, valor_final FROM auditoria_criterio WHERE id_auditoria=?", (ida,))}
    return [a["id_llamada"], a["f"], a["asesor"], a["sup"], a["camp"], "SI" if a["v"] else "NO"] + [vals.get(c["id"], "") for c in C.CRITERIOS] + [
        round(a["nota"], 1) if a["nota"] is not None else "", a["nivel"] or "", a["estado"], "Bot" if a["origen"] == "bot" else "Base original", a["revisado_por"] or "", (a["fecha_revision"] or "")[:10]]


def _mascara(nombre):
    """El nombre de la clienta no sale del sistema: solo iniciales (T. L., G.)."""
    return " ".join(w[0].upper() + "." + ("," if w.endswith(",") else "") for w in (nombre or "").split() if w.strip(",")) or "—"


def filas_validacion(con, vid):
    v = con.execute("""SELECT v.*, ase.nombre asesor, COALESCE(s.nombre,'') sup FROM validacion v JOIN asesor ase ON ase.id_asesor=v.id_asesor
        LEFT JOIN supervisor s ON s.id_supervisor=ase.id_supervisor WHERE v.id_validacion=?""", (vid,)).fetchone()
    r = json.loads(v["resultado"]); crit = [c["nombre"] for c in r["clausulas"] if c["critica"] and c["estado"] != "CUMPLE"]
    fila = [v["id_validacion"], v["fecha"][:10], v["fecha"][11:16], v["asesor"], v["sup"], _mascara(v["cliente"]), v["estado"], v["decision"] or "", v["decision"] or v["estado"],
            v["pct_contrato"], v["claridad"] if v["claridad"] is not None else "", v["pct_datos"], ", ".join(crit), " | ".join(r["motivos"]), v["revisado_por"] or ""]
    cl = [[f"{vid}-{i}", vid, i, c["nombre"], "Sí" if c["critica"] else "No", ESTADO_CL[c["estado"]], "; ".join(c["faltantes"])] for i, c in enumerate(r["clausulas"], 1)]
    return fila, cl


def _encolar(con, destino, hoja, enc, filas):
    con.execute("INSERT INTO cola_hojas(destino,accion,payload) VALUES(?,?,?)", (destino, "upsert_muchos", json.dumps(dict(hoja=hoja, encabezados=enc, filas=filas), ensure_ascii=False, default=str)))
    con.commit()


def encolar_auditoria(con, ida):
    if _cfg()["calidad"]:
        _encolar(con, "calidad", "Auditorías", HDR_CAL, [fila_auditoria(con, ida)])


def encolar_validacion(con, vid):
    if _cfg()["legal"]:
        f, cl = filas_validacion(con, vid); _encolar(con, "legal", "Ventas auditadas", HDR_LEG, [f]); _encolar(con, "legal", "Detalle de cláusulas", HDR_CLA, cl)


def procesar_cola(con, limite=200):
    """Envía lo pendiente en orden. Si un destino falla, lo deja para el próximo intento (no pierde nada)."""
    enviados, caidos = 0, set()
    for it in con.execute("SELECT * FROM cola_hojas ORDER BY id LIMIT ?", (limite,)).fetchall():
        if it["destino"] in caidos or not _cfg()[it["destino"]]:
            continue
        try:
            _post(_cfg()[it["destino"]], dict(accion=it["accion"], **json.loads(it["payload"])))
            con.execute("DELETE FROM cola_hojas WHERE id=?", (it["id"],)); enviados += 1
        except Exception as e:
            caidos.add(it["destino"]); con.execute("UPDATE cola_hojas SET intentos=intentos+1, ultimo_error=? WHERE id=?", (str(e)[:300], it["id"]))
        con.commit()
    return dict(enviados=enviados, con_error=len(caidos))


def resumen_tabs(con, destino):
    from . import servicio
    if destino == "calidad":
        d = servicio.panorama(con, {"ventas": "1"})
        return [("Supervisores", ["Supervisor", "Asesores", "Ventas auditadas", "Nota promedio", "% nota baja", "Meta de nota"], [[x["nombre"], x["asesores"], x["n"], x["nota"], x["pct_deficiente"], x["estado_meta"]] for x in d["supervisores"]]),
                ("Asesores", ["Asesor", "Supervisor", "Ventas auditadas", "Nota promedio", "Ventas con nota baja", "Meta"], [[a["nombre"], a["supervisor"], a["n"], a["nota"], a["d"], a["estado_meta"]] for a in sorted(d["asesores"], key=lambda a: -a["nota"])]),
                ("Criterios", ["Criterio", "Pilar", "% de NO", "Puntos que resta", "Motivo más frecuente"], [[c["nombre"], c["pilar"], c["pct_no"], c["impacto"], c["motivo"] or ""] for c in d["criterios"]])]
    f = [[r["asesor"], r["sup"], r["n"], r["ap"], r["ob"], r["re"], round(100 * r["ap"] / r["n"], 1), round(r["pc"], 1), round(r["cl"], 1) if r["cl"] is not None else ""] for r in con.execute("""
        SELECT ase.nombre asesor, COALESCE(s.nombre,'') sup, COUNT(*) n, SUM(COALESCE(v.decision,v.estado)='APROBADO') ap, SUM(COALESCE(v.decision,v.estado)='OBSERVADO') ob,
        SUM(COALESCE(v.decision,v.estado)='RECHAZADO') re, AVG(v.pct_contrato) pc, AVG(v.claridad) cl FROM validacion v JOIN asesor ase ON ase.id_asesor=v.id_asesor
        LEFT JOIN supervisor s ON s.id_supervisor=ase.id_supervisor GROUP BY ase.id_asesor ORDER BY ap DESC""")]
    return [("Resumen por asesor", ["Asesor", "Supervisor", "Ventas enviadas", "Aprobadas", "Observadas", "Rechazadas", "% aprobadas", "Contrato prom. %", "Cliente entendible prom. %"], f)]


def sincronizar(con):
    """Envía lo pendiente y reescribe las pestañas de resumen (Supervisores, Asesores, Criterios, Resumen por asesor)."""
    if not configurado():
        raise ValueError("Google Sheets no está configurado: faltan SHEETS_CALIDAD_URL / SHEETS_LEGAL_URL")
    r = procesar_cola(con); tabs = 0
    for d in ("calidad", "legal"):
        if _cfg()[d]:
            for hoja, enc, filas in resumen_tabs(con, d):
                _post(_cfg()[d], dict(accion="reemplazar", hoja=hoja, encabezados=enc, filas=filas)); tabs += 1
    con.execute("INSERT OR REPLACE INTO config VALUES('hojas_ultima_sync', ?)", (time.strftime("%Y-%m-%d %H:%M:%S"),)); con.commit()
    return dict(r, pestanas_actualizadas=tabs)


def sembrar(con, lote=150):
    """Envía TODA la base actual (auditorías confirmadas y ventas validadas) a las hojas: útil la primera vez."""
    n = m = 0
    if _cfg()["calidad"]:
        ids = [r[0] for r in con.execute("SELECT id_auditoria FROM auditoria WHERE nota IS NOT NULL ORDER BY id_auditoria")]
        for i in range(0, len(ids), lote):
            _post(_cfg()["calidad"], dict(accion="upsert_muchos", hoja="Auditorías", encabezados=HDR_CAL, filas=[fila_auditoria(con, x) for x in ids[i:i + lote]])); n += len(ids[i:i + lote])
    if _cfg()["legal"]:
        for (vid,) in con.execute("SELECT id_validacion FROM validacion ORDER BY id_validacion").fetchall():
            f, cl = filas_validacion(con, vid)
            _post(_cfg()["legal"], dict(accion="upsert_muchos", hoja="Ventas auditadas", encabezados=HDR_LEG, filas=[f])); _post(_cfg()["legal"], dict(accion="upsert_muchos", hoja="Detalle de cláusulas", encabezados=HDR_CLA, filas=cl)); m += 1
    return dict(auditorias=n, ventas=m)


def traer(con):
    """Lee la pestaña «Auditorías» de Google Sheets y agrega a la base las filas nuevas (las que ya existen se omiten)."""
    from . import ingesta
    if not _cfg()["calidad"]:
        raise ValueError("Falta SHEETS_CALIDAD_URL")
    r = _get(_cfg()["calidad"], dict(accion="leer", hoja="Auditorías"))
    b = io.StringIO(); w = csv.writer(b); w.writerow(r["encabezados"]); w.writerows(r["filas"])
    a = ingesta.analizar(b.getvalue().encode("utf-8"), "google_sheets.csv")
    if not a["valida"]:
        raise ValueError("La pestaña «Auditorías» no tiene la estructura esperada: " + ", ".join(a["faltan"] + a["criterios_sin_columna"]))
    return dict(ingesta.importar(con, a["token"], "agregar"), filas_leidas=a["filas"])


def estado(con):
    c = _cfg(); p = con.execute("SELECT COUNT(*), SUM(intentos>0), MAX(ultimo_error) FROM cola_hojas").fetchone()
    u = con.execute("SELECT valor FROM config WHERE clave='hojas_ultima_sync'").fetchone()
    return dict(configurado=configurado(), calidad=bool(c["calidad"]), legal=bool(c["legal"]), pendientes=p[0] or 0, con_error=p[1] or 0, ultimo_error=p[2], ultima_sync=u[0] if u else None)


def iniciar_worker(ruta_db, cada=30):
    """Hilo que vacía la cola cada 30 s y refresca los resúmenes cada 10 min."""
    from . import db
    def bucle():
        ult = 0
        while True:
            time.sleep(cada)
            try:
                con = db.conectar(ruta_db)
                try:
                    if time.time() - ult > 600:
                        sincronizar(con); ult = time.time()
                    else:
                        procesar_cola(con)
                finally:
                    con.close()
            except Exception:
                pass
    threading.Thread(target=bucle, daemon=True).start()

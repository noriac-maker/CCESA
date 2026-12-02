"""Carga de OTRA base de datos de auditorías sin que el bot se confunda: detecta las columnas aunque cambien de nombre o de orden,
normaliza los valores (SI/Sí/1/Cumple…), valida que estén los 15 criterios y recalcula la nota con las reglas para contrastarla con la del archivo.
Si algo no cuadra, lo dice con claridad en vez de importar a ciegas."""
import csv, difflib, io, re, secrets, time, unicodedata
from datetime import date, datetime
from . import config as C, db, motor

PEND = {}   # token -> registros ya leídos (vencen a los 15 min)


def _n(s):
    s = "".join(c for c in unicodedata.normalize("NFD", str(s or "").lower()) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


CAMPOS = {"id": (True, "ID de grabación", ["id de grabacion", "id grabacion", "id llamada", "grabacion", "id"]),
          "fecha": (True, "Fecha de monitoreo", ["fecha de monitoreo", "fecha monitoreo", "fecha auditoria", "fecha evaluacion", "fecha"]),
          "asesor": (True, "Asesor", ["nombre asesor", "asesor", "agente", "ejecutivo", "vendedor"]),
          "supervisor": (True, "Supervisor", ["supervisor", "jefe", "coordinador", "lider"]),
          "venta": (True, "Venta concretada", ["venta concretada", "venta", "se concreto venta", "resultado de venta"]),
          "campana": (False, "Campaña", ["campana", "servicio", "cola", "proceso"]), "monitor": (False, "Monitor de calidad", ["monitor de calidad", "monitor", "auditor", "evaluador"]),
          "usuario": (False, "ID de usuario", ["id usuario", "usuario", "user id"]), "dni": (False, "DNI del asesor", ["dni asesor", "dni"]),
          "fecha_llamada": (False, "Fecha de la llamada", ["fecha de la llamada", "fecha llamada"]), "tmo": (False, "TMO", ["tmo seg", "tmo", "duracion seg", "duracion"]),
          "nota": (False, "Nota final", ["nota final", "nota", "puntaje final", "score"])}
VAL = {"si": "SI", "s": "SI", "1": "SI", "ok": "SI", "cumple": "SI", "true": "SI", "no": "NO", "n": "NO", "0": "NO", "incumple": "NO", "false": "NO", "no cumple": "NO",
       "no aplica": "No Aplica", "na": "No Aplica", "n a": "No Aplica", "no aplic": "No Aplica", "sin contacto": "Sin contacto"}


def _score(h, sins):
    hn = _n(h)
    best = 0.0
    for s in sins:
        if hn == s: return 1.0
        if len(s) > 4 and (s in hn or hn in s): best = max(best, .9)
        best = max(best, difflib.SequenceMatcher(None, hn, s).ratio() * .95 if len(s) > 4 else 0)
    return best


def mapear(headers):
    cand = []
    for i, h in enumerate(headers):
        for k, (_, _, sins) in CAMPOS.items():
            cand.append((_score(h, sins), "c:" + k, i))
        for c in C.CRITERIOS:
            sins = [_n(c["columna"]), _n(c["nombre"])]
            hn = _n(h)
            primero = hn.split(" ")[0] if hn else ""
            if primero == "obs" or difflib.SequenceMatcher(None, primero, "observacion").ratio() >= .8:
                cand.append((_score(re.sub(r"^(observacion|obs)\s*", "", hn), sins) * .98, f"o:{c['id']}", i))
            else:
                cand.append((_score(h, sins), f"k:{c['id']}", i))
    asign, usadas, cols = {}, set(), set()
    for sc, clave, i in sorted(cand, key=lambda x: -x[0]):
        if sc >= .82 and clave not in asign and i not in cols:
            asign[clave] = (i, round(sc, 2)); cols.add(i)
    return asign


def _fecha(v):
    if isinstance(v, datetime): return v.date().isoformat()
    if isinstance(v, date): return v.isoformat()
    s = str(v or "").strip()[:10]
    for f in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try: return datetime.strptime(s, f).date().isoformat()
        except ValueError: pass
    return None


def _leer(datos, nombre):
    if nombre.lower().endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(datos), read_only=True, data_only=True); mejor = None
        for ws in wb.worksheets:
            filas = list(ws.iter_rows(values_only=True))
            for hi in range(min(8, len(filas))):
                m = len(mapear([str(x or "") for x in filas[hi]]))
                if mejor is None or m > mejor[0]: mejor = (m, ws.title, filas[hi:])
        if not mejor: raise ValueError("El archivo está vacío")
        return mejor[1], [str(x or "").strip() for x in mejor[2][0]], [list(r) for r in mejor[2][1:]]
    txt = datos.decode("utf-8-sig", errors="replace") if b"\xef\xbf\xbd" not in datos.decode("utf-8-sig", errors="replace").encode() else datos.decode("latin-1")
    try: dialect = csv.Sniffer().sniff(txt[:4000], delimiters=",;\t|")
    except csv.Error: dialect = csv.excel
    filas = list(csv.reader(io.StringIO(txt), dialect))
    return "CSV", [x.strip() for x in filas[0]], filas[1:]


def analizar(datos, nombre):
    hoja, headers, filas = _leer(datos, nombre or "archivo.xlsx")
    m = mapear(headers); adv = []
    for k in [k for k in m if k.startswith("k:")]:       # una columna de criterio debe contener SI/NO/No Aplica; si no, no es esa columna
        vs = [f[m[k][0]] for f in filas if m[k][0] < len(f) and f[m[k][0]] not in (None, "")]
        if not vs or sum(_n(v) in VAL for v in vs) / len(vs) < .8:
            adv.append(f"La columna «{headers[m[k][0]]}» no parece contener SI/NO: no la usé como criterio."); del m[k]
    faltan = [CAMPOS[k[2:]][1] for k in ("c:" + c for c in CAMPOS) if CAMPOS[k[2:]][0] and k not in m]
    sin_crit = [c["nombre"] for c in C.CRITERIOS if f"k:{c['id']}" not in m]
    recs, malos = [], {}
    for fila in filas:
        if not any(x not in (None, "") for x in fila): continue
        g = lambda k: (fila[m[k][0]] if k in m and m[k][0] < len(fila) else None)
        recs.append(dict(c={k[2:]: g(k) for k in m if k.startswith("c:")}, k={c["id"]: g(f"k:{c['id']}") for c in C.CRITERIOS}, o={c["id"]: g(f"o:{c['id']}") for c in C.CRITERIOS}))
    for r in recs:
        for i, v in r["k"].items():
            if v is not None and _n(v) not in VAL: malos[i] = malos.get(i, 0) + 1
    for i, k in malos.items():
        if k / max(1, len(recs)) > .05: adv.append(f"«{C.POR_ID[i]['nombre']}» tiene {k} valores que no reconozco (se omitirán esas filas).")
    if any(m.get(f"o:{c['id']}") for c in C.CRITERIOS) is False: adv.append("No se detectaron columnas de observaciones: el bot no aprenderá cómo redactan los auditores los «NO».")
    valida = not faltan and not sin_crit and bool(recs)
    tok = secrets.token_urlsafe(12); PEND[tok] = (time.time(), recs, valida)
    for t in [t for t, v in PEND.items() if time.time() - v[0] > 900]: PEND.pop(t, None)
    return dict(token=tok, hoja=hoja, filas=len(recs), valida=not faltan and not sin_crit and bool(recs), faltan=faltan, criterios_sin_columna=sin_crit, advertencias=adv,
                columnas=[dict(campo=CAMPOS[k[2:]][1], columna=headers[v[0]], confianza=v[1]) for k, v in m.items() if k.startswith("c:")] +
                         [dict(campo="Criterio: " + C.POR_ID[int(k[2:])]["nombre"], columna=headers[v[0]], confianza=v[1]) for k, v in m.items() if k.startswith("k:")],
                muestra=[{CAMPOS[k][1]: str(v) for k, v in r["c"].items() if k in ("id", "fecha", "asesor", "supervisor", "venta")} for r in recs[:3]])


def importar(con, token, modo="agregar"):
    if token not in PEND: raise ValueError("La carga venció: vuelve a subir el archivo")
    _, recs, valida = PEND.pop(token)
    if not valida:
        raise ValueError("La base no tiene la estructura necesaria (faltan columnas obligatorias o criterios): no se importó nada")
    if modo == "reemplazar":
        for t in ("auditoria_criterio", "auditoria_historial", "auditoria_pauta"):
            con.execute(f"DELETE FROM {t} WHERE id_auditoria IN (SELECT id_auditoria FROM auditoria WHERE origen='historico')")
        con.execute("DELETE FROM auditoria WHERE origen='historico'")
        con.execute("DELETE FROM llamada WHERE id_llamada NOT IN (SELECT id_llamada FROM auditoria)")
    ins, om, coinc, comp, nuevos = 0, dict(duplicadas=0, incompletas=0, valores_invalidos=0), 0, 0, 0
    for r in recs:
        c = r["c"]; idl = re.sub(r"\.0$", "", str(c.get("id") or "").strip()); f = _fecha(c.get("fecha")); ase = str(c.get("asesor") or "").strip(); sup = str(c.get("supervisor") or "").strip()
        if not (idl and f and ase and sup and c.get("venta") is not None): om["incompletas"] += 1; continue
        if any(_n(v) not in VAL for v in r["k"].values()): om["valores_invalidos"] += 1; continue
        if con.execute("SELECT 1 FROM llamada WHERE id_llamada=?", (idl,)).fetchone(): om["duplicadas"] += 1; continue
        vals = {i: VAL[_n(v)] for i, v in r["k"].items()}; res = motor.calcular(vals); p = res["pilares"]
        sid = db.id_catalogo(con, "supervisor", sup.upper()); cid = db.id_catalogo(con, "campana", str(c.get("campana") or "SIN CAMPAÑA").strip().upper())
        mid = db.id_catalogo(con, "monitor", str(c.get("monitor") or "SIN MONITOR").strip().upper()); usr = str(c.get("usuario") or "").strip() or "imp_" + re.sub(r"\W+", "_", ase.lower())
        if not con.execute("SELECT 1 FROM asesor WHERE nombre=?", (ase.upper(),)).fetchone():
            dni = re.sub(r"\D", "", str(c.get("dni") or "")); nuevos += 1
            con.execute("INSERT OR IGNORE INTO asesor(usuario,nombre,dni_enmascarado,id_supervisor) VALUES(?,?,?,?)", (usr, ase.upper(), "****" + dni[-4:] if dni else None, sid))
        aid = con.execute("SELECT id_asesor FROM asesor WHERE nombre=?", (ase.upper(),)).fetchone()[0]
        venta = 1 if VAL.get(_n(c["venta"]), _n(c["venta"])) == "SI" or _n(c["venta"]) in ("venta", "vendido") else 0
        con.execute("INSERT INTO llamada(id_llamada,id_asesor,id_campana,fecha_monitoreo,fecha_llamada,tmo_seg,venta_concretada,origen) VALUES(?,?,?,?,?,?,?,'importada')",
                    (idl, aid, cid, f, _fecha(c.get("fecha_llamada")) or f, c.get("tmo") if isinstance(c.get("tmo"), (int, float)) else None, venta))
        cur = con.execute("""INSERT INTO auditoria(id_llamada,id_monitor,fecha,auditable,p_conquistar,p_conocer,p_convencer,p_concretar,nota,nivel,estado,origen)
            VALUES(?,?,?,?,?,?,?,?,?,?,'VALIDADA','historico')""", (idl, mid, f, int(res["auditable"]), p["IMPACTA"], p["DESCUBRE"], p["SOLUCIONA"], p["CONSOLIDA"], res["nota"], res["nivel"]))
        for i, v in vals.items():
            con.execute("INSERT INTO auditoria_criterio(id_auditoria,id_criterio,valor_final,observacion) VALUES(?,?,?,?)", (cur.lastrowid, i, v, (str(r["o"][i]).strip() or None) if r["o"].get(i) else None))
        ins += 1
        try: nf = float(str(c.get("nota")).replace(",", "."))
        except ValueError: nf = None
        if nf is not None and res["nota"] is not None:
            comp += 1; n0 = nf * (100 if nf <= 1 else 1); coinc += abs(n0 - res["nota"]) < 0.6
    con.commit()
    return dict(insertadas=ins, omitidas=om, asesores_nuevos=nuevos, coincide_nota=round(100 * coinc / comp, 1) if comp else None, comparadas=comp)

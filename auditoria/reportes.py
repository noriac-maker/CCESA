"""Reportes para gerencia (Excel y PDF) diarios, semanales o mensuales. Estructura (según buenas prácticas de reportes de calidad en contact center):
 1) Resumen ejecutivo: indicadores del periodo frente al periodo anterior y a la meta, con estado.  2) Hallazgos clave.  3) Tendencia.
 4) Scorecard por supervisor y por asesor.  5) Criterios que fallan y sus causas.  6) Auditoría legal (contratos).  7) Recomendaciones accionables.  8) Metodología.
Las fechas se leen y escriben como fechas reales (dd/mm/aaaa)."""
import io, os, time
from datetime import date, datetime, timedelta
from xml.sax.saxutils import escape as _x   # Paragraph de ReportLab interpreta marcado: «a<b» o «<br>» lo rompen
from . import config as C, servicio

AQUI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NARANJA, OSCURO = "F08012", "14213D"
MESES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
NOMBRE = {"diario": "diario", "semanal": "semanal", "mensual": "mensual", "personalizado": "del periodo"}


def _d(s): return date.fromisoformat(str(s)[:10])
def fmt(d): return (d if isinstance(d, date) else _d(d)).strftime("%d/%m/%Y")


def rango(periodo, ref):
    """Rango del periodo que contiene la fecha de referencia y del periodo inmediatamente anterior (misma duración)."""
    d = _d(ref)
    if periodo == "diario":
        a = b = d; pa = pb = d - timedelta(1); et = f"Día {fmt(d)}"
    elif periodo == "semanal":
        a = d - timedelta(d.weekday()); b = a + timedelta(6); pa = a - timedelta(7); pb = a - timedelta(1); et = f"Semana del {fmt(a)} al {fmt(b)}"
    elif periodo == "mensual":
        a = d.replace(day=1); b = (a + timedelta(32)).replace(day=1) - timedelta(1); pb = a - timedelta(1); pa = pb.replace(day=1); et = f"{MESES[d.month - 1].capitalize()} de {d.year}"
    else:
        raise ValueError("Periodo no válido: usa diario, semanal o mensual")
    return dict(periodo=periodo, desde=a.isoformat(), hasta=b.isoformat(), ant_desde=pa.isoformat(), ant_hasta=pb.isoformat(), etiqueta=et)


def ultima_fecha(con):
    r = con.execute("SELECT MAX(fecha_monitoreo) FROM llamada").fetchone()[0]
    return r or date.today().isoformat()


def _legal(con, desde, hasta, sup=None):
    w, p = ["1=1"], []
    if desde: w.append("substr(v.fecha,1,10)>=?"); p.append(desde)
    if hasta: w.append("substr(v.fecha,1,10)<=?"); p.append(hasta)
    if sup: w.append("s.nombre=?"); p.append(sup)
    rows = con.execute(f"""SELECT v.id_validacion id, v.fecha, ase.nombre asesor, COALESCE(s.nombre,'') sup, v.cliente, v.estado, v.decision, COALESCE(v.decision,v.estado) final,
        v.pct_contrato, v.claridad, v.pct_datos, v.resultado FROM validacion v JOIN asesor ase ON ase.id_asesor=v.id_asesor LEFT JOIN supervisor s ON s.id_supervisor=ase.id_supervisor
        WHERE {" AND ".join(w)} ORDER BY v.id_validacion""", p).fetchall()
    import json
    n = len(rows); cnt = {e: sum(1 for r in rows if r["final"] == e) for e in ("APROBADO", "OBSERVADO", "RECHAZADO")}; fallas = {}
    for r in rows:
        for c in json.loads(r["resultado"])["clausulas"]:
            if c["estado"] != "CUMPLE": fallas[c["nombre"]] = fallas.get(c["nombre"], 0) + 1
    avg = lambda xs: round(sum(xs) / len(xs), 1) if xs else None
    return dict(total=n, aprobadas=cnt["APROBADO"], observadas=cnt["OBSERVADO"], rechazadas=cnt["RECHAZADO"], pct_aprobadas=round(100 * cnt["APROBADO"] / n, 1) if n else None,
                contrato_prom=avg([r["pct_contrato"] for r in rows]), claridad_prom=avg([r["claridad"] for r in rows if r["claridad"] is not None]),
                fallas=sorted(fallas.items(), key=lambda x: -x[1])[:6], filas=[dict(r) for r in rows])


def preparar(con, f):
    """Todo lo que necesitan el Excel y el PDF: periodo, actual vs anterior, KPIs, hallazgos y recomendaciones."""
    f = dict(f); sup = f.get("supervisor") or None; base = {k: f[k] for k in ("supervisor", "asesor", "campana") if f.get(k)}; base["ventas"] = "1"
    if f.get("periodo") in ("diario", "semanal", "mensual"):
        r = rango(f["periodo"], f.get("fecha") or ultima_fecha(con))
    else:
        a, b = f.get("desde") or None, f.get("hasta") or None
        if a and b:
            dias = (_d(b) - _d(a)).days + 1; r = dict(periodo="personalizado", desde=a, hasta=b, ant_desde=(_d(a) - timedelta(dias)).isoformat(), ant_hasta=(_d(a) - timedelta(1)).isoformat(), etiqueta=f"Del {fmt(a)} al {fmt(b)}")
        else:
            r = dict(periodo="personalizado", desde=None, hasta=None, ant_desde=None, ant_hasta=None, etiqueta="Toda la base")
    cur = servicio.panorama(con, dict(base, desde=r["desde"] or "", hasta=r["hasta"] or ""))
    prev = servicio.panorama(con, dict(base, desde=r["ant_desde"], hasta=r["ant_hasta"])) if r["ant_desde"] else None
    lg, lgp = _legal(con, r["desde"], r["hasta"], sup), (_legal(con, r["ant_desde"], r["ant_hasta"], sup) if r["ant_desde"] else None)
    m = cur["metas"]; pct_meta = lambda d: round(100 * (d["metas"]["superan"] + d["metas"]["cumplen"]) / d["metas"]["asesores"], 1) if d and d["metas"]["asesores"] else None
    def fila(nom, a, b, meta=None, mayor=True, unidad=""):
        var = None if a is None or b is None else round(a - b, 1)
        est = "—" if meta is None or a is None else ("Cumple" if (a >= meta if mayor else a <= meta) else "No cumple")
        return [nom, a, b, var, ("≥ " if mayor else "≤ ") + f"{meta:g}{unidad}" if meta is not None else "—", est]
    P = prev or {}
    k = [fila("Ventas auditadas", cur["n"], P.get("n")), fila("Nota promedio de calidad (0–100)", cur["nota"] if cur["n"] else None, P.get("nota") if P.get("n") else None, m["nota"]),
         fila("Ventas con nota baja (<70) %", cur["pct_deficiente"] if cur["n"] else None, P.get("pct_deficiente") if P.get("n") else None, m["deficientes"], False, "%"),
         fila("Ventas excelentes (≥85) %", cur["pct_excelente"] if cur["n"] else None, P.get("pct_excelente") if P.get("n") else None),
         fila("Asesores que cumplen la meta %", pct_meta(cur), pct_meta(prev)), fila("Contratos enviados (auditoría legal)", lg["total"], lgp["total"] if lgp else None),
         fila("Contratos aprobados por el bot %", lg["pct_aprobadas"], lgp["pct_aprobadas"] if lgp else None)]
    H, R = [], []
    if cur["n"]:
        dn = f"{abs(cur['nota'] - P['nota']):.1f}" if P.get("n") else None
        H.append(f"La nota promedio fue {cur['nota']}, {'por encima' if cur['nota'] >= m['nota'] else 'por debajo'} de la meta ({m['nota']:g})" + (f"; {'subió' if cur['nota'] >= P['nota'] else 'bajó'} {dn} puntos frente al periodo anterior ({P['nota']})." if dn else "."))
        if len(cur["supervisores"]) > 1: H.append(f"Mejor equipo: {cur['supervisores'][0]['nombre'].title()} ({cur['supervisores'][0]['nota']}). Menor nota: {cur['supervisores'][-1]['nombre'].title()} ({cur['supervisores'][-1]['nota']}).")
        H.append(f"De {m['asesores']} asesores evaluados, {m['superan']} superan la meta, {m['cumplen']} la cumplen y {m['bajo']} están por debajo." + (" Por debajo: " + (lambda n: ", ".join(n[:5]) + (f" y {len(n) - 5} más" if len(n) > 5 else ""))([a["nombre"].title() for a in cur["asesores"] if a["estado_meta"] == "Por debajo"]) + "." if m["bajo"] else ""))
        c0 = cur["criterios"][0]; H.append(f"El criterio con más incumplimientos fue «{c0['nombre']}» ({c0['pct_no']}% de las veces que aplica; resta {c0['impacto']} puntos a la nota).")
        H.append(f"El {cur['pct_deficiente']}% de las ventas auditadas tuvo nota deficiente ({'dentro' if m['cumple_deficientes'] else 'fuera'} de la meta de máximo {m['deficientes']:g}%).")
        for c in cur["criterios"][:3]: R.append(f"Reforzar «{c['nombre']}» ({c['pct_no']}% de incumplimiento)" + (f": el motivo más frecuente que registran los auditores es «{c['motivo']}»." if c["motivo"] else "."))
        if m["bajo"]: R.append(f"Plan de acompañamiento para los {m['bajo']} asesores por debajo de la meta: escuchar 2 llamadas por semana con cada uno y fijar un objetivo de nota para el próximo periodo.")
        if not m["cumple_deficientes"]: R.append("Revisar con el equipo las ventas con nota deficiente del periodo y definir acciones por supervisor.")
    else:
        H.append("No hay ventas auditadas en el periodo seleccionado.")
    if lg["total"]:
        H.append(f"Auditoría legal: {lg['total']} contratos enviados, {lg['aprobadas']} aprobados ({lg['pct_aprobadas']}%), {lg['observadas']} observados y {lg['rechazadas']} rechazados." + (f" Cláusula más incumplida: «{lg['fallas'][0][0]}» ({lg['fallas'][0][1]} veces)." if lg["fallas"] else ""))
        if lg["fallas"]: R.append(f"Auditoría legal: repasar con los asesores la lectura de «{lg['fallas'][0][0]}» y la confirmación del cliente antes de subir la venta.")
        if lg["rechazadas"]: R.append(f"{lg['rechazadas']} contrato(s) rechazado(s): corregir y volver a enviar antes de registrarlos en el sistema de ventas.")
    else:
        H.append("No hay contratos enviados a auditoría legal en el periodo.")
    if not R: R.append("Mantener las prácticas actuales y seguir monitoreando los indicadores.")
    alc = " · ".join(f"{k.title()}: {v}" for k, v in (("supervisor", f.get("supervisor")), ("asesor", f.get("asesor")), ("campaña", f.get("campana"))) if v) or "Todos los equipos"
    return dict(rango=r, alcance=alc, cur=cur, prev=prev, legal=lg, legal_prev=lgp, kpis=k, hallazgos=H, recomendaciones=R, simulados=cur["simulados"])


# ---------------------------------------------------------------- Excel
def excel(con, f):
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, LineChart, Reference
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    X = preparar(con, f); cur, prev, lg, r = X["cur"], X["prev"], X["legal"], X["rango"]; wb = Workbook()
    HF, hf, borde = PatternFill("solid", fgColor=NARANJA), Font(bold=True, color="FFFFFF"), Border(*(Side(style="thin", color="E5E7EB"),) * 4)
    COL = {"Superada": "C6EFCE", "Cumplida": "DDEBF7", "Por debajo": "FFC7CE", "Sin datos": "EDEDED", "Cumple": "C6EFCE", "No cumple": "FFC7CE", "APROBADO": "C6EFCE", "OBSERVADO": "FFEB9C", "RECHAZADO": "FFC7CE"}

    def tabla(ws, r0, enc, filas, anchos=None, est=None, fechas=(), pct=()):
        for j, h in enumerate(enc, 1):
            c = ws.cell(r0, j, h); c.fill, c.font, c.border, c.alignment = HF, hf, borde, Alignment(horizontal="center", vertical="center", wrap_text=True)
        for i, fila in enumerate(filas, r0 + 1):
            for j, v in enumerate(fila, 1):
                c = ws.cell(i, j, v); c.border = borde
                if j in fechas and isinstance(v, str) and len(v) >= 10: c.value = _d(v); c.number_format = "dd/mm/yyyy"; c.alignment = Alignment(horizontal="center")
                if j in pct and isinstance(v, (int, float)): c.number_format = '0.0"%"'
                if est and j == est and v in COL: c.fill = PatternFill("solid", fgColor=COL[v]); c.alignment = Alignment(horizontal="center")
        for j, h in enumerate(enc, 1): ws.column_dimensions[get_column_letter(j)].width = (anchos or {}).get(j, max(13, len(h) + 3))
        return r0 + len(filas) + 1

    ws = wb.active; ws.title = "Resumen ejecutivo"; ws.sheet_view.showGridLines = False
    ws["A1"] = f"Informe {NOMBRE[r['periodo']]} de calidad y auditoría legal · WIN"; ws["A1"].font = Font(bold=True, size=16, color=OSCURO)
    ws["A2"] = r["etiqueta"]; ws["A2"].font = Font(bold=True, size=12, color=NARANJA)
    ws["A3"], ws["B3"] = "Desde", (_d(r["desde"]) if r["desde"] else "—"); ws["C3"], ws["D3"] = "Hasta", (_d(r["hasta"]) if r["hasta"] else "—")
    for c in ("B3", "D3"):
        if isinstance(ws[c].value, date): ws[c].number_format = "dd/mm/yyyy"
    ws["A4"], ws["B4"] = "Alcance", X["alcance"]; ws["A5"], ws["B5"] = "Generado", datetime.now(); ws["B5"].number_format = "dd/mm/yyyy hh:mm"
    for c in ("A3", "C3", "A4", "A5"): ws[c].font = Font(bold=True)
    ws.cell(7, 1, "1. Resumen ejecutivo").font = Font(bold=True, size=13, color=OSCURO)
    fin = tabla(ws, 8, ["Indicador", "Periodo actual", "Periodo anterior", "Variación", "Meta", "Estado"], [[a if i else a for i, a in enumerate(k)] for k in X["kpis"]], {1: 42, 2: 16, 3: 18, 4: 12, 5: 12, 6: 14}, est=6)
    ws.cell(fin + 1, 1, "2. Hallazgos clave").font = Font(bold=True, size=13, color=OSCURO); rr = fin + 2
    for t in X["hallazgos"]:
        ws.merge_cells(start_row=rr, start_column=1, end_row=rr, end_column=6); c = ws.cell(rr, 1, "• " + t); c.alignment = Alignment(wrap_text=True, vertical="top"); ws.row_dimensions[rr].height = 32; rr += 1
    ws.cell(rr + 1, 1, "3. Recomendaciones").font = Font(bold=True, size=13, color=OSCURO); rr += 2
    for t in X["recomendaciones"]:
        ws.merge_cells(start_row=rr, start_column=1, end_row=rr, end_column=6); c = ws.cell(rr, 1, "• " + t); c.alignment = Alignment(wrap_text=True, vertical="top"); ws.row_dimensions[rr].height = 32; rr += 1
    if X["simulados"]: ws.cell(rr + 1, 1, "Nota: la base incluye datos simulados con IA.").font = Font(italic=True, color="B45309")
    pv = {s["nombre"]: s for s in (prev["supervisores"] if prev else [])}
    s = wb.create_sheet("Supervisores"); fin = tabla(s, 1, ["Supervisor", "Asesores", "Ventas auditadas", "Nota promedio", "Nota anterior", "Variación", "% nota baja", "Meta de nota", "Meta de deficientes"],
        [[x["nombre"], x["asesores"], x["n"], x["nota"], pv.get(x["nombre"], {}).get("nota"), round(x["nota"] - pv[x["nombre"]]["nota"], 1) if x["nombre"] in pv else None, x["pct_deficiente"], x["estado_meta"], "Cumple" if x["cumple_deficientes"] else "No cumple"] for x in cur["supervisores"]], {1: 38}, est=8, pct=(7,))
    if cur["supervisores"]:
        ch = BarChart(); ch.type = "bar"; ch.title = "Nota promedio por supervisor"; ch.add_data(Reference(s, min_col=4, min_row=1, max_row=len(cur["supervisores"]) + 1), titles_from_data=True); ch.set_categories(Reference(s, min_col=1, min_row=2, max_row=len(cur["supervisores"]) + 1)); ch.height, ch.width = 8, 16; s.add_chart(ch, "K2")
    pa = {a["id"]: a for a in (prev["asesores"] if prev else [])}
    a = wb.create_sheet("Asesores"); tabla(a, 1, ["Asesor", "Supervisor", "Ventas auditadas", "Nota promedio", "Nota anterior", "Variación", "Ventas con nota baja", "Meta", "Observación"],
        [[x["nombre"], x["supervisor"], x["n"], x["nota"], pa.get(x["id"], {}).get("nota"), round(x["nota"] - pa[x["id"]]["nota"], 1) if x["id"] in pa else None, x["d"], x["estado_meta"], "Muestra pequeña: usar como alerta" if x["muestra_pequena"] else ""] for x in sorted(cur["asesores"], key=lambda x: -x["nota"])], {1: 34, 2: 34, 9: 34}, est=8)
    t = wb.create_sheet("Tendencia"); tabla(t, 1, ["Fecha", "Nota promedio", "Ventas auditadas"], [[x["fecha"], x["nota"], x["n"]] for x in cur["diario"]], {1: 14}, fechas=(1,))
    tabla(t, 1, ["Semana (inicia lunes)", "Nota promedio", "Ventas auditadas"], [[x["semana"], x["nota"], x["n"]] for x in cur["semanal"]], fechas=(1,)) if False else None
    t.cell(1, 5, "Semana (inicia lunes)"); t.cell(1, 6, "Nota promedio"); t.cell(1, 7, "Ventas auditadas")
    for j in (5, 6, 7): t.cell(1, j).fill, t.cell(1, j).font = HF, hf
    for i, x in enumerate(cur["semanal"], 2): t.cell(i, 5, _d(x["semana"])).number_format = "dd/mm/yyyy"; t.cell(i, 6, x["nota"]); t.cell(i, 7, x["n"])
    t.column_dimensions["E"].width = 20
    if len(cur["diario"]) > 1:
        lc = LineChart(); lc.title = "Nota promedio por día"; lc.add_data(Reference(t, min_col=2, min_row=1, max_row=len(cur["diario"]) + 1), titles_from_data=True); lc.set_categories(Reference(t, min_col=1, min_row=2, max_row=len(cur["diario"]) + 1)); lc.height, lc.width = 8, 18; t.add_chart(lc, "I2")
    tabla(wb.create_sheet("Criterios y causas"), 1, ["Criterio", "Pilar", "% de NO", "Veces en NO", "Veces que aplica", "Puntos que resta", "Motivo más frecuente (auditores)"], [[c["nombre"], c["pilar"], c["pct_no"], c["no"], c["aplicables"], c["impacto"], c["motivo"] or ""] for c in cur["criterios"]], {1: 40, 7: 48}, pct=(3,))
    L = wb.create_sheet("Auditoría legal"); fin = tabla(L, 1, ["Indicador", "Valor"], [["Contratos enviados", lg["total"]], ["Aprobados", lg["aprobadas"]], ["Observados", lg["observadas"]], ["Rechazados", lg["rechazadas"]], ["% aprobados", lg["pct_aprobadas"]], ["Cumplimiento promedio del contrato %", lg["contrato_prom"]], ["Cliente entendible promedio %", lg["claridad_prom"]]], {1: 40})
    fin = tabla(L, fin + 2, ["Cláusula más incumplida", "Veces"], [list(x) for x in lg["fallas"]]) if lg["fallas"] else fin
    tabla(L, fin + 2, ["ID", "Fecha", "Asesor", "Supervisor", "Cliente", "Estado final", "Contrato %", "Cliente entendible %", "Datos %"], [[v["id"], v["fecha"][:10], v["asesor"], v["sup"], v["cliente"], v["final"], v["pct_contrato"], v["claridad"], v["pct_datos"]] for v in lg["filas"]], {2: 14, 3: 34, 4: 34, 5: 30}, est=6, fechas=(2,))
    M = wb.create_sheet("Metodología"); M.column_dimensions["A"].width = 120
    for i, t_ in enumerate(["Metodología y definiciones", "", f"Nota de calidad (0–100): 15 criterios en 4 pilares ({', '.join(f'{p['modelo']} {int(p['peso']*100)} pts' for p in C.PILARES.values())}). «No Aplica» no resta; cada «NO» resta a su pilar.",
        "Niveles: Excelente ≥ 85 · Aceptable 70–84 · Deficiente < 70. La nota de calidad se calcula solo con ventas auditadas.", f"Metas: nota promedio ≥ {C.META_NOTA:g} (cumplida), ≥ {C.META_SUPERADA:g} (superada); ventas con nota baja ≤ {C.META_DEFICIENTES:g}%.",
        "Auditoría legal: aprobado si cumple ≥ 70% del contrato, ≥ 80% de las respuestas del cliente se entienden y las cláusulas críticas se cumplen; observado si requiere decisión del supervisor; rechazado en otro caso.",
        "Periodo anterior: mismo número de días inmediatamente previo (día anterior, semana anterior o mes anterior). Variación = actual − anterior.", "Las notas por asesor se basan en pocas ventas: úsese como alerta, no como ranking definitivo.",
        "Datos personales del cliente (DNI, teléfono, correo, dirección) no se incluyen en este informe." + (" La base incluye datos simulados con IA." if X["simulados"] else "")], 1):
        M.cell(i, 1, t_).alignment = Alignment(wrap_text=True); M.cell(i, 1).font = Font(bold=(i == 1), size=13 if i == 1 else 11)
    b = io.BytesIO(); wb.save(b); return b.getvalue()


# ---------------------------------------------------------------- PDF
def pdf(con, f):
    from reportlab.graphics.charts.linecharts import HorizontalLineChart
    from reportlab.graphics.shapes import Drawing
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.pdfgen import canvas as cv
    from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    X = preparar(con, f); cur, prev, lg, r = X["cur"], X["prev"], X["legal"], X["rango"]; st = getSampleStyleSheet(); b = io.BytesIO()
    N = ParagraphStyle("n", parent=st["Normal"], fontSize=9.5, leading=13.5); mut = colors.HexColor("#6B7280"); oscuro = colors.HexColor("#" + OSCURO); nar = colors.HexColor("#" + NARANJA)
    H2 = ParagraphStyle("h2", parent=st["Heading2"], fontSize=13, textColor=oscuro, spaceBefore=16, spaceAfter=6); BUL = ParagraphStyle("b", parent=N, leftIndent=12, bulletIndent=0, spaceAfter=3)
    col = {"Superada": "#C6EFCE", "Cumplida": "#DDEBF7", "Por debajo": "#FFC7CE", "Sin datos": "#EDEDED", "Cumple": "#C6EFCE", "No cumple": "#FFC7CE", "APROBADO": "#C6EFCE", "OBSERVADO": "#FFEB9C", "RECHAZADO": "#FFC7CE"}
    sg = lambda v: "—" if v is None else (f"+{v:g}" if v > 0 else f"{v:g}")

    class Num(cv.Canvas):
        def __init__(s, *a, **k): super().__init__(*a, **k); s._p = []
        def showPage(s): s._p.append(dict(s.__dict__)); s._startPage()
        def save(s):
            n = len(s._p)
            for x in s._p:
                s.__dict__.update(x); s.setFont("Helvetica", 8); s.setFillColor(mut); s.drawRightString(A4[0] - 1.6 * cm, 0.9 * cm, f"Página {s._pageNumber} de {n}"); s.drawString(1.6 * cm, 0.9 * cm, "WIN · Informe de calidad y auditoría legal · " + r["etiqueta"]); super().showPage()
            super().save()

    def tabla(filas, anchos, est=None, rep=1):
        t = Table(filas, colWidths=anchos, repeatRows=rep)
        cm_ = [("BACKGROUND", (0, 0), (-1, 0), nar), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 8.5), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
               ("GRID", (0, 0), (-1, -1), .25, colors.HexColor("#E5E7EB")), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FAF8F6")])]
        for i, fl in enumerate(filas[1:], 1):
            if est is not None and fl[est] in col: cm_.append(("BACKGROUND", (est, i), (est, i), colors.HexColor(col[fl[est]])))
        t.setStyle(TableStyle(cm_)); return t

    logo = os.path.join(AQUI, "web", "assets", "icon-192.png"); el = []
    cab = Table([[Image(logo, 1.7 * cm, 1.7 * cm) if os.path.exists(logo) else "", [Paragraph(f"Informe {NOMBRE[r['periodo']]} de calidad y auditoría legal", ParagraphStyle("t", parent=st["Title"], fontSize=19, alignment=0, textColor=oscuro, spaceAfter=2)),
        Paragraph(f"<b>{_x(r['etiqueta'])}</b>" + (f" · {fmt(r['desde'])} a {fmt(r['hasta'])}" if r["desde"] else ""), N), Paragraph(f"Alcance: {_x(X['alcance'])} · Generado el {datetime.now().strftime('%d/%m/%Y %H:%M')}", ParagraphStyle("s", parent=N, textColor=mut, fontSize=8.5))]]], colWidths=[2.1 * cm, 15.4 * cm])
    cab.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")])); el += [cab, Spacer(1, 6)]
    el += [Paragraph("1. Resumen ejecutivo", H2), tabla([["Indicador", "Actual", "Anterior", "Variación", "Meta", "Estado"]] + [[k[0], "—" if k[1] is None else f"{k[1]:g}", "—" if k[2] is None else f"{k[2]:g}", sg(k[3]), k[4], k[5]] for k in X["kpis"]], [6.4 * cm, 2.1 * cm, 2.3 * cm, 2.2 * cm, 2.2 * cm, 2.3 * cm], 5),
           Paragraph("Variación = periodo actual − periodo anterior (mismo número de días inmediatamente previo).", ParagraphStyle("p", parent=N, textColor=mut, fontSize=8)), Paragraph("2. Hallazgos clave", H2)] + [Paragraph(_x(t), BUL, bulletText="•") for t in X["hallazgos"]]
    pts = cur["diario"] if len(cur["diario"]) > 1 else []
    if len(pts) > 1:
        dr = Drawing(480, 150); lc = HorizontalLineChart(); lc.x, lc.y, lc.width, lc.height = 30, 22, 430, 108; lc.data = [[x["nota"] for x in pts]]
        paso = max(1, len(pts) // 8); lc.categoryAxis.categoryNames = [(fmt(x["fecha"])[:5] if i % paso == 0 else "") for i, x in enumerate(pts)]
        lc.valueAxis.valueMin = max(0, min(x["nota"] for x in pts) - 5); lc.valueAxis.valueMax = 100; lc.lines[0].strokeColor = nar; lc.lines[0].strokeWidth = 2; lc.valueAxis.labels.fontSize = lc.categoryAxis.labels.fontSize = 7; dr.add(lc)
        el += [Paragraph("3. Tendencia de la nota por día", H2), dr]
    pv = {s["nombre"]: s for s in (prev["supervisores"] if prev else [])}
    el += [Paragraph("4. Scorecard por supervisor", H2), tabla([["Supervisor", "Asesores", "Ventas", "Nota", "Anterior", "Var.", "% nota baja", "Meta"]] + [[x["nombre"].title()[:30], x["asesores"], x["n"], x["nota"], pv.get(x["nombre"], {}).get("nota", "—"), sg(round(x["nota"] - pv[x["nombre"]]["nota"], 1)) if x["nombre"] in pv else "—", f"{x['pct_deficiente']}%", x["estado_meta"]] for x in cur["supervisores"]] if cur["n"] else [["Sin datos en el periodo"] + [""] * 7], [5.2 * cm, 1.7 * cm, 1.5 * cm, 1.4 * cm, 1.7 * cm, 1.3 * cm, 2.2 * cm, 2.5 * cm], 7)]
    pa = {a["id"]: a for a in (prev["asesores"] if prev else [])}
    if cur["n"]:
        el += [Paragraph("5. Scorecard por asesor", H2), tabla([["Asesor", "Supervisor", "Ventas", "Nota", "Var.", "Meta"]] + [[a["nombre"].title()[:28], a["supervisor"].title()[:24], a["n"], a["nota"], sg(round(a["nota"] - pa[a["id"]]["nota"], 1)) if a["id"] in pa else "—", a["estado_meta"]] for a in sorted(cur["asesores"], key=lambda a: -a["nota"])], [5.4 * cm, 4.9 * cm, 1.5 * cm, 1.5 * cm, 1.4 * cm, 2.6 * cm], 5),
               Paragraph("Con pocas ventas por asesor, las notas individuales son orientativas.", ParagraphStyle("p2", parent=N, textColor=mut, fontSize=8)),
               KeepTogether([Paragraph("6. Criterios que más se incumplen y sus causas", H2), tabla([["Criterio", "% NO", "Resta (pts)", "Motivo más frecuente"]] + [[Paragraph(_x(c["nombre"]), N), f"{c['pct_no']}%", c["impacto"] if c["impacto"] is not None else "—", Paragraph(_x(c["motivo"] or ""), N)] for c in cur["criterios"][:8]], [6 * cm, 1.8 * cm, 2.2 * cm, 7.4 * cm])])]
    el += [Paragraph("7. Auditoría legal (contratos validados)", H2)]
    if lg["total"]:
        el += [tabla([["Enviados", "Aprobados", "Observados", "Rechazados", "% aprobados", "Contrato prom.", "Cliente entendible"], [lg["total"], lg["aprobadas"], lg["observadas"], lg["rechazadas"], f"{lg['pct_aprobadas']}%", f"{lg['contrato_prom']}%", "—" if lg["claridad_prom"] is None else f"{lg['claridad_prom']}%"]], [2.2 * cm, 2.4 * cm, 2.5 * cm, 2.5 * cm, 2.4 * cm, 2.7 * cm, 2.8 * cm], 1)]
        if lg["fallas"]: el += [Spacer(1, 6), tabla([["Cláusula más incumplida", "Veces"]] + [[Paragraph(_x(n), N), c] for n, c in lg["fallas"]], [14 * cm, 3 * cm])]
        el += [Spacer(1, 6), tabla([["Fecha", "Asesor", "Estado", "Contrato", "Entendible"]] + [[fmt(v["fecha"]), v["asesor"].title()[:30], v["final"], f"{v['pct_contrato']:.0f}%", "—" if v["claridad"] is None else f"{v['claridad']:.0f}%"] for v in lg["filas"][:20]], [2.6 * cm, 6.4 * cm, 3 * cm, 2.6 * cm, 2.8 * cm], 2)]
    else:
        el += [Paragraph("No hay contratos enviados en el periodo.", N)]
    el += [Paragraph("8. Recomendaciones", H2)] + [Paragraph(_x(t), BUL, bulletText=str(i)) for i, t in enumerate(X["recomendaciones"], 1)]
    el += [Paragraph("Metodología", H2), Paragraph(f"Nota de calidad 0–100 con 15 criterios en 4 pilares; niveles: Excelente ≥ 85, Aceptable 70–84, Deficiente &lt; 70. Metas: nota ≥ {C.META_NOTA:g} (cumplida), ≥ {C.META_SUPERADA:g} (superada); ventas con nota baja ≤ {C.META_DEFICIENTES:g}%. "
           "Auditoría legal: aprobado si el contrato cumple ≥ 70%, ≥ 80% de las respuestas del cliente se entienden y se cumplen las cláusulas críticas. No se incluyen datos personales del cliente." + (" La base incluye datos simulados con IA." if X["simulados"] else ""), ParagraphStyle("m", parent=N, fontSize=8.5, textColor=mut))]
    SimpleDocTemplate(b, pagesize=A4, leftMargin=1.6 * cm, rightMargin=1.6 * cm, topMargin=1.5 * cm, bottomMargin=1.6 * cm, title="Informe de calidad y auditoría legal · WIN").build(el, canvasmaker=Num)
    return b.getvalue()

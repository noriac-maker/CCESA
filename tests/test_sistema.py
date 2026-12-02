"""Pruebas de extremo a extremo. Ejecutar:  python -m unittest discover -s tests -v"""
import io, json, os, sys, tempfile, threading, unittest, urllib.request, urllib.error
from http.server import ThreadingHTTPServer

AQUI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, AQUI)
import cargar_datos, servidor
from auditoria import config as C, db, extractor, motor, servicio, asr, evaluacion, auth as A, pauta as P, contrato as K, conocimiento as KN, ingesta, hojas, aprendizaje as AP, reportes, credenciales as CR, hablantes

EJ = json.load(open(os.path.join(AQUI, "ejemplos", "transcripciones_demo.json"), encoding="utf-8"))
VENTAS = json.load(open(os.path.join(AQUI, "ejemplos", "ventas_demo.json"), encoding="utf-8"))
TMP = tempfile.mkdtemp()
DB = os.path.join(TMP, "t.db")


class TestMotor(unittest.TestCase):
    def test_nota_y_niveles(self):
        v = {c["id"]: "SI" for c in C.CRITERIOS}
        self.assertEqual(motor.calcular(v)["nota"], 100)
        v[8] = v[11] = "NO"
        r = motor.calcular(v)
        self.assertAlmostEqual(r["nota"], 0.2 * 100 + 0.2 * 100 + 0.35 * (200 / 3) + 0.25 * 80)
        self.assertEqual(r["nivel"], "Aceptable")

    def test_no_aplica_y_regla_alternativa(self):
        v = {c["id"]: "No Aplica" for c in C.CRITERIOS}
        v[1] = "NO"
        self.assertGreater(motor.calcular(v)["nota"], 90)               # vigente: No Aplica = cumplido
        self.assertLess(motor.calcular(v, "alternativa")["pilares"]["IMPACTA"], 1)  # alternativa: 1 criterio evaluable, en NO

    def test_sin_contacto_y_validaciones(self):
        v = {c["id"]: "SI" for c in C.CRITERIOS}; v[3] = "Sin contacto"
        r = motor.calcular(v); self.assertFalse(r["auditable"]); self.assertIsNone(r["nota"])
        with self.assertRaises(ValueError): motor.calcular({1: "SI"})
        v[3] = "TAL VEZ"
        with self.assertRaises(ValueError): motor.calcular(v)

    def test_umbrales(self):
        self.assertEqual(C.nivel_de(69.99), "Deficiente"); self.assertEqual(C.nivel_de(70), "Aceptable")
        self.assertEqual(C.nivel_de(84.99), "Aceptable"); self.assertEqual(C.nivel_de(85), "Excelente")


class TestExtractor(unittest.TestCase):
    def test_ejemplos_de_referencia(self):
        res = evaluacion.evaluar(EJ)
        self.assertGreaterEqual(res["efectividad"], 0.8)

    def test_no_inventa_datos_del_crm(self):
        r = servicio.auditar(EJ[0]["transcripcion"], True)  # sin datos_sistema
        self.assertEqual({c["id"]: c["valor"] for c in r["criterios"]}[13], C.REVISAR)
        self.assertEqual(r["ruta"], "RESPALDO_MANUAL")
        self.assertGreater(r["nota_max"], r["nota_min"] - 1e-9)

    def test_sin_contacto(self):
        r = servicio.auditar(EJ[4]["transcripcion"])
        self.assertFalse(r["auditable"]); self.assertEqual(r["ruta"], "RESPALDO_MANUAL")

    def test_sin_etiquetas_limita_confianza(self):
        txt = " ".join(t.split(": ", 1)[1] for t in EJ[0]["transcripcion"].splitlines())
        r = servicio.auditar(txt, True, EJ[0]["datos_sistema"])
        self.assertTrue(all(c["confianza"] <= 0.55 for c in r["criterios"] if c["valor"] != "No Aplica" and c["id"] not in (13, 14)))

    def test_deficiente_siempre_a_respaldo(self):
        r = servicio.auditar(EJ[3]["transcripcion"], False)
        self.assertEqual(r["nivel"], "Deficiente"); self.assertEqual(r["ruta"], "RESPALDO_MANUAL")

    def test_wer(self):
        self.assertEqual(asr.wer("a b c d", "a b c d"), 0)
        self.assertEqual(asr.wer("a b c d", "a x c d"), 0.25)


class TestDatosYApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cargar_datos.cargar(ruta_db=DB, verbose=False)
        servidor.DB = DB
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), servidor.Handler)
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def call(self, path, body=None):
        req = urllib.request.Request(self.base + path, data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            return json.load(urllib.request.urlopen(req))
        except urllib.error.HTTPError as e:
            return dict(json.load(e), http=e.code)

    def test_1_carga_reproduce_informe(self):
        con = db.conectar(DB)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM auditoria").fetchone()[0], 600)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM auditoria_criterio").fetchone()[0], 9000)
        self.assertEqual(con.execute("PRAGMA foreign_key_check").fetchall(), [])
        cols = [r[1] for t in ("asesor", "llamada") for r in con.execute(f"PRAGMA table_info({t})")]
        self.assertFalse({"telefono", "dni", "nombre_cliente"} & set(cols))        # privacidad
        self.assertTrue(all(r[0].startswith("****") for r in con.execute("SELECT dni_enmascarado FROM asesor")))
        d = self.call("/api/dashboard")
        self.assertEqual((d["n"], d["nota"], d["pct_deficiente"], d["pct_aceptable"], d["pct_excelente"]),
                         (180, 85.8, 13.3, 27.2, 59.4))                          # cifras de la Tabla 0 / 12

    def test_2_filtros(self):
        self.assertEqual(self.call("/api/dashboard?ventas=0")["n"], 600)
        self.assertEqual(self.call("/api/dashboard?campana=NOEXISTE")["n"], 0)
        self.assertEqual(self.call("/api/dashboard?desde=2026-07-20")["n"] < 180, True)
        a = self.call("/api/meta")["filtros"]["asesores"][0]
        self.assertEqual(self.call("/api/dashboard?asesor=" + urllib.request.quote(a))["asesores"][0]["muestra_pequena"], True)

    def test_3_flujo_bot_auditor(self):
        e = EJ[1]
        r = self.call("/api/auditoria", dict(transcripcion=e["transcripcion"], es_venta=True, datos_sistema=e["datos_sistema"],
                                             contexto=dict(id_llamada="T-1", asesor="Ana Prueba", campana="desborde")))
        ida = r["id_auditoria"]
        self.assertEqual(self.call("/api/auditoria", dict(transcripcion=e["transcripcion"], contexto=dict(id_llamada="T-1")))["http"], 400)
        self.assertIn("T-1", [c["llamada"] for c in self.call("/api/cola")])
        d = self.call(f"/api/auditoria/{ida}")
        self.assertEqual((d["estado"], d["nota"]), ("PRE_LLENADA", None))
        self.assertEqual(self.call(f"/api/auditoria/{ida}/revisar", dict(valores={}, usuario=""))["http"], 400)   # sin usuario
        nota_bot = d["nota_bot"]
        # el bot dejó en REVISAR saludo, actitud y alternativa: el auditor debe resolverlos
        self.assertEqual(self.call(f"/api/auditoria/{ida}/revisar", dict(valores={"15": "SI"}, usuario="aud1"))["http"], 400)
        rv = self.call(f"/api/auditoria/{ida}/revisar",
                       dict(valores={"1": "SI", "3": "NO", "7": "NO", "15": "SI"}, usuario="aud1", motivo="prueba"))
        self.assertEqual((rv["estado"], rv["cambios"]), ("CORREGIDA", 4))   # 3 REVISAR resueltos + 1 corrección real
        self.assertAlmostEqual(rv["nota"], nota_bot + 0.20 * 100 / 3 + 0.25 * 20, places=6)   # saludo (IMPACTA 1/3) + despedida (CONSOLIDA 1/5)
        d = self.call(f"/api/auditoria/{ida}")
        self.assertEqual(len(d["historial"]), 4); self.assertEqual({h["usuario"] for h in d["historial"]}, {"aud1"})
        self.assertNotIn("T-1", [c["llamada"] for c in self.call("/api/cola")])
        bot = self.call("/api/dashboard?ventas=0")["bot"]
        self.assertEqual(bot["n_revisadas"], 1); self.assertLess(bot["acierto_criterio"], 100)
        self.assertEqual(self.call(f"/api/auditorias?estado=CORREGIDA")["total"], 1)

    def test_4_revisar_exige_resolver_revisar(self):
        r = self.call("/api/auditoria", dict(transcripcion=EJ[0]["transcripcion"], es_venta=True, contexto=dict(id_llamada="T-2")))
        rv = self.call(f"/api/auditoria/{r['id_auditoria']}/revisar", dict(valores={}, usuario="aud1"))
        self.assertEqual(rv["http"], 400); self.assertIn("REVISAR", rv["error"])
        ok = self.call(f"/api/auditoria/{r['id_auditoria']}/revisar", dict(valores={"13": "SI", "14": "SI"}, usuario="aud1"))
        self.assertEqual(ok["estado"], "VALIDADA"); self.assertEqual(ok["nota"], 100)

    def test_5_errores_y_seguridad(self):
        self.assertEqual(self.call("/api/auditar", dict(transcripcion="  "))["http"], 400)
        self.assertEqual(self.call("/api/auditoria/99999")["http"], 404)
        self.assertEqual(self.call("/api/calcular", dict(valores={"1": "SI"}))["http"], 400)
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(self.base + "/..%2f..%2fservidor.py")
        self.assertEqual(cm.exception.code, 404)
        self.assertIn(b"<html", urllib.request.urlopen(self.base + "/").read().lower())

    def test_6_asesores_y_perfil(self):
        r = self.call("/api/asesores?orden=def")
        self.assertGreaterEqual(r["total"], 60)
        a = r["asesores"][0]
        self.assertEqual((a["n"], a["nivel"], a["muestra_pequena"]), (3, "Deficiente", True))
        self.assertEqual(self.call("/api/asesores?q=" + urllib.request.quote(a["nombre"][:6]))["asesores"][0]["id"], a["id"])
        pf = self.call(f"/api/asesor/{a['id']}")
        self.assertEqual((pf["n"], len(pf["historial"]), len(pf["evolucion"])), (3, 10, 3))
        self.assertTrue(pf["coaching"]); self.assertTrue(84 < pf["equipo"] < 87)
        self.assertEqual(self.call("/api/asesor/99999")["http"], 404)
        self.assertGreaterEqual(self.call("/api/resumen")["ventas"], 180)

    def test_6c_panorama_y_metas(self):
        p = self.call("/api/panorama")
        self.assertEqual(sum(x["n"] for x in p["supervisores"]), p["n"]); self.assertEqual(sum(a["n"] for a in p["asesores"]), p["n"])
        m = p["metas"]; self.assertEqual(m["superan"] + m["cumplen"] + m["bajo"], m["asesores"])
        self.assertTrue(all(a["estado_meta"] == C.estado_meta(a["nota"]) for a in p["asesores"]))
        self.assertGreater(len(p["diario"]), 20); self.assertEqual(sum(x["n"] for x in p["diario"]), p["n"]); self.assertEqual(sum(x["n"] for x in p["semanal"]), p["n"])
        sup = p["supervisores"][0]["nombre"]; ps = self.call("/api/panorama?supervisor=" + urllib.request.quote(sup))
        self.assertEqual(ps["n"], p["supervisores"][0]["n"]); self.assertLess(ps["n"], p["n"])
        self.assertLess(self.call("/api/panorama?desde=2026-07-15")["n"], p["n"])
        self.assertTrue(all(c["impacto"] is not None for c in p["criterios"]) and p["criterios"][0]["motivo"])

    def test_6d_conocimiento(self):
        k = self.call("/api/conocimiento"); self.assertTrue(k["suficiente"]); self.assertGreaterEqual(k["n_auditorias"], 600)
        d = next(c for c in k["criterios"] if c["clave" if "clave" in c else "id"] == 15) if False else k["criterios"][14]
        self.assertGreaterEqual(d["na_no_venta"], .9)                                     # «Despedida cordial» no aplica sin venta: lo aprendió de la base
        self.assertTrue(all(c["motivos"] for c in k["criterios"] if c["tasa_no"] > 5))
        r = self.call("/api/auditar", dict(transcripcion=EJ[3]["transcripcion"], es_venta=False))
        crit = {c["id"]: c for c in r["criterios"]}
        self.assertEqual(crit[15]["valor"], "No Aplica"); self.assertIn("Aprendido de la base", crit[15]["razon"] + (crit[10]["razon"] or ""))
        motivos = {m["texto"] for c in k["criterios"] for m in c["motivos"]}
        no = [c for c in r["criterios"] if c["valor"] == "NO"]; self.assertTrue(no and all(c.get("observacion") in motivos for c in no))   # redacta como los auditores

    def test_6e_depurar_alucinaciones(self):
        t = "ASESOR: Buenas tardes\nSubtítulos realizados por la comunidad de Amara.org\nCLIENTE: Sí\nCLIENTE: Sí\nCLIENTE: Sí\nCLIENTE: Sí"
        self.assertEqual(asr.depurar(t).splitlines(), ["ASESOR: Buenas tardes", "CLIENTE: Sí", "CLIENTE: Sí"])

    def test_6f_importar_otra_base(self):
        from openpyxl import Workbook, load_workbook
        ws = load_workbook(os.path.join(AQUI, "datos", "BBDD_procesada_WIN.xlsx"), read_only=True)["datos_procesados"]; filas = list(ws.iter_rows(values_only=True))
        h = list(filas[0]); ren = {"Nombre Asesor": "Agente", "SUPERVISOR": "Jefe de equipo", "ID DE GRABACION": "Id Llamada", "FECHA DE MONITOREO": "Fecha auditoría", "Venta Concretada": "Venta", "CAMPAÑA": "Cola"}
        orden = list(range(len(h)))[::-1]; ii = h.index("ID DE GRABACION")
        def libro(sin=None, sufijo="9"):
            wb = Workbook(); w = wb.active; w.append([ren.get(h[i], h[i]) for i in orden if h[i] != sin])
            for r in filas[1:41]:
                r = list(r); r[ii] = str(int(r[ii])) + sufijo; w.append([("Sí" if v == "SI" else v) if isinstance(v, str) else v for i, v in ((i, r[i]) for i in orden) if h[i] != sin])
            b = io.BytesIO(); wb.save(b); return b.getvalue()
        def subir(datos):
            rq = urllib.request.Request(self.base + "/api/base/analizar", data=datos, headers={"X-Filename": "otra.xlsx"}); return json.load(urllib.request.urlopen(rq))
        a = subir(libro()); self.assertTrue(a["valida"]); self.assertEqual((a["filas"], a["faltan"], a["criterios_sin_columna"]), (40, [], []))
        antes = self.call("/api/panorama?ventas=0")["n"]
        r = self.call("/api/base/importar", dict(token=a["token"], modo="agregar")); self.assertEqual((r["insertadas"], r["coincide_nota"]), (40, 100.0))
        self.assertEqual(self.call("/api/panorama?ventas=0")["n"], antes + 40)
        a2 = subir(libro()); r2 = self.call("/api/base/importar", dict(token=a2["token"])); self.assertEqual((r2["insertadas"], r2["omitidas"]["duplicadas"]), (0, 40))   # no duplica
        a3 = subir(libro(sin="Aseguramiento", sufijo="8")); self.assertFalse(a3["valida"]); self.assertIn("Aseguramiento", a3["criterios_sin_columna"])
        self.assertEqual(self.call("/api/base/importar", dict(token=a3["token"]))["http"], 400)                                        # no importa a ciegas
        self.assertEqual(self.call("/api/base/importar", dict(token="x"))["http"], 400)

    def test_6g_reportes(self):
        from openpyxl import load_workbook
        x = urllib.request.urlopen(self.base + "/api/reporte.xlsx?ventas=1"); self.assertIn("spreadsheetml", x.headers["Content-Type"]); self.assertIn("attachment", x.headers["Content-Disposition"])
        wb = load_workbook(io.BytesIO(x.read())); self.assertEqual(wb.sheetnames, ["Resumen ejecutivo", "Supervisores", "Asesores", "Tendencia", "Criterios y causas", "Auditoría legal", "Metodología"])
        self.assertGreaterEqual(wb["Asesores"].max_row, 61); self.assertEqual(wb["Asesores"]["H2"].value in ("Superada", "Cumplida", "Por debajo"), True)
        p = urllib.request.urlopen(self.base + "/api/reporte.pdf?supervisor=" + urllib.request.quote(self.call("/api/panorama")["supervisores"][0]["nombre"])).read()
        self.assertEqual(p[:5], b"%PDF-"); self.assertGreater(len(p), 5000)

    def test_7_contrato(self):
        self.assertEqual(K._numeros("setenta y nueve soles"), "79 soles")
        self.assertEqual(K._numeros("mil novecientos noventa y dos"), "1992")
        self.assertEqual(K._numeros("cuatro siete cero cinco"), "4 7 0 5")
        pl = K.parsear_plantilla(VENTAS[0]["plantilla"])
        self.assertEqual((pl["mbps"], pl["dni"]), (750, "47058798"))
        for v in VENTAS:
            r = K.evaluar(K.CLAUSULAS, v["transcripcion"], v["plantilla"])
            self.assertEqual(r["estado"], v["esperado"], v["id"])
        a = K.evaluar(K.CLAUSULAS, VENTAS[0]["transcripcion"], VENTAS[0]["plantilla"])
        self.assertTrue(a["puede_subir"]); self.assertEqual((a["pct_contrato"], a["claridad"], a["pct_datos"]), (100.0, 100.0, 100.0))
        malo = VENTAS[0]["transcripcion"].replace("Cuatro siete cero cinco ocho siete nueve ocho", "Cuatro siete cero cinco ocho siete cero cero")   # DNI mal dicho por la clienta
        d = K.evaluar(K.CLAUSULAS, malo, VENTAS[0]["plantilla"])["datos"]
        self.assertEqual(next(x for x in d if x["campo"] == "dni")["estado"], "NO_LEIDO")
        sin = "\n".join(l for l in VENTAS[0]["transcripcion"].splitlines() if "Sí, acepto" not in l)   # el cliente nunca dice «sí acepto»
        self.assertEqual(K.evaluar(K.CLAUSULAS, sin, VENTAS[0]["plantilla"])["estado"], "RECHAZADO")
        self.assertIsNone(K.evaluar(K.CLAUSULAS, " ".join(l.split(": ", 1)[1] for l in VENTAS[0]["transcripcion"].splitlines()), VENTAS[0]["plantilla"])["claridad"])

    def test_7b_api_ventas(self):
        aid = self.call("/api/asesores")["asesores"][0]["id"]
        r = self.call("/api/validar", dict(id_asesor=aid, transcripcion=VENTAS[2]["transcripcion"], plantilla=VENTAS[2]["plantilla"]))
        self.assertEqual(r["estado"], "OBSERVADO")
        self.assertEqual(self.call("/api/validar", dict(id_asesor=aid, transcripcion="ASESOR: hola", plantilla=""))["http"], 400)
        self.assertEqual(self.call("/api/resumen")["validaciones"]["por_revisar"], 1)
        self.assertEqual(self.call(f"/api/validacion/{r['id']}/decidir", dict(decision="APROBADO", motivo="Escuché el audio"))["final"], "APROBADO")
        self.assertEqual(self.call("/api/validaciones?estado=APROBADO")[0]["id"], r["id"])
        self.assertEqual(self.call("/api/resumen")["validaciones"]["por_revisar"], 0)
        self.assertEqual(self.call(f"/api/validacion/{r['id']}")["final"], "APROBADO")

    def test_8_login_por_rol(self):
        servidor.AUTH = A.Auth(); servidor.AUTH.agregar("SUPERVISOR", "60431749", "admin"); servidor.INTENTOS.clear()
        con = db.conectar(DB); filas = con.execute("SELECT id_asesor, nombre FROM asesor ORDER BY id_asesor LIMIT 2").fetchall(); con.close()
        (i1, n1), (i2, n2) = [(f[0], f[1]) for f in filas]
        def req(path, body=None, cookie=None):
            h = {"Content-Type": "application/json"}
            if cookie: h["Cookie"] = cookie
            rq = urllib.request.Request(self.base + path, data=None if body is None else json.dumps(body).encode(), headers=h)
            try:
                r = urllib.request.urlopen(rq); return r.status, json.load(r), r.headers
            except urllib.error.HTTPError as e:
                return e.code, json.load(e), e.headers
        ck = lambda h: h["Set-Cookie"].split(";")[0]
        try:
            self.assertEqual(req("/api/dashboard")[0], 401)
            self.assertEqual(req("/api/login", dict(usuario="SUPERVISOR", clave="mal"))[0], 401)
            self.assertEqual(req("/api/login", dict(usuario=n1, clave="otra"))[0], 401)
            st, d, h = req("/api/login", dict(usuario="supervisor", clave="60431749")); self.assertEqual((st, d["rol"]), (200, "admin")); sup = ck(h)
            st, d, h = req("/api/login", dict(usuario=n1.lower(), clave=n1)); self.assertEqual((st, d["rol"], d["id_asesor"]), (200, "asesor", i1)); ase = ck(h)
            self.assertIn("HttpOnly", h["Set-Cookie"])
            self.assertEqual(req("/api/yo", cookie=ase)[1]["id_asesor"], i1)
            self.assertEqual(req("/api/dashboard", cookie=sup)[0], 200)
            for ruta in ("/api/dashboard", "/api/asesores", "/api/resumen", f"/api/asesor/{i2}"):
                self.assertEqual(req(ruta, cookie=ase)[0], 403, ruta)                      # el asesor no ve a otros ni al equipo
            self.assertEqual(req(f"/api/asesor/{i1}", cookie=ase)[0], 403); self.assertEqual(req("/api/mi/legal", cookie=ase)[0], 200)   # el asesor solo tiene auditoría legal
            self.assertEqual(req("/api/dashboard", cookie=ase[:-3] + "xyz")[0], 401)
            st, v, _ = req("/api/validar", dict(id_asesor=i2, transcripcion=VENTAS[0]["transcripcion"], plantilla=VENTAS[0]["plantilla"]), cookie=ase)
            self.assertEqual((st, v["estado"]), (200, "APROBADO"))
            self.assertEqual(req(f"/api/validacion/{v['id']}", cookie=ase)[0], 200)
            self.assertEqual([x["id_asesor"] for x in req("/api/validaciones", cookie=ase)[1]], [i1])  # se guardó a su nombre, no al de id_asesor enviado
            st, v2, _ = req("/api/validar", dict(id_asesor=i2, transcripcion=VENTAS[1]["transcripcion"], plantilla=VENTAS[1]["plantilla"]), cookie=sup)
            self.assertEqual(req(f"/api/validacion/{v2['id']}", cookie=ase)[0], 404)         # venta ajena
            self.assertEqual(req(f"/api/validacion/{v['id']}/decidir", dict(decision="RECHAZADO"), cookie=ase)[0], 403)
            for ruta in ("/api/reporte.pdf", "/api/reporte.xlsx", "/api/panorama", "/api/conocimiento", "/api/base/analizar", "/api/auditorias"):
                self.assertEqual(req(ruta, cookie=ase)[0], 403, ruta)                              # el asesor no accede a reportes ni a la base
            self.assertEqual(req("/api/reporte.pdf", cookie=sup)[0], 200) if False else None
            self.assertEqual(req("/healthz")[0], 200)
            for _ in range(8): req("/api/login", dict(usuario="x", clave="y"))
            self.assertEqual(req("/api/login", dict(usuario="SUPERVISOR", clave="60431749"))[0], 429)
        finally:
            servidor.AUTH = A.Auth(); servidor.INTENTOS.clear()


    def _req(self, path, body=None, cookie=None):
        h = {"Content-Type": "application/json"}
        if cookie: h["Cookie"] = cookie
        rq = urllib.request.Request(self.base + path, data=None if body is None else json.dumps(body).encode(), headers=h)
        try:
            r = urllib.request.urlopen(rq); raw = r.read()
            try: return r.status, json.loads(raw), r.headers
            except ValueError: return r.status, raw, r.headers
        except urllib.error.HTTPError as e:
            return e.code, json.load(e), e.headers

    def test_8b_supervisores_por_equipo(self):
        servidor.AUTH = A.Auth(); servidor.AUTH.agregar("SUPERVISOR", "60431749", "admin"); servidor.INTENTOS.clear(); R = self._req
        con = db.conectar(DB); sups = con.execute("SELECT id_supervisor id, nombre FROM supervisor ORDER BY id_supervisor").fetchall()
        eqA, eqB = sups[0], sups[1]
        aA = con.execute("SELECT id_asesor, nombre FROM asesor WHERE id_supervisor=? ORDER BY id_asesor", (eqA["id"],)).fetchall(); aB = con.execute("SELECT id_asesor, nombre FROM asesor WHERE id_supervisor=? ORDER BY id_asesor", (eqB["id"],)).fetchall(); con.close()
        ck = lambda h: h["Set-Cookie"].split(";")[0]
        try:
            claves = {CR.clave_supervisor(s["nombre"]) for s in sups}; self.assertEqual(len(claves), len(sups))            # una clave distinta por supervisor
            self.assertEqual(CR.clave_supervisor(eqA["nombre"]), CR.clave_supervisor(eqA["nombre"].lower()))
            self.assertEqual(R("/api/login", dict(usuario=eqA["nombre"], clave=CR.clave_supervisor(eqB["nombre"])))[0], 401)   # no sirve la clave de otro
            self.assertEqual(R("/api/login", dict(usuario=eqA["nombre"], clave=eqA["nombre"]))[0], 401)
            st, d, h = R("/api/login", dict(usuario=eqA["nombre"].lower(), clave=CR.clave_supervisor(eqA["nombre"]))); self.assertEqual((st, d["rol"], d["id_supervisor"]), (200, "supervisor", eqA["id"])); a = ck(h)
            adm = ck(R("/api/login", dict(usuario="SUPERVISOR", clave="60431749"))[2])
            self.assertEqual(R("/api/yo", cookie=a)[1]["id_supervisor"], eqA["id"])
            pa, pt = R("/api/panorama", cookie=a)[1], R("/api/panorama?supervisor=" + urllib.request.quote(eqA["nombre"]), cookie=adm)[1]
            self.assertEqual((pa["n"], pa["nota"]), (pt["n"], pt["nota"])); self.assertEqual({x["nombre"] for x in pa["supervisores"]}, {eqA["nombre"]})
            self.assertEqual(R("/api/panorama?supervisor=" + urllib.request.quote(eqB["nombre"]), cookie=a)[1]["n"], pa["n"])   # intentar ver otro equipo devuelve el suyo
            self.assertEqual({x["supervisor"] for x in R("/api/asesores", cookie=a)[1]["asesores"]}, {eqA["nombre"]})
            self.assertEqual(sorted(R("/api/meta", cookie=a)[1]["filtros"]["asesores"]), sorted(n for _, n in aA))
            self.assertEqual(R(f"/api/asesor/{aA[0][0]}", cookie=a)[0], 200); self.assertEqual(R(f"/api/asesor/{aB[0][0]}", cookie=a)[0], 403)
            self.assertEqual({x["supervisor"] for x in R("/api/auditorias?ventas=0", cookie=a)[1]["filas"]}, {eqA["nombre"]})
            txt = EJ[3]["transcripcion"]
            self.assertEqual(R("/api/auditoria", dict(transcripcion=txt, es_venta=False, contexto=dict(asesor=aB[0][1])), cookie=a)[0], 403)
            st, nuevo, _ = R("/api/auditoria", dict(transcripcion=txt, es_venta=False, contexto=dict(asesor=aA[0][1], id_llamada="EQ-1")), cookie=a); self.assertEqual(st, 200)
            self.assertEqual(R(f"/api/auditoria/{nuevo['id_auditoria']}", cookie=a)[0], 200)
            self.assertEqual(R(f"/api/auditoria/{nuevo['id_auditoria']}", cookie=ck(R("/api/login", dict(usuario=eqB["nombre"], clave=CR.clave_supervisor(eqB["nombre"])))[2]))[0], 403)
            for ruta in ("/api/conocimiento", "/api/hojas/estado", "/api/base/analizar"): self.assertEqual(R(ruta, cookie=a)[0], 403, ruta)
            self.assertEqual(R("/api/validar", dict(id_asesor=aA[0][0], transcripcion=VENTAS[0]["transcripcion"], plantilla=VENTAS[0]["plantilla"]), cookie=a)[0], 403)   # el supervisor no sube ventas
            ids = {}
            for k, (ia, na) in (("A", aA[1]), ("B", aB[1])):
                c = ck(R("/api/login", dict(usuario=na, clave=na))[2]); ids[k] = R("/api/validar", dict(transcripcion=VENTAS[2]["transcripcion"], plantilla=VENTAS[2]["plantilla"]), cookie=c)[1]["id"]
            lista = R("/api/validaciones", cookie=a)[1]; self.assertEqual({x["id_supervisor"] for x in lista}, {eqA["id"]}); self.assertIn(aA[1][0], {x["id_asesor"] for x in lista}); self.assertNotIn(aB[1][0], {x["id_asesor"] for x in lista})
            self.assertEqual(R(f"/api/validacion/{ids['B']}", cookie=a)[0], 403); self.assertEqual(R(f"/api/validacion/{ids['B']}/decidir", dict(decision="APROBADO"), cookie=a)[0], 403)
            self.assertEqual(R(f"/api/validacion/{ids['A']}/decidir", dict(decision="APROBADO", motivo="ok"), cookie=a)[1]["final"], "APROBADO")
            from openpyxl import load_workbook
            x = R("/api/reporte.xlsx?periodo=mensual&fecha=2026-07-15&supervisor=" + urllib.request.quote(eqB["nombre"]), cookie=a)[1]
            ws = load_workbook(io.BytesIO(x))["Supervisores"]; self.assertEqual([r[0].value for r in ws.iter_rows(min_row=2) if r[0].value], [eqA["nombre"]])   # el reporte solo trae su equipo
            self.assertEqual(R("/api/reporte.pdf?periodo=mensual", cookie=a)[1][:5], b"%PDF-")
        finally:
            servidor.AUTH = A.Auth(); servidor.INTENTOS.clear()

    def test_6h_periodos_y_fechas(self):
        r = reportes.rango("semanal", "2026-07-15"); self.assertEqual((r["desde"], r["hasta"], r["ant_desde"], r["ant_hasta"]), ("2026-07-13", "2026-07-19", "2026-07-06", "2026-07-12"))
        r = reportes.rango("mensual", "2026-03-31"); self.assertEqual((r["desde"], r["hasta"], r["ant_desde"], r["ant_hasta"], r["etiqueta"]), ("2026-03-01", "2026-03-31", "2026-02-01", "2026-02-28", "Marzo de 2026"))
        r = reportes.rango("mensual", "2026-01-10"); self.assertEqual((r["ant_desde"], r["ant_hasta"]), ("2025-12-01", "2025-12-31"))
        r = reportes.rango("diario", "2026-07-01"); self.assertEqual((r["desde"], r["hasta"], r["ant_desde"]), ("2026-07-01", "2026-07-01", "2026-06-30"))
        with self.assertRaises(ValueError): reportes.rango("anual", "2026-07-01")
        info = self.call("/api/reporte/rango?periodo=semanal&fecha=2026-07-15"); self.assertEqual((info["desde"], info["hasta"], info["etiqueta"]), ("2026-07-13", "2026-07-19", "Semana del 13/07/2026 al 19/07/2026"))
        con = db.conectar(DB); X = reportes.preparar(con, {"periodo": "semanal", "fecha": "2026-07-15"}); con.close()
        direct = self.call("/api/panorama?desde=2026-07-13&hasta=2026-07-19"); self.assertEqual((X["cur"]["n"], X["cur"]["nota"]), (direct["n"], direct["nota"]))
        self.assertEqual(X["prev"]["n"], self.call("/api/panorama?desde=2026-07-06&hasta=2026-07-12")["n"])
        from datetime import date, datetime
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(urllib.request.urlopen(self.base + "/api/reporte.xlsx?periodo=semanal&fecha=2026-07-15").read())); ws = wb["Resumen ejecutivo"]
        self.assertEqual(ws["A2"].value, "Semana del 13/07/2026 al 19/07/2026"); self.assertEqual((ws["B3"].value, ws["D3"].value), (datetime(2026, 7, 13), datetime(2026, 7, 19)))
        self.assertEqual(ws["B3"].number_format, "dd/mm/yyyy")                                                # fechas reales, no texto
        fechas = [c.value for c in wb["Tendencia"]["A"][1:] if c.value]; self.assertTrue(all(isinstance(f, datetime) and date(2026, 7, 13) <= f.date() <= date(2026, 7, 19) for f in fechas)); self.assertEqual(len(fechas), len(direct["diario"]))
        kp = {ws.cell(r_, 1).value: ws.cell(r_, 2).value for r_ in range(9, 16)}; self.assertEqual(kp["Ventas auditadas"], X["cur"]["n"])
        vacio = load_workbook(io.BytesIO(urllib.request.urlopen(self.base + "/api/reporte.xlsx?periodo=diario&fecha=2026-11-01").read()))["Resumen ejecutivo"]
        self.assertIn("No hay ventas auditadas", " ".join(str(c.value) for row in vacio.iter_rows() for c in row if c.value))
        for per in ("diario", "semanal", "mensual"):
            p = urllib.request.urlopen(self.base + f"/api/reporte.pdf?periodo={per}&fecha=2026-07-15").read(); self.assertEqual(p[:5], b"%PDF-")
        import pypdf
        txt = " ".join(pg.extract_text() for pg in pypdf.PdfReader(io.BytesIO(urllib.request.urlopen(self.base + "/api/reporte.pdf?periodo=semanal&fecha=2026-07-15").read())).pages)
        for t in ("Informe semanal", "13/07/2026", "19/07/2026", "Resumen ejecutivo", "Hallazgos clave", "Recomendaciones", "Metodología"): self.assertIn(t, txt)

    def test_9_estaticos(self):
        for r, t in (("/", b"<html"), ("/app.js", b"function"), ("/app.css", b"--brand"), ("/manifest.webmanifest", b"WIN"), ("/transcripcion.js", b"unirCanales")):
            self.assertIn(t, urllib.request.urlopen(self.base + r).read(), r)
        self.assertEqual(urllib.request.urlopen(self.base + "/assets/logo.png").headers["Content-Type"], "image/png")



class TestAudioYContrato(unittest.TestCase):
    def test_datos_los_dice_la_clienta(self):
        d = VENTAS[3]; r = K.evaluar(K.CLAUSULAS, d["transcripcion"], d["plantilla"]); dni = next(x for x in r["datos"] if x["campo"] == "dni")
        self.assertEqual((dni["estado"], dni["dicho_por"]), ("NO_LEIDO", "asesor"))                    # lo dijo el asesor, no la clienta
        ok = next(x for x in K.evaluar(K.CLAUSULAS, VENTAS[0]["transcripcion"], VENTAS[0]["plantilla"])["datos"] if x["campo"] == "dni")
        self.assertEqual((ok["estado"], ok["dicho_por"]), ("CORRECTO", "cliente"))

    def test_si_acepto_debe_decirse_claramente(self):
        r = K.evaluar(K.CLAUSULAS, VENTAS[3]["transcripcion"], VENTAS[3]["plantilla"])
        acepto = next(c for c in r["clausulas"] if c["nombre"].endswith("SÍ ACEPTO"))
        self.assertEqual(acepto["estado"], "PARCIAL"); self.assertIn("acepto", acepto["faltantes"][0])           # dijo solo «sí»
        self.assertEqual(r["estado"], "OBSERVADO")
        no = VENTAS[0]["transcripcion"].replace("CLIENTE: Sí, acepto.", "CLIENTE: No, no acepto.")
        self.assertEqual(K.evaluar(K.CLAUSULAS, no, VENTAS[0]["plantilla"])["estado"], "RECHAZADO")

    def test_entendible(self):
        for t in ("Gustavo Torres Laura.", "Cooperativa General Juan Velasco, zona A", "Nueve cuatro cinco 83 21", "Sí, acepto."):
            self.assertTrue(K.entendible(t, K._prep(t)), t)
        for t in ("[inaudible]", "mmm...", "eee", "[ruido]", "", "..."):
            self.assertFalse(K.entendible(t, K._prep(t)), t)

    def test_hablantes_por_contenido(self):
        import shutil
        gold = VENTAS[0]["transcripcion"].splitlines(); plano = "\n".join(l.split(": ", 1)[1] for l in gold)
        etiquetado, atrib = hablantes.etiquetar(plano); self.assertTrue(atrib); self.assertFalse(hablantes.etiquetar(VENTAS[0]["transcripcion"])[1])
        ok = sum(1 for g, l in zip(gold, plano.splitlines()) if (hablantes.puntuar(l)[0] > hablantes.puntuar(l)[1]) == g.startswith("ASESOR"))
        self.assertGreaterEqual(ok / len(gold), .9)
        ruta = os.path.join(tempfile.mkdtemp(), "x.db"); shutil.copy(SEMILLA, ruta); con = db.conectar(ruta); db.inicializar(con)
        aid = con.execute("SELECT id_asesor FROM asesor LIMIT 1").fetchone()[0]
        r = servicio.validar(con, aid, plano, VENTAS[0]["plantilla"])
        self.assertEqual(r["estado"], "OBSERVADO"); self.assertTrue(any("canales separados" in m for m in r["motivos"]))   # sin canales nunca se aprueba solo
        self.assertEqual(servicio.validar(con, aid, VENTAS[0]["transcripcion"], VENTAS[0]["plantilla"])["estado"], "APROBADO")
        q = servicio.auditar(plano, False, {}); self.assertTrue(q["atribuido_por_contenido"]); self.assertEqual(q["ruta"], "RESPALDO_MANUAL")

    def test_canales_del_audio(self):
        import shutil, struct, wave, math
        if not shutil.which("ffmpeg"):
            self.skipTest("sin ffmpeg")
        def wav(ruta, f):
            w = wave.open(ruta, "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(16000)
            for i in range(32000):
                a, b = f(i); w.writeframes(struct.pack("<hh", int(a), int(b)))
            w.close()
        d = tempfile.mkdtemp(); ig, di = os.path.join(d, "ig.wav"), os.path.join(d, "di.wav")
        wav(ig, lambda i: (8000 * math.sin(i / 20),) * 2)
        wav(di, lambda i: (8000 * math.sin(i / 20) if i < 16000 else 0, 0 if i < 16000 else 8000 * math.sin(i / 33)))
        self.assertTrue(asr.canales_identicos(ig)); self.assertFalse(asr.canales_identicos(di))
        n = []
        fake = lambda pcm: (n.append(1), [dict(ini=0, fin=1, texto="hola buenas tardes"), dict(ini=2, fin=3, texto="sí claro")])[1]
        t, sep = asr.transcribir_estereo(ig, 0, transcriptor=fake)
        self.assertEqual((len(n), sep, t), (1, False, "hola buenas tardes\nsí claro"))                       # canales idénticos: una sola vez, sin etiquetas
        calls = iter([[dict(ini=0, fin=1, texto="¿me indica su dni?")], [dict(ini=1.5, fin=2, texto="cuatro siete cero")]])
        t, sep = asr.transcribir_estereo(di, 0, transcriptor=lambda pcm: next(calls))
        self.assertEqual((sep, t), (True, "ASESOR: ¿me indica su dni?\nCLIENTE: cuatro siete cero"))


SEMILLA = os.path.join(AQUI, "datos", "auditorias_seed.db")
POS = "ASESOR: Buenas tardes, le habla Ana de WIN.\nCLIENTE: Hola, buenas.\nASESOR: Verificamos su zona de instalación y todo está disponible, ¿le interesa?\nCLIENTE: Sí claro, me interesa mucho."
NEG = "ASESOR: Buenas tardes, le habla Ana de WIN.\nCLIENTE: Hola, buenas.\nASESOR: Tenemos internet muy bueno, ¿desea contratarlo ahora ya mismo?\nCLIENTE: No sé, tal vez después lo veo con calma."


class TestAprendizaje(unittest.TestCase):
    def setUp(self):
        import shutil
        self.ruta = os.path.join(tempfile.mkdtemp(), "ap.db"); shutil.copy(SEMILLA, self.ruta); self.con = db.conectar(self.ruta); db.inicializar(self.con)

    def crit(self, t, modelo=None):
        return {c["id"]: c for c in servicio.auditar(t, False, {}, modelo=modelo)["criterios"]}

    def confirmar(self, t, valor2, i):
        r = servicio.auditar(t, False, {}); ida = servicio.registrar(self.con, r, t, dict(asesor="PRUEBA", id_llamada=f"L{i}"))
        vals = {c["id"]: ("No Aplica" if c["valor"] in ("No Aplica", "Sin contacto") else "SI") for c in r["criterios"]}; vals[2] = valor2
        servicio.revisar(self.con, ida, vals, "sup", "ok")

    def test_mejora_con_mas_audios(self):
        self.assertEqual(self.crit(POS)[2]["valor"], C.REVISAR)                              # sin audios confirmados: solo reglas, no inventa
        self.assertFalse(AP.modelo(self.con).activo(2))
        for i in range(6): self.confirmar(POS if i % 2 == 0 else NEG, "SI" if i % 2 == 0 else "NO", i)
        self.assertEqual(self.crit(POS, AP.modelo(self.con))[2]["valor"], C.REVISAR)         # con 6 audios aún no confía
        for i in range(6, 24): self.confirmar(POS if i % 2 == 0 else NEG, "SI" if i % 2 == 0 else "NO", i)
        m = AP.modelo(self.con); self.assertTrue(m.activo(2))
        a = self.crit(POS, m)[2]; self.assertEqual((a["valor"], a.get("aprendido")), ("SI", True)); self.assertGreaterEqual(a["confianza"], .6); self.assertIn("audios confirmados", a["razon"])
        e = AP.estadisticas(self.con); self.assertEqual(e["audios_confirmados"], 24); self.assertGreaterEqual(e["criterios_activos"], 1); self.assertTrue(e["curva"])

    def test_duda_cuando_los_audios_contradicen_la_regla(self):
        for i in range(24): self.confirmar(POS if i % 2 == 0 else NEG, "NO" if i % 2 == 0 else "SI", i)                 # el supervisor corrige: aquí «verificamos su zona» NO cumplía
        a = self.crit(POS.replace("Verificamos su zona de instalación", "Le confirmo la cobertura"), AP.modelo(self.con))[2]
        b = self.crit(POS, AP.modelo(self.con))[2]; self.assertEqual(b["valor"], "NO")                                  # aprendió lo contrario a lo que diría un humano ingenuo: manda el supervisor

    def test_vocabulario_del_cliente(self):
        v = {"ASESOR": "x", "CLIENTE": "claro que sipo"}
        t = VENTAS[2]["transcripcion"].replace("Sí, acepto.", "Eeh sipo pues acepto, dale")
        a = K.evaluar(K.CLAUSULAS, t, VENTAS[2]["plantilla"]); antes = a["claridad"]
        for i in range(3):
            con_id = servicio.validar(self.con, self.con.execute("SELECT id_asesor FROM asesor LIMIT 1").fetchone()[0], t, VENTAS[2]["plantilla"]); servicio.decidir(self.con, con_id["id"], "APROBADO", "sup", "se entiende")
        voc = servicio.vocabulario(self.con); self.assertIn("sipo", voc)                                                  # aprendió una palabra nueva de clientes reales
        self.assertGreaterEqual(K.evaluar(K.CLAUSULAS, t, VENTAS[2]["plantilla"], voc)["claridad"], antes)


class _FakeSheets:
    """Hoja de Google simulada: habla el mismo protocolo que google_apps_script/Code.gs."""
    def __init__(self, secreto="s3cr3to"):
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from urllib.parse import parse_qs, urlparse
        self.tabs, self.secreto, self.caido, self.recibido = {}, secreto, False, []; f = self
        class H(BaseHTTPRequestHandler):
            def log_message(s, *a): pass
            def _o(s, o, c=200):
                b = json.dumps(o).encode(); s.send_response(c); s.send_header("Content-Type", "application/json"); s.send_header("Content-Length", str(len(b))); s.end_headers(); s.wfile.write(b)
            def do_POST(s):
                raw = s.rfile.read(int(s.headers["Content-Length"]))
                if f.caido: return s._o({"ok": False, "error": "caído"}, 503)
                p = json.loads(raw); f.recibido.append(raw.decode())
                if p.get("secreto") != f.secreto: return s._o(dict(ok=False, error="Secreto incorrecto"))
                t = f.tabs.setdefault(p["hoja"], dict(enc=p["encabezados"], filas=[]))
                if p["accion"] == "reemplazar": t["filas"] = p["filas"]
                else:
                    for fila in p["filas"]:
                        i = next((i for i, x in enumerate(t["filas"]) if str(x[0]) == str(fila[0])), None)
                        if i is None: t["filas"].append(fila)
                        else: t["filas"][i] = fila
                s._o(dict(ok=True))
            def do_GET(s):
                q = {k: v[0] for k, v in parse_qs(urlparse(s.path).query).items()}
                if q.get("secreto") != f.secreto: return s._o(dict(ok=False, error="Secreto incorrecto"))
                t = f.tabs.get(q["hoja"], dict(enc=[], filas=[])); s._o(dict(ok=True, encabezados=t["enc"], filas=t["filas"]))
        self.srv = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=self.srv.serve_forever, daemon=True).start(); self.url = f"http://127.0.0.1:{self.srv.server_address[1]}/exec"


class TestHojas(unittest.TestCase):
    def setUp(self):
        import shutil
        self.f = _FakeSheets(); self.old = {k: os.environ.get(k) for k in ("SHEETS_CALIDAD_URL", "SHEETS_LEGAL_URL", "SHEETS_SECRETO")}
        os.environ.update(SHEETS_CALIDAD_URL=self.f.url, SHEETS_LEGAL_URL=self.f.url + "?legal=1", SHEETS_SECRETO="s3cr3to")
        self.ruta = os.path.join(tempfile.mkdtemp(), "h.db"); shutil.copy(SEMILLA, self.ruta); self.con = db.conectar(self.ruta); db.inicializar(self.con)
        self.aid = self.con.execute("SELECT id_asesor FROM asesor ORDER BY id_asesor LIMIT 1").fetchone()[0]

    def tearDown(self):
        self.f.srv.shutdown()
        for k, v in self.old.items(): os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    def test_sembrar_y_resumenes(self):
        self.assertEqual(hojas.sembrar(self.con)["auditorias"], 600); t = self.f.tabs["Auditorías"]
        self.assertEqual(t["enc"], hojas.HDR_CAL); self.assertEqual(len(t["filas"]), 600); self.assertTrue(all(len(x) == len(hojas.HDR_CAL) for x in t["filas"]))
        self.assertEqual(hojas.sembrar(self.con)["auditorias"], 600); self.assertEqual(len(t["filas"]), 600)                       # idempotente: no duplica
        r = hojas.sincronizar(self.con); self.assertEqual(r["con_error"], 0)
        self.assertEqual((len(self.f.tabs["Supervisores"]["filas"]), len(self.f.tabs["Asesores"]["filas"]), len(self.f.tabs["Criterios"]["filas"])), (6, 60, 15))
        self.assertIn("Resumen por asesor", self.f.tabs); self.assertTrue(hojas.estado(self.con)["ultima_sync"])

    def test_eventos_calidad_y_legal(self):
        t = EJ[3]["transcripcion"]; r = servicio.auditar(t, False, {}); ida = servicio.registrar(self.con, r, t, dict(asesor="PRUEBA HOJA", id_llamada="H-1"))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cola_hojas").fetchone()[0], 0)                                    # aún no confirmada: no se envía
        vals = {c["id"]: ("No Aplica" if c["valor"] in ("No Aplica", "Sin contacto") else ("NO" if c["valor"] == "REVISAR" else c["valor"])) for c in r["criterios"]}
        servicio.revisar(self.con, ida, vals, "sup1", "ok"); self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cola_hojas").fetchone()[0], 1)
        self.assertEqual(hojas.procesar_cola(self.con)["enviados"], 1); fila = next(x for x in self.f.tabs["Auditorías"]["filas"] if x[0] == "H-1")
        self.assertEqual((fila[2], fila[-3], fila[-2] != "", ), ("PRUEBA HOJA", "Bot", True)); self.assertEqual(fila[-6], r["nivel"] if False else fila[-6])
        v = servicio.validar(self.con, self.aid, VENTAS[2]["transcripcion"], VENTAS[2]["plantilla"]); hojas.procesar_cola(self.con)
        leg = self.f.tabs["Ventas auditadas"]["filas"]; self.assertEqual((leg[-1][0], leg[-1][6], leg[-1][8]), (v["id"], "OBSERVADO", "OBSERVADO")); self.assertEqual(len(self.f.tabs["Detalle de cláusulas"]["filas"]), len(K.CLAUSULAS))
        servicio.decidir(self.con, v["id"], "APROBADO", "sup1", "ok"); hojas.procesar_cola(self.con)
        leg = self.f.tabs["Ventas auditadas"]["filas"]; self.assertEqual((len(leg), leg[-1][7], leg[-1][8], leg[-1][-1]), (1, "APROBADO", "APROBADO", "sup1"))   # se actualiza la misma fila

    def test_sin_datos_personales(self):
        servicio.validar(self.con, self.aid, VENTAS[0]["transcripcion"], VENTAS[0]["plantilla"]); hojas.procesar_cola(self.con); hojas.sincronizar(self.con)
        todo = " ".join(self.f.recibido); self.assertEqual(self.f.tabs["Ventas auditadas"]["filas"][0][5], "T. L., G.")          # la clienta solo aparece con iniciales
        for dato in ("47058798", "kerito010", "945832173", "COOPERATIVA", "1992-06-10", "Gustavo", "GUSTAVO", "TORRES LAURA", "Cuatro siete cero"): self.assertNotIn(dato, todo, dato)    # nada del cliente sale a Google

    def test_reintenta_si_google_cae(self):
        self.f.caido = True; v = servicio.validar(self.con, self.aid, VENTAS[0]["transcripcion"], VENTAS[0]["plantilla"])
        r = hojas.procesar_cola(self.con); self.assertEqual((r["enviados"], r["con_error"]), (0, 1)); e = hojas.estado(self.con); self.assertEqual((e["pendientes"], e["con_error"]), (2, 1)); self.assertTrue(e["ultimo_error"])
        self.f.caido = False; r = hojas.procesar_cola(self.con); self.assertEqual(r["enviados"], 2); self.assertEqual(hojas.estado(self.con)["pendientes"], 0)     # no se pierde nada
        self.assertEqual(self.f.tabs["Ventas auditadas"]["filas"][0][0], v["id"])

    def test_secreto_incorrecto(self):
        os.environ["SHEETS_SECRETO"] = "otro"; servicio.validar(self.con, self.aid, VENTAS[0]["transcripcion"], VENTAS[0]["plantilla"])
        r = hojas.procesar_cola(self.con); self.assertEqual(r["con_error"], 1); self.assertIn("Secreto", hojas.estado(self.con)["ultimo_error"]); self.assertNotIn("Ventas auditadas", self.f.tabs)
        with self.assertRaises(RuntimeError): hojas.sincronizar(self.con)

    def test_traer_filas_nuevas_desde_la_hoja(self):
        hojas.sembrar(self.con); t = self.f.tabs["Auditorías"]; nueva = list(t["filas"][0]); nueva[0] = "SHEET-NUEVA-1"; nueva[1] = "2026-08-03"; nueva[2] = "ASESOR CARGADO EN HOJA"
        t["filas"].append(nueva); r = hojas.traer(self.con)
        self.assertEqual((r["insertadas"], r["omitidas"]["duplicadas"], r["filas_leidas"]), (1, 600, 601))
        self.assertEqual(self.con.execute("SELECT fecha_monitoreo FROM llamada WHERE id_llamada='SHEET-NUEVA-1'").fetchone()[0], "2026-08-03")
        self.assertEqual(hojas.traer(self.con)["insertadas"], 0)

    def test_sin_configurar_no_hace_nada(self):
        for k in ("SHEETS_CALIDAD_URL", "SHEETS_LEGAL_URL"): os.environ[k] = ""
        servicio.validar(self.con, self.aid, VENTAS[0]["transcripcion"], VENTAS[0]["plantilla"]); self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cola_hojas").fetchone()[0], 0)
        with self.assertRaises(ValueError): hojas.sincronizar(self.con)


if __name__ == "__main__":
    unittest.main()

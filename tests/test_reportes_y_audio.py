"""Descargas de reportes (501 sin la librería, 401 sin sesión, textos con marcado en el PDF) y segmentar() del audio (node).
Ejecutar:  python -m unittest discover -s tests -v"""
import json, os, shutil, subprocess, sys, tempfile, threading, unittest, urllib.error, urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

AQUI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, AQUI)
import servidor
from auditoria import auth as A, db, reportes

MARCADO = "El cliente dijo a<b y luego <br> «sí» & <i>no cerró"


class TestDescargas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.db = os.path.join(cls.tmp, "r.db")
        shutil.copy(servidor.SEED, cls.db)
        con = db.conectar(cls.db); db.inicializar(con)
        con.execute("UPDATE auditoria_criterio SET observacion=? WHERE valor_final='NO'", (MARCADO,)); con.commit(); con.close()
        cls.db_antes, cls.auth_antes = servidor.DB, servidor.AUTH
        servidor.DB, servidor.AUTH = cls.db, A.Auth()
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), servidor.Handler)
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close()
        servidor.DB, servidor.AUTH = cls.db_antes, cls.auth_antes
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def get(self, ruta, cookie=None):
        rq = urllib.request.Request(self.base + ruta, headers={"Cookie": cookie} if cookie else {})
        try:
            r = urllib.request.urlopen(rq); return r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()

    def test_pdf_con_marcado_en_textos(self):
        con = db.conectar(self.db)
        try:
            p = reportes.pdf(con, {})                                     # motivos de los auditores con «<b», «<br>» y «&»
            self.assertEqual(p[:5], b"%PDF-")
            p = reportes.pdf(con, {"campana": "<br> a<b & c"})            # alcance (filtro) con marcado
            self.assertEqual(p[:5], b"%PDF-")
        finally:
            con.close()
        c, h, b = self.get("/api/reporte.pdf?periodo=mensual")
        self.assertEqual((c, h["Content-Type"]), (200, "application/pdf")); self.assertEqual(b[:5], b"%PDF-")

    def test_501_si_falta_reportlab_u_openpyxl(self):
        for lib, ruta in (("reportlab", "/api/reporte.pdf"), ("openpyxl", "/api/reporte.xlsx")):
            ocultar = {k: None for k in list(sys.modules) if k == lib or k.startswith(lib + ".")}
            ocultar[lib] = None
            with mock.patch.dict(sys.modules, ocultar):
                c, h, b = self.get(ruta)
            self.assertEqual(c, 501, lib)
            self.assertIn("application/json", h["Content-Type"])
            err = json.loads(b)["error"]
            self.assertIn(f"Falta instalar {lib}", err); self.assertIn("pip install -r requirements.txt", err)
        self.assertEqual(self.get("/api/reporte.pdf")[0], 200)          # al volver la librería, funciona otra vez

    def test_401_sin_sesion_y_200_con_sesion(self):
        auth = A.Auth(); auth.agregar("admin", "Clave-de-prueba", "admin"); servidor.AUTH = auth
        try:
            c, h, b = self.get("/api/reporte.pdf")
            self.assertEqual(c, 401); self.assertIn("application/json", h["Content-Type"]); self.assertIn("error", json.loads(b))
            c, h, b = self.get("/api/reporte.pdf", "sess=" + auth.token("admin", "admin"))
            self.assertEqual((c, h["Content-Type"]), (200, "application/pdf"))
            self.assertIn('filename="informe_calidad_WIN_', h["Content-Disposition"])
        finally:
            servidor.AUTH = A.Auth()


@unittest.skipUnless(shutil.which("node"), "node no está instalado")
class TestSegmentarNode(unittest.TestCase):
    def test_segmentar(self):
        r = subprocess.run(["node", "--test", os.path.join(AQUI, "tests", "test_segmentar.js")], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()

"""Usuarios de los supervisores: usuario = nombre en MAYÚSCULAS; clave = «WIN-» + 6 caracteres derivados del nombre y de una sal secreta
(AUDITORIA_SAL). Son reproducibles (no se guardan) y distintas por supervisor. Cámbiala definiendo AUDITORIA_SAL en el servidor."""
import hashlib, hmac, os


def clave_supervisor(nombre):
    sal = os.environ.get("AUDITORIA_SAL", "win-auditoria-2026")
    return "WIN-" + hmac.new(sal.encode(), nombre.strip().upper().encode(), hashlib.sha256).hexdigest()[:6].upper()


def listar(con):
    return [dict(usuario=r["nombre"].upper(), clave=clave_supervisor(r["nombre"]), asesores=r["n"]) for r in con.execute(
        "SELECT s.nombre, COUNT(a.id_asesor) n FROM supervisor s LEFT JOIN asesor a ON a.id_supervisor=s.id_supervisor GROUP BY s.id_supervisor ORDER BY s.nombre")]

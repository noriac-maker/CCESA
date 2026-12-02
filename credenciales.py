"""Muestra los usuarios y claves de supervisores:  python credenciales.py [ruta_db]"""
import os, sys
from auditoria import credenciales, db
ruta = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "datos", "auditorias_seed.db")
con = db.conectar(ruta)
print(f"{'USUARIO':<36}{'CLAVE':<12}ASESORES")
for c in credenciales.listar(con):
    print(f"{c['usuario']:<36}{c['clave']:<12}{c['asesores']}")

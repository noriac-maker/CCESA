"""Prueba un audio real SIN abrir la aplicación (necesita:  pip install faster-whisper  y ffmpeg).
  Venta:    python probar_audio.py VENTA.mp3 --modo legal --plantilla plantilla.txt
  Calidad:  python probar_audio.py LLAMADA.mp3 --modo calidad [--venta si|no]
  Sin audio: añade --transcripcion texto.txt para usar una transcripción ya hecha (líneas ASESOR:/CLIENTE: o sin etiquetas)."""
import argparse, os, sys
from auditoria import asr, contrato, hablantes, servicio

ap = argparse.ArgumentParser(); ap.add_argument("audio", nargs="?"); ap.add_argument("--modo", choices=["legal", "calidad"], default="legal"); ap.add_argument("--plantilla")
ap.add_argument("--venta", choices=["si", "no"]); ap.add_argument("--transcripcion"); ap.add_argument("--canal-asesor", type=int, default=0); ap.add_argument("--guardar", action="store_true", help="guarda la transcripción junto al audio")
a = ap.parse_args()
if a.transcripcion:
    texto = open(a.transcripcion, encoding="utf-8").read(); sep = hablantes.tiene_etiquetas(texto)
else:
    if not a.audio: sys.exit("Indica un audio o --transcripcion")
    texto, sep = asr.transcribir_estereo(a.audio, a.canal_asesor)
    print(f"Audio escuchado. Hablantes separados por canal: {'sí' if sep else 'no (se estimarán por el contenido)'}")
    if a.guardar: open(os.path.splitext(a.audio)[0] + ".txt", "w", encoding="utf-8").write(texto)
texto = asr.depurar(texto)
if a.modo == "legal":
    if not a.plantilla: sys.exit("Falta --plantilla (archivo con la plantilla del cliente)")
    t, atrib = hablantes.etiquetar(texto)
    r = contrato.evaluar(contrato.CLAUSULAS, t, open(a.plantilla, encoding="utf-8").read(), atribuido=atrib)
    print(f"\nAUDITORÍA LEGAL: {r['estado']}  ·  contrato {r['pct_contrato']}%  ·  cliente entendible {r['claridad']}%  ·  datos {r['pct_datos']}%")
    for m in r["motivos"]: print("  -", m)
    print("\nDatos del cliente (deben decirlos ellos):")
    for d in r["datos"]: print(f"  {d['etiqueta']:<28}{d['estado']:<11}dicho por: {d['dicho_por']}")
    print("\nCláusulas:")
    for c in r["clausulas"]: print(f"  {c['estado']:<10}{c['nombre']}" + (f"  → {'; '.join(c['faltantes'])}" if c["faltantes"] else ""))
else:
    r = servicio.auditar(texto, None if not a.venta else a.venta == "si", {})
    print(f"\nAUDITORÍA DE CALIDAD (4C): nota {r['nota'] and round(r['nota'], 1)}  ·  {r['nivel']}  ·  ruta: {r['ruta']}")
    for k, v in (r["pilares"] or {}).items(): print(f"  {k:<10}{v:.0f}")
    for c in r["criterios"]: print(f"  {c['valor']:<10}{c['nombre']:<40}conf {c['confianza']}")

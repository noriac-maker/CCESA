# CLAUDE.md · Auditoría de calidad WIN

Sistema semiautomático que audita llamadas de venta: lee el audio o la transcripción, prellena los 15 criterios con
evidencia, verifica la pauta del contrato, calcula la nota con reglas deterministas y deriva al supervisor los casos
dudosos. Python (solo biblioteca estándar + openpyxl/reportlab) + SQLite + web sin build. Repo público de portafolio:
los datos de `datos/` y `ejemplos/` son simulados; nunca subas audios ni datos reales de clientes.

## Comandos
```bash
pip install -r requirements.txt            # openpyxl y reportlab (reportes Excel/PDF)
python servidor.py                         # http://127.0.0.1:8000 (usuario SUPERVISOR; ver DESPLIEGUE.md)
python -m unittest discover -s tests -v    # todas las pruebas (incluye las de node si está instalado)
node --test tests/test_segmentar.js        # solo segmentar() del audio
node --check web/app.js                    # sintaxis (asr-worker.js es módulo: revisa una copia .mjs)
```
Opcional en el servidor: `pip install faster-whisper` + ffmpeg (transcripción en el servidor).

## Estructura
- `servidor.py`: API (`/api/...`) y archivos de `web/`. Errores como JSON `{"error"}` con su código (401 sin sesión,
  501 si falta una librería).
- `auditoria/`: lógica. `config.py` (ficha de 15 criterios), `motor.py` (nota), `extractor.py`, `contrato.py`, `pauta.py`,
  `servicio.py`, `reportes.py` (Excel/PDF), `asr.py` (faster-whisper), `auth.py`, `db.py`.
- `web/app.js`: toda la app (vistas por rol). `web/transcripcion.js`: funciones puras (`unirCanales`, `segmentar`)
  usadas en el navegador y probadas con node. `web/asr-worker.js`: worker persistente con Whisper.
- `tests/`: `test_sistema.py` (extremo a extremo), `test_reportes_y_audio.py`, `test_segmentar.js`.
- `datos/`: Excel de origen y base semilla `auditorias_seed.db`. `demo/` + `build_demo.py`: demo estática.

## No tocar sin pedirlo
`motor.py`, `config.py`, `extractor.py`, `contrato.py`, `pauta.py`, `datos/`, la `.db`, `render.yaml` y `Dockerfile`:
la calificación está validada (600/600 contra el Excel).

## Convenciones
- Español en interfaz, mensajes y nombres de funciones. JS compacto, sin frameworks ni build; el HTML dinámico pasa
  por `esc()` y los textos de error por `toast()`.
- Sin librerías nuevas. Todo texto dinámico que entre a un `Paragraph` de ReportLab va escapado (`_x` en reportes.py).
- Las descargas `a[download]` hacia `/api/reporte.*` se hacen con `fetch` (app.js): un error se muestra, no se descarga.
- Lo que no se pudo probar con audio real se marca como pendiente; no inventar resultados.

## Audio y dependencias externas (internet)
- La transcripción por defecto corre en el navegador: transformers.js 3.0.2 desde **jsDelivr** y modelos
  `Xenova/whisper-tiny|base|small` desde **Hugging Face** (se descargan la primera vez y quedan en caché).
  Sin acceso a esos dominios no hay transcripción en el navegador: queda la transcripción escrita.
- Flujo: decodificar a 16 kHz (remuestreo si el navegador lo ignora) → `segmentar()` quita silencios en ventanas
  ≤ 28 s → el worker transcribe ventana por ventana → `unirCanales()`. Un vigilante corta si no hay avance
  (120 s en descarga; máx(90 s, 6 × promedio por ventana) al transcribir), reintenta con whisper-tiny y luego informa
  la etapa. Si el servidor tiene faster-whisper se usa primero y, si falla, se pasa al navegador.
- No cambiar la versión de transformers.js ni activar WebGPU/COOP/COEP sin poder probarlo con audio real.

# Auditoría de calidad en llamadas de venta · WIN

Sistema semiautomático (CRISP-DM): lee la llamada (audio o transcripción), **prellena los 15 criterios con evidencia**,
verifica la **pauta de contrato**, calcula la nota con **reglas deterministas**, **deriva al auditor** los casos dudosos o de riesgo
y guarda todo con trazabilidad. Funciona en PC y celular.

## Pantallas
**Supervisor:** Asesores · Dashboard (fechas, supervisores, asesores y metas) · Auditoría de calidad (sube un audio, el bot evalúa los 15 criterios) ·
Contratos (validaciones de los asesores) · Reportes (Excel y PDF) · Base de datos (lo que aprendió el bot y carga de otra base) · Reglas.
**Asesor:** Subir contrato (audio + plantilla del cliente) · Mis contratos · Mi desempeño.

## Ejecutar en local
```
pip install -r requirements.txt           # una vez: openpyxl y reportlab (sin ellos los reportes Excel/PDF fallan)
python servidor.py        # http://127.0.0.1:8000
python -m unittest discover -s tests -v   # 46 pruebas
```
Para desarrollo: `pip install -r requirements-dev.txt`.
## Publicar con una URL desde GitHub
Ver **DESPLIEGUE.md** (GitHub + Render, `Dockerfile` y `render.yaml` incluidos). Usuarios: variable `AUDITORIA_USUARIOS`.

## Estructura
| Ruta | Qué hace |
|---|---|
| `auditoria/config.py` | 15 criterios, pilares, pesos, umbrales (único lugar a editar si cambia la ficha) |
| `auditoria/motor.py` | Motor de reglas (validado 600/600 contra el Excel) |
| `auditoria/extractor.py` | Propone cada criterio + evidencia + confianza, o REVISAR |
| `auditoria/pauta.py` | Compara la lectura del contrato con la pauta (cumple / parcial / no cumple) |
| `auditoria/servicio.py` | auditar → registrar → revisar → asesores, perfil, dashboard |
| `auditoria/auth.py` | Login por cookie firmada, roles admin/auditor |
| `auditoria/evaluacion.py` | Mide el extractor contra evaluaciones humanas (F1, Kappa, MAE, Recall de Deficiente) |
| `servidor.py` · `web/` | API + aplicación (app.js, app.css, worker de transcripción) |
| `datos/` | Excel de origen y base semilla `auditorias_seed.db` |

## Qué está validado y qué no
- ✅ Motor de reglas = Excel (600/600). Base, historial, login/roles, pauta (mecánica), asesores y perfil: 19 pruebas automáticas.
- ⚠️ **Sin validar con llamadas reales:** el extractor y la comparación con la pauta. Las conversaciones de ejemplo las escribió el equipo.
- ⚠️ La pauta incluida es un **ejemplo**: reemplazarla por la real (Pauta de contrato → Importar desde texto).
- ⚠️ La transcripción en el navegador (Whisper) se implementó pero **no pudo probarse con un audio real** en el entorno de desarrollo (sin internet).
- Registro en Inconcert y portabilidad vienen del CRM, no del audio: sin ese dato el bot deja REVISAR.

## Cómo aprende y analiza el bot
`auditoria/conocimiento.py` analiza la base y obtiene reglas explicables (qué criterios aplican con o sin venta, cuánto baja la nota cada incumplimiento,
con qué palabras justifican los auditores cada «NO»). `auditoria/ingesta.py` lee otra base aunque cambien nombres u orden de columnas, valida los valores y
recalcula la nota para contrastarla. La transcripción del audio se usa solo para analizar y **no se muestra**. Límite: otra base debe usar la misma ficha de 15 criterios.

## Roles y paneles
- **Administrador:** todos los equipos, Base y Google Sheets, aprendizaje del bot.
- **Supervisor de equipo:** Auditoría de calidad (nota 0–100) y Auditoría legal de **su** equipo, Dashboard y Reportes de su equipo.
- **Asesor:** solo Auditoría legal (sube la venta, el bot la valida) y su desempeño legal.
Usuarios y claves de supervisores: `python credenciales.py`. Google Sheets: `GOOGLE_SHEETS.md`.

## Reportes
Diario, semanal o mensual (Excel y PDF) con comparación frente al periodo anterior, metas con estado, hallazgos, scorecards, criterios y causas, auditoría legal, recomendaciones y metodología. Fechas reales dd/mm/aaaa.

## El bot aprende
Cada auditoría que el supervisor confirma o corrige entrena un clasificador por criterio (`auditoria/aprendizaje.py`); con 12 o más audios por criterio empieza a resolver solo lo que dejaba en duda. En la auditoría legal aprende el vocabulario de los clientes de las ventas aprobadas.

## Probar un audio real sin abrir la aplicación
`python probar_audio.py VENTA.mp3 --modo legal --plantilla plantilla.txt` o `--modo calidad` (requiere `pip install faster-whisper` y ffmpeg).
Si la grabación tiene al asesor y al cliente en canales separados, el bot sabe quién dijo cada cosa; si ambos canales son iguales (mono duplicado), estima quién habla por el contenido y **nunca aprueba la venta solo**: la deja observada para que el supervisor confirme.

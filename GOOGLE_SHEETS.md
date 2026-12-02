# Conectar el sistema con Google Sheets

El sistema guarda todo en su base y además **envía cada auditoría a tus hojas de Google automáticamente**. Se usan dos hojas, una por panel:

| Hoja (créala en tu carpeta de Drive) | Pestañas que el sistema crea y mantiene |
|---|---|
| **WIN – Auditoría de Calidad** | `Auditorías` (una fila por llamada, con los 15 criterios y la nota) · `Supervisores` · `Asesores` · `Criterios` |
| **WIN – Auditoría Legal** | `Ventas auditadas` (una fila por venta) · `Detalle de cláusulas` · `Resumen por asesor` |

No se envían datos personales del cliente (DNI, teléfono, correo, dirección) ni frases del audio.

## Paso a paso (15 minutos, una sola vez)
1. **Hoja de Calidad.** En tu carpeta de Drive: *Nuevo → Hojas de cálculo de Google* → nómbrala `WIN – Auditoría de Calidad`.
   Si quieres partir de la base actual: abre tu archivo, *Archivo → Guardar como hoja de cálculo de Google* y usa esa copia (un `.xlsx` subido a Drive no admite scripts).
2. En esa hoja: **Extensiones → Apps Script**. Borra lo que haya, pega el contenido de `google_apps_script/Code.gs` y guarda.
3. En Apps Script: **Configuración del proyecto (engranaje) → Propiedades de la secuencia de comandos → Agregar**: nombre `SECRETO`, valor = una clave larga que inventes (ejemplo: `mi-clave-muy-larga-2026`). Guárdala.
4. **Implementar → Nueva implementación → Tipo: Aplicación web** · Ejecutar como: **Yo** · Quién tiene acceso: **Cualquier persona** → Implementar → autoriza los permisos → **copia la URL** (termina en `/exec`).
5. Repite 1–4 con una segunda hoja llamada `WIN – Auditoría Legal` (usa el mismo `Code.gs` y el mismo `SECRETO`).
6. En **Render → tu servicio → Environment** agrega:
   - `SHEETS_CALIDAD_URL` = URL de la hoja de Calidad
   - `SHEETS_LEGAL_URL` = URL de la hoja Legal
   - `SHEETS_SECRETO` = el mismo secreto del paso 3
7. Entra al sistema como administrador → **Base y Google Sheets** → pulsa **Enviar toda la base a Google Sheets** (carga el histórico) y luego **Sincronizar ahora**.

Desde ahí es automático: cada auditoría confirmada y cada venta validada se envía en menos de un minuto; los resúmenes (`Supervisores`, `Asesores`, `Criterios`, `Resumen por asesor`) se refrescan cada 10 minutos. Si Google no responde, el sistema reintenta solo y no pierde nada.

## Traer datos desde la hoja
Si alguien agrega filas a la pestaña `Auditorías` (con las mismas columnas), el botón **Traer filas nuevas desde Google Sheets** las incorpora a la base (las que ya existen se omiten).

## Si algo falla
- *Secreto incorrecto*: el `SECRETO` de Apps Script y `SHEETS_SECRETO` de Render deben ser idénticos.
- Si cambias el script, vuelve a **Implementar → Administrar implementaciones → Editar → Nueva versión**.
- El estado y el último error se ven en **Base y Google Sheets**.

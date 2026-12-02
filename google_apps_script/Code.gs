/**
 * Puente entre el sistema de auditoría y Google Sheets.
 * Pegar este código en cada hoja (Extensiones → Apps Script), definir la propiedad de script SECRETO
 * e implementar como «Aplicación web» (ejecutar como: yo · acceso: cualquier persona). Ver GOOGLE_SHEETS.md.
 */
function salida(o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }
function secreto() { return PropertiesService.getScriptProperties().getProperty('SECRETO'); }

function hoja(nombre, enc) {
  var ss = SpreadsheetApp.getActiveSpreadsheet(), sh = ss.getSheetByName(nombre);
  if (!sh) sh = ss.insertSheet(nombre);
  if (sh.getLastRow() === 0 && enc) {
    sh.getRange(1, 1, 1, enc.length).setValues([enc]).setFontWeight('bold').setBackground('#F08012').setFontColor('#FFFFFF');
    sh.setFrozenRows(1);
  }
  return sh;
}
function valor(v) {                       // «2026-07-15» -> fecha real de la hoja
  if (typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v)) { var p = v.split('-'); return new Date(+p[0], +p[1] - 1, +p[2]); }
  return v;
}
function formatoFechas(sh, enc) {
  enc.forEach(function (h, i) { if (/fecha/i.test(h) && sh.getLastRow() > 1) sh.getRange(2, i + 1, sh.getLastRow() - 1, 1).setNumberFormat('dd/mm/yyyy'); });
}
function upsertMuchos(p) {
  var sh = hoja(p.hoja, p.encabezados), last = sh.getLastRow(), idx = {};
  sh.getRange(2, 1, Math.max(sh.getMaxRows() - 1, 1), 1).setNumberFormat('@');            // la clave siempre como texto
  if (last > 1) sh.getRange(2, 1, last - 1, 1).getValues().forEach(function (r, i) { idx[String(r[0])] = i + 2; });
  var nuevas = [];
  p.filas.forEach(function (f) {
    var fila = f.map(valor), k = String(f[0]);
    if (idx[k]) sh.getRange(idx[k], 1, 1, fila.length).setValues([fila]); else nuevas.push(fila);
  });
  if (nuevas.length) sh.getRange(sh.getLastRow() + 1, 1, nuevas.length, nuevas[0].length).setValues(nuevas);
  formatoFechas(sh, p.encabezados);
}
function reemplazar(p) {
  var sh = hoja(p.hoja, p.encabezados); sh.clearContents();
  sh.getRange(1, 1, 1, p.encabezados.length).setValues([p.encabezados]).setFontWeight('bold').setBackground('#F08012').setFontColor('#FFFFFF');
  if (p.filas.length) sh.getRange(2, 1, p.filas.length, p.encabezados.length).setValues(p.filas.map(function (f) { return f.map(valor); }));
  sh.setFrozenRows(1); formatoFechas(sh, p.encabezados);
}
function doPost(e) {
  try {
    var p = JSON.parse(e.postData.contents);
    if (!secreto() || p.secreto !== secreto()) return salida({ ok: false, error: 'Secreto incorrecto' });
    if (p.accion === 'upsert_muchos') upsertMuchos(p); else if (p.accion === 'reemplazar') reemplazar(p); else return salida({ ok: false, error: 'Acción desconocida' });
    return salida({ ok: true });
  } catch (err) { return salida({ ok: false, error: String(err) }); }
}
function doGet(e) {
  try {
    if (!secreto() || e.parameter.secreto !== secreto()) return salida({ ok: false, error: 'Secreto incorrecto' });
    var sh = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(e.parameter.hoja);
    if (!sh || sh.getLastRow() < 1) return salida({ ok: true, encabezados: [], filas: [] });
    var tz = SpreadsheetApp.getActiveSpreadsheet().getSpreadsheetTimeZone(), v = sh.getDataRange().getValues().map(function (f) {
      return f.map(function (c) { return c instanceof Date ? Utilities.formatDate(c, tz, 'yyyy-MM-dd') : c; });
    });
    return salida({ ok: true, encabezados: v[0], filas: v.slice(1) });
  } catch (err) { return salida({ ok: false, error: String(err) }); }
}

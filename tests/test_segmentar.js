/* Pruebas de segmentar() con audio sintético (tono = voz, ceros o ruido bajo = silencio).
   Ejecutar:  node --test tests/test_segmentar.js   (también las corre test_sistema.py si node está instalado) */
"use strict";
const test = require("node:test"), assert = require("node:assert/strict"), path = require("node:path");
const { segmentar } = require(path.join(__dirname, "..", "web", "transcripcion.js"));
const SR = 16000;
const tono = (s, amp = 0.3) => Array.from({ length: Math.round(s * SR) }, (_, i) => amp * Math.sin(2 * Math.PI * 220 * i / SR));
const silencio = s => new Array(Math.round(s * SR)).fill(0);
let semilla = 7; const azar = () => (semilla = (semilla * 16807) % 2147483647) / 2147483647 - 0.5;
const ruido = (s, amp = 0.002) => Array.from({ length: Math.round(s * SR) }, () => amp * azar());   // ~ −60 dBFS
const audio = (...partes) => Float32Array.from(partes.flat());
const cerca = (a, b, tol = 0.05) => assert.ok(Math.abs(a - b) <= tol, `${a} ≉ ${b}`);

test("separa la voz con margen de 0,25 s y salta los silencios largos", () => {
  const v = segmentar(audio(silencio(2), tono(3), silencio(10), tono(5), silencio(3)), SR);
  assert.equal(v.length, 2);
  cerca(v[0].ini, 1.75); cerca(v[0].fin, 5.25); cerca(v[1].ini, 14.75); cerca(v[1].fin, 20.25);
});

test("une huecos cortos y agrupa tramos separados por 4 s o menos", () => {
  const v = segmentar(audio(silencio(1), tono(2), silencio(0.5), tono(2), silencio(3), tono(2), silencio(2)), SR);
  assert.equal(v.length, 1); cerca(v[0].ini, 0.75); cerca(v[0].fin, 10.75);
});

test("ninguna ventana pasa de 28 s y no se pisan", () => {
  const partes = []; for (let i = 0; i < 12; i++) partes.push(tono(4), silencio(1.5));
  const v = segmentar(audio(silencio(1), ...partes), SR);
  assert.ok(v.length >= 3);
  for (const x of v) assert.ok(x.fin - x.ini <= 28 + 1e-9 && x.fin > x.ini);
  for (let i = 1; i < v.length; i++) assert.ok(v[i].ini >= v[i - 1].fin);
});

test("con ruido de fondo detecta la voz igual", () => {
  const v = segmentar(audio(ruido(4), tono(3), ruido(8), tono(2), ruido(4)), SR);
  assert.equal(v.length, 2); cerca(v[0].ini, 3.75); cerca(v[1].fin, 17.25);
});

test("sin voz detectable pero con sonido fuerte: ventanas fijas de 28 s", () => {
  const v = segmentar(audio(tono(70)), SR);
  assert.deepEqual(v.map(x => [x.ini, x.fin]), [[0, 28], [28, 56], [56, 70]]);
});

test("silencio total o muy bajo: ninguna ventana", () => {
  assert.deepEqual(segmentar(audio(silencio(30)), SR), []);
  assert.deepEqual(segmentar(audio(ruido(30, 0.001)), SR), []);
  assert.deepEqual(segmentar(new Float32Array(0), SR), []);
});

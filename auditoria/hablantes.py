"""Atribución de hablantes por CONTENIDO cuando el audio no trae canales separados (asesor y clienta en el mismo canal).
Cada línea (segmento de voz) se clasifica como ASESOR o CLIENTE con pistas del guion y de la conversación; es una estimación,
por eso el sistema la marca y baja la confianza: con grabaciones de doble canal (asesor/cliente separados) no hace falta."""
import re
from . import contrato, extractor

_ADV = re.compile(r"(me indica|me confirma|me brinda|me podria|su nombre|su dni|su documento|su correo|su numero|su direccion|le agradec|le informo|le habla|me comunico|le voy a|vamos a|procedo|registr|titular|esta de acuerdo|le parece|"
                  r"buenas tardes,? le|contrata con|el plan|el precio|la tarifa|fecha de facturacion|derechos arco|politica de privacidad|comunicaciones comerciales|declara|autoriza|acepta usted|le ofrezco|le recomiendo|le puedo|gracias por|que tenga)")
_CLI = re.compile(r"^\W*(si|no|claro|correcto|ok|okay|ya|aja|aha|mmm|buenas|hola|bueno|acepto|exacto|asi es|mi nombre|me llamo|vivo|mi dni|mi documento|mi correo|mi numero|mi telefono|mi celular|es el|naci|soy|nacido|nacida|gracias)\b")
_DIG = re.compile(r"\b(cero|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|\d+)\b")
_REFS = None


def _refs():
    global _REFS
    if _REFS is None:
        _REFS = [contrato._toks(contrato._prep(c["texto_referencia"].replace("{mbps}", "750").replace("{asegurada}", "525"))) for c in contrato.CLAUSULAS if c["tipo"] in ("lectura", "resp_si", "resp_acepto", "resp_libre")]
    return _REFS


def tiene_etiquetas(texto):
    return bool(re.search(r"^\s*(ASESOR|ASESORA|AGENTE|CLIENTE)\s*:", texto or "", re.I | re.M))


def puntuar(linea):
    n = contrato._prep(linea); toks = contrato._toks(n); palabras = len(n.split()); adv = cli = 0
    if len(toks) >= 4 and max((len(toks & r) / len(toks) for r in _refs()), default=0) >= .6: adv += 3     # lo que dice coincide con el guion del contrato
    if _ADV.search(n): adv += 2
    if "?" in linea or "¿" in linea: adv += 1
    if palabras >= 20: adv += 1
    if palabras <= 7: cli += 1
    if _CLI.match(n): cli += 2
    if palabras and len(_DIG.findall(n)) / palabras >= .5: cli += 2
    if re.search(r"arroba|gmail|hotmail|outlook|punto com", n): cli += 2
    return adv, cli


def etiquetar(texto):
    """Devuelve (texto con «ASESOR:/CLIENTE:», atribuido_por_contenido). Si ya trae etiquetas no hace nada."""
    if tiene_etiquetas(texto):
        return texto, False
    out, prev = [], None
    lineas = [x.strip() for x in (texto or "").splitlines() if x.strip()]
    if len(lineas) == 1:                      # un solo párrafo: se separa en oraciones
        lineas = [x.strip() for x in re.split(r"(?<=[.!?])\s+", lineas[0]) if x.strip()]
    for l in lineas:
        a, c = puntuar(l); rol = "ASESOR" if a > c else "CLIENTE" if c > a else ("CLIENTE" if prev == "ASESOR" else "ASESOR"); prev = rol
        if out and out[-1][0] == rol: out[-1][1] += " " + l
        else: out.append([rol, l])
    return "\n".join(f"{r}: {t}" for r, t in out), True

"""Traducciones: que no falte ningún texto en inglés ni en portugués y que los {0}, {1}... coincidan.

También sirve para ver qué falta traducir:
    python tests/test_idiomas.py en      -> lista (JSON) de los textos sin traducir al inglés
"""
import ast
import json
import os
import re
import sys
from html.parser import HTMLParser

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

from openstd import i18n  # noqa: E402

PAQUETE = os.path.join(RAIZ, "openstd")
PANEL = os.path.join(PAQUETE, "web", "panel.html")
LETRAS = re.compile(r"[a-záéíóúñ]{2,}", re.I)


def textos_python() -> set[str]:
    r = set()
    for base, _, archivos in os.walk(PAQUETE):
        if "idiomas" in base:
            continue
        for a in archivos:
            if not a.endswith(".py"):
                continue
            arbol = ast.parse(open(os.path.join(base, a), encoding="utf-8").read())
            for n in ast.walk(arbol):
                if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Name)):
                    continue
                lit = [x.value for x in n.args if isinstance(x, ast.Constant) and isinstance(x.value, str)]
                if n.func.id in ("t", "N_") and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
                    r.add(n.args[0].value)
                elif n.func.id == "plural" and lit:
                    r.add(lit[0])
                    r.add(lit[1] if len(lit) > 1 else lit[0] + "s")
    return r


class _Textos(HTMLParser):
    def __init__(self):
        super().__init__()
        self.textos, self._saltear = set(), 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._saltear += 1
        for k, v in attrs:
            if k in ("placeholder", "title") and v and LETRAS.search(v):
                self.textos.add(v)

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._saltear -= 1

    def handle_data(self, data):
        s = " ".join(data.split())
        if not self._saltear and s and LETRAS.search(s) and "{{" not in s:
            self.textos.add(s)


def textos_panel() -> set[str]:
    html = open(PANEL, encoding="utf-8").read()
    p = _Textos()
    p.feed(html)
    js = {json.loads('"' + m + '"') for m in re.findall(r'\bT\("((?:[^"\\]|\\.)*)"', html)}
    return p.textos | js


def todos() -> set[str]:
    return textos_python() | textos_panel()


def marcas(s: str) -> set[str]:
    return set(re.findall(r"\{\d+\}", s))


def test_se_encuentran_textos():
    py, panel = textos_python(), textos_panel()
    assert "Conserva el {0} % de su capacidad original" in py and "pantallazo azul" in py
    assert "Diagnóstico" in panel and "Activar" in panel


def test_no_falta_ninguna_traduccion():
    textos = todos()
    for idioma in ("en", "pt"):
        cat = i18n.catalogo(idioma)
        faltan = sorted(textos - set(cat))
        assert not faltan, f"{idioma}: faltan {len(faltan)} traducciones, por ejemplo: {faltan[:5]}"


def test_marcas_y_textos_vacios():
    for idioma in ("en", "pt"):
        for es, otro in i18n.catalogo(idioma).items():
            assert otro.strip(), f"{idioma}: traducción vacía para {es!r}"
            assert marcas(otro) <= marcas(es), f"{idioma}: {otro!r} tiene marcas que no están en {es!r}"


def test_traduce_y_vuelve():
    try:
        i18n.poner("en")
        assert i18n.t("Batería") != "Batería"
        assert i18n.t("Conserva el {0} % de su capacidad original", 86).count("86") == 1
        assert i18n.t("un texto que no existe {0}", 1) == "un texto que no existe 1"
        i18n.poner("pt")
        assert i18n.t("Batería") != "Batería"
    finally:
        i18n.poner("es")
    assert i18n.t("Batería") == "Batería"


def test_reporte_y_correo_en_otro_idioma(tmp_path):
    import pypdf

    from openstd import reporte
    from openstd.diagnostico import armar_correo
    from openstd.resultado import FALLA, PASA, Resultado
    from tests.conftest import equipo_ejemplo
    res = [Resultado("CPU", "Procesador", PASA, "sin errores"), Resultado("RAM", "Memoria RAM", FALLA, "errores")]
    try:
        for idioma, palabra in (("en", "PASS"), ("pt", "PASSOU")):
            i18n.poner(idioma)
            ruta = tmp_path / f"r_{idioma}.pdf"
            reporte.generar(str(ruta), {"orden": "1"}, res, equipo_ejemplo())
            texto = "\n".join(pag.extract_text() for pag in pypdf.PdfReader(str(ruta)).pages)
            assert palabra in texto and "Reporte de diagnóstico" not in texto, idioma
            reg = {"orden": "1", "equipo": "X", "inicio": 0, "veredicto": "CON FALLAS", "resultados": [r.a_dict() for r in res]}
            asunto, cuerpo = armar_correo(reg)
            assert "CON FALLAS" not in asunto and "Qué hacer" not in cuerpo, idioma
    finally:
        i18n.poner("es")


def test_config_idioma(tmp_path):
    from openstd.config import Config
    c = Config(str(tmp_path))
    assert c.get("idioma") == "auto"
    assert c.guardar({"idioma": "pt"}) == [] and c.get("idioma") == "pt"
    assert c.guardar({"idioma": "fr"}) != []
    assert i18n.poner("auto") in i18n.IDIOMAS
    i18n.poner("es")


if __name__ == "__main__":
    cat = i18n.catalogo(sys.argv[1])
    print(json.dumps(sorted(todos() - set(cat)), ensure_ascii=False, indent=0))

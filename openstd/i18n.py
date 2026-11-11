"""Idiomas: español (el del código), inglés y portugués.

Cada texto visible se escribe en español dentro de t(): t("Conserva el {0} % de su capacidad", valor).
El español es la llave: en inglés y portugués se busca en openstd/idiomas/en.py y pt.py, y si falta una
traducción se muestra el español (nunca se rompe). tests/test_idiomas.py verifica que no falte ninguna.

El idioma es uno para todo el programa (el panel, las pruebas, el PDF y los correos): sale de la configuración
("idioma": auto, es, en, pt). "auto" usa el idioma del sistema operativo.
"""
from __future__ import annotations

import importlib
import locale
import os

IDIOMAS = {"es": "Español", "en": "English", "pt": "Português"}
# Los procesos de prueba (CPU, RAM, GPU) son procesos aparte: heredan el idioma por esta variable de entorno
_actual = os.environ.get("OPENSTD_IDIOMA") if os.environ.get("OPENSTD_IDIOMA") in IDIOMAS else "es"
_catalogos: dict[str, dict[str, str]] = {}


def detectar() -> str:
    """El idioma del sistema operativo, si es uno de los que hay; si no, español."""
    candidatos = [os.environ.get(v, "") for v in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE")]
    try:
        candidatos.append(locale.getlocale()[0] or "")
    except ValueError:
        pass
    try:                                                    # Windows: el idioma de la interfaz del usuario
        import ctypes
        lcid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        candidatos.append(locale.windows_locale.get(lcid, ""))
    except (AttributeError, OSError):
        pass
    for c in candidatos:
        c = c.lower()
        for cod in ("pt", "en", "es"):
            if c.startswith(cod) or c.startswith({"pt": "portuguese", "en": "english", "es": "spanish"}[cod]):
                return cod
    return "es"


def poner(idioma: str) -> str:
    """Cambia el idioma de todo el programa. Acepta "auto". Devuelve el código que quedó."""
    global _actual
    idioma = detectar() if idioma in ("", "auto", None) else idioma
    _actual = idioma if idioma in IDIOMAS else "es"
    os.environ["OPENSTD_IDIOMA"] = _actual
    return _actual


def actual() -> str:
    return _actual


def catalogo(idioma: str) -> dict[str, str]:
    if idioma == "es":
        return {}
    if idioma not in _catalogos:
        try:
            _catalogos[idioma] = dict(importlib.import_module(f".idiomas.{idioma}", __package__).TEXTOS)
        except (ImportError, AttributeError):
            _catalogos[idioma] = {}
    return _catalogos[idioma]


def N_(texto: str) -> str:
    """Marca un texto para traducir sin traducirlo todavía (constantes del módulo): se traduce con t() al usarlo."""
    return texto


def t(texto: str, *args, idioma: str | None = None) -> str:
    """Traduce `texto` (en español) al idioma actual y le pone los valores {0}, {1}..."""
    trad = catalogo(idioma or _actual).get(texto, texto)
    if args:
        try:
            return trad.format(*args)
        except (IndexError, KeyError, ValueError):
            return texto.format(*args)
    return trad


def formato_fecha() -> str:
    return "%m/%d/%Y %H:%M" if _actual == "en" else "%d/%m/%Y %H:%M"


def decimal(texto: str) -> str:
    """El inglés usa punto decimal; el español y el portugués, coma."""
    return texto if _actual == "en" else texto.replace(".", ",")

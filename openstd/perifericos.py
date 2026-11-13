"""Chequeos de pantalla, audio, micrófono, cámara, teclado y touchpad (versión Pro).

Se hacen en el navegador del panel (pantalla completa de colores, tonos por cada parlante, medidor del micrófono,
imagen de la cámara, teclado en pantalla, zona para el touchpad) y el técnico marca si funciona o no.
El panel manda lo que marcó junto con "Empezar" y acá se convierte en Resultado para el reporte:
- PASA: el técnico comprobó que funciona.
- FALLA: el técnico marcó que no funciona.
"""
from __future__ import annotations

from .i18n import N_, t
from .resultado import FALLA, PASA, Resultado

PERIFERICOS = [
    ("pantalla", N_("Pantalla")),
    ("audio", N_("Parlantes")),
    ("microfono", N_("Micrófono")),
    ("camara", N_("Cámara")),
    ("teclado", N_("Teclado")),
    ("touchpad", N_("Touchpad / mouse")),
]
TITULOS = dict(PERIFERICOS)

ACCIONES = {
    "pantalla": N_("Pantalla: si hay píxeles muertos, líneas o manchas, revisar el cable flex y la conexión del panel; si sigue igual, "
                   "reemplazar el panel."),
    "audio": N_("Parlantes: revisar el volumen y el dispositivo de salida en Windows, reinstalar el driver de audio y revisar el "
                "conector de los parlantes."),
    "microfono": N_("Micrófono: revisar que no esté bloqueado en Configuración > Privacidad > Micrófono, que sea el dispositivo de "
                    "entrada predeterminado y el driver de audio."),
    "camara": N_("Cámara: revisar la tapa o la tecla de privacidad de la cámara, el permiso en Configuración > Privacidad > Cámara y "
                 "el driver; si no aparece en el Administrador de dispositivos, revisar el cable."),
    "teclado": N_("Teclado: limpiar las teclas que no responden y revisar el flex del teclado; si siguen sin andar, reemplazar el teclado."),
    "touchpad": N_("Touchpad: revisar que no esté desactivado con la tecla Fn o en Configuración, reinstalar el driver del touchpad y "
                   "revisar el flex."),
}


def _texto(x, largo: int) -> str:
    return " ".join(str(x or "").split())[:largo]


def resultados(datos) -> list[Resultado]:
    """datos: {"pantalla": {"ok": true, "nota": "...", "detalle": ["1920×1080", ...]}, ...}. Ignora lo que no conoce."""
    if not isinstance(datos, dict):
        return []
    r = []
    for clave, _ in PERIFERICOS:
        d = datos.get(clave)
        if not isinstance(d, dict) or not isinstance(d.get("ok"), bool):
            continue
        res = Resultado("PER_" + clave.upper(), t(TITULOS[clave]))
        detalle = d.get("detalle") if isinstance(d.get("detalle"), list) else []
        res.lineas += [x for x in (_texto(x, 200) for x in detalle[:8]) if x]
        nota = _texto(d.get("nota"), 200)
        if d["ok"]:
            res.poner(PASA, t("El técnico comprobó que funciona"))
            if nota:
                res.lineas.append(t("Observación: {0}", nota))
        else:
            res.poner(FALLA, nota or t("El técnico marcó que no funciona"))
            res.acciones.append(t(ACCIONES[clave]))
        r.append(res)
    return r

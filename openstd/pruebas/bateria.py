"""Salud de la batería: capacidad actual contra la de fábrica, y ciclos de carga."""
from __future__ import annotations

from .. import i18n
from ..i18n import t
from ..resultado import FALLA, NO_EVALUADO, PASA, Resultado
from . import Contexto


def _cap(valor: int, unidad: str) -> str:
    if unidad in ("µWh", "µAh"):
        return i18n.decimal(f"{valor / 1e6:.1f} {unidad[1:]}")
    if unidad == "mWh":
        return i18n.decimal(f"{valor / 1000:.1f} Wh")
    return f"{valor} {unidad}"


def evaluar(b: dict, indice: int, alerta: float, falla: float) -> Resultado:
    r = Resultado(f"BATERIA_{indice}", t("Batería") + (f" {indice + 1}" if indice else ""))
    desc = " ".join(x for x in (b.get("fabricante"), b.get("modelo"), b.get("quimica")) if x)
    if desc:
        r.lineas.append(t("Batería: ") + desc)
    diseno, actual = b.get("diseno") or 0, b.get("actual") or 0
    salud = None
    if diseno > 0 and actual > 0:
        salud = 100.0 * actual / diseno
        r.lineas.append(t("Capacidad actual: {0} de {1} de fábrica = salud {2} %",
                          _cap(actual, b.get('unidad', '')), _cap(diseno, b.get('unidad', '')), format(min(salud, 100), '.0f')))
    else:
        r.lineas.append(t("La batería no informa su capacidad de fábrica"))
    if b.get("ciclos"):
        r.lineas.append(t("Ciclos de carga: {0}", b['ciclos']))
    if b.get("estado") or b.get("carga") is not None:
        r.lineas.append(f"Estado: {b.get('estado') or '-'}" + (t(" · carga actual {0} %", b['carga']) if b.get("carga") is not None else ""))
    if salud is None:
        return r.poner(NO_EVALUADO, t("No se pudo calcular la salud"))
    if salud < falla:
        r.poner(FALLA, t("Conserva solo el {0} % de su capacidad original", format(salud, '.0f')))
        r.acciones.append(t("Reemplazar la batería"))
    else:
        r.poner(PASA, t("Conserva el {0} % de su capacidad original", format(min(salud, 100), '.0f')))
        if salud < alerta:
            r.advertencias.append(t("Desgaste notable ({0} % de la capacidad original): la autonomía va a ser menor", format(salud, '.0f')))
    return r


def ejecutar(ctx: Contexto) -> list[Resultado]:
    ctx.progreso.set_fase(t("Batería: leyendo el estado..."))
    bats = ctx.plat.baterias()
    if not bats and (ctx.equipo.get("baterias") or 0) > 0:
        return [Resultado("BATERIA_0", t("Batería"), NO_EVALUADO, t("El sistema detecta una batería pero no informa su capacidad"))]
    return [evaluar(b, i, ctx.config.get("bateria_alerta"), ctx.config.get("bateria_falla")) for i, b in enumerate(bats)]

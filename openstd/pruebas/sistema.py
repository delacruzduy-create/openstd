"""Chequeo del sistema operativo: lo que hace que "la PC falla" aunque las pruebas de hardware den bien.

Mira los registros desde la fecha de referencia (por defecto, los últimos N días):
  - pantallazos azules (Windows) o cuelgues del kernel (Linux);
  - apagados sin cerrar el sistema (cortes de luz, fuente, temperatura, botón);
  - errores de hardware informados por el procesador (WHEA / MCE / EDAC / PCIe);
  - errores de disco y del sistema de archivos;
  - cuelgues del driver de video;
  - dispositivos con el driver con error, falta de memoria y espacio libre.

Fecha de referencia: después de arreglar algo (cambiar la RAM, reinstalar un driver), con "Contar desde hoy"
los errores viejos quedan como historial y ya no dan FALLA.
"""
from __future__ import annotations

import time

from .. import i18n
from ..i18n import N_, t
from ..resultado import FALLA, NO_EVALUADO, PASA, Resultado
from ..util import plural, tam
from . import Contexto

DIA = 86400

# Códigos de pantallazo azul más comunes: (nombre, causa probable)
BUGCHECKS = {
    0x0A: ("IRQL_NOT_LESS_OR_EQUAL", N_("un driver")), 0x19: ("BAD_POOL_HEADER", N_("un driver o la RAM")),
    0x1A: ("MEMORY_MANAGEMENT", N_("la RAM o un driver")), 0x1E: ("KMODE_EXCEPTION_NOT_HANDLED", N_("un driver")),
    0x24: ("NTFS_FILE_SYSTEM", N_("el disco")), 0x3B: ("SYSTEM_SERVICE_EXCEPTION", N_("un driver")),
    0x4E: ("PFN_LIST_CORRUPT", N_("la RAM")), 0x50: ("PAGE_FAULT_IN_NONPAGED_AREA", N_("la RAM o un driver")),
    0x7A: ("KERNEL_DATA_INPAGE_ERROR", N_("el disco o su cable")), 0x77: ("KERNEL_STACK_INPAGE_ERROR", N_("el disco")),
    0x7E: ("SYSTEM_THREAD_EXCEPTION_NOT_HANDLED", N_("un driver")), 0x7F: ("UNEXPECTED_KERNEL_MODE_TRAP", N_("el hardware o un driver")),
    0x9F: ("DRIVER_POWER_STATE_FAILURE", N_("un driver (suspensión o energía)")), 0xA0: ("INTERNAL_POWER_ERROR", N_("la administración de energía")),
    0xC2: ("BAD_POOL_CALLER", N_("un driver")), 0xD1: ("DRIVER_IRQL_NOT_LESS_OR_EQUAL", N_("un driver (muchas veces el de red o Wi-Fi)")),
    0xEF: ("CRITICAL_PROCESS_DIED", N_("archivos de Windows dañados o el disco")), 0xF4: ("CRITICAL_OBJECT_TERMINATION", N_("el disco")),
    0xFC: ("ATTEMPTED_EXECUTE_OF_NOEXECUTE_MEMORY", N_("un driver o la RAM")), 0x101: ("CLOCK_WATCHDOG_TIMEOUT", N_("el procesador o el BIOS")),
    0x109: ("CRITICAL_STRUCTURE_CORRUPTION", N_("la RAM o un driver")), 0x116: ("VIDEO_TDR_FAILURE", N_("la placa de video o su driver")),
    0x117: ("VIDEO_TDR_TIMEOUT_DETECTED", N_("la placa de video o su driver")), 0x119: ("VIDEO_SCHEDULER_INTERNAL_ERROR", N_("el driver de video")),
    0x124: ("WHEA_UNCORRECTABLE_ERROR", N_("el hardware: procesador, RAM, fuente o temperatura")),
    0x133: ("DPC_WATCHDOG_VIOLATION", N_("un driver o el firmware del SSD")), 0x139: ("KERNEL_SECURITY_CHECK_FAILURE", N_("un driver o la RAM")),
    0x13A: ("KERNEL_MODE_HEAP_CORRUPTION", N_("un driver")), 0x154: ("UNEXPECTED_STORE_EXCEPTION", N_("el disco")),
    0x1A8: ("SYSTEM_SCAN_AT_RAISED_IRQL_CAUGHT_IMPROPER_DRIVER_UNLOAD", N_("un driver")),
}


def _fecha(momento: float) -> str:
    return time.strftime(i18n.formato_fecha(), time.localtime(momento))


def evaluar(ev: dict, volumenes: list[dict], desde: float, motivo_ref: str = "", ahora: float | None = None) -> Resultado:
    """Evalúa los eventos ya normalizados (ver plataforma/base.py). Función pura: no lee nada del sistema."""
    r = Resultado("SISTEMA", t("Sistema operativo"))
    ahora = ahora or time.time()
    dias = max(1, round((ahora - desde) / DIA))
    if not ev.get("disponible"):
        r.lineas.append(ev.get("motivo") or t("No se pudieron leer los registros del sistema"))
        _espacio(r, volumenes)
        return r.poner(NO_EVALUADO, ev.get("motivo") or t("No se pudieron leer los registros del sistema"))
    r.lineas.append(t("Período revisado: desde el {0} ({1})", _fecha(desde), plural(dias, 'día'))
                    + (t(" · contando desde: {0}", motivo_ref) if motivo_ref else "") + (t(" · fuente: {0}", ev['fuente']) if ev.get("fuente") else ""))
    fallas = []

    pant = ev.get("pantallazos") or []
    r.lineas.append(t("Pantallazos azules / cuelgues del sistema: {0}", len(pant)))
    if pant:
        causas = {}
        for x in pant:
            nombre, causa = BUGCHECKS.get(x.get("codigo"), (None, None))
            clave = f"0x{x['codigo']:X} {nombre}" if nombre else (f"0x{x['codigo']:X}" if x.get("codigo") else x.get("texto") or "cuelgue")
            causas.setdefault(clave, [0, causa, 0])
            causas[clave][0] += 1
            causas[clave][2] = max(causas[clave][2], x.get("t") or 0)
        for clave, (n, causa, ult) in sorted(causas.items(), key=lambda kv: -kv[1][0]):
            r.lineas.append(t("  {0}: {1} (último {2})",
                              clave, plural(n, 'vez', 'veces'), _fecha(ult)) + (t(" · causa probable: {0}", t(causa)) if causa else ""))
        fallas.append(t("{0} o cuelgues del sistema", plural(len(pant), 'pantallazo azul', 'pantallazos azules')))
        r.acciones.append(t("Pantallazos: actualizar o reinstalar el driver indicado, probar la RAM y el disco; "
                          "cuando esté resuelto, tocar 'Contar desde hoy'"))

    apag = ev.get("apagados") or []
    r.lineas.append(t("Apagados sin cerrar el sistema: {0}", len(apag)))
    if len(apag) >= 3:
        fallas.append(t("{0} apagados inesperados (fuente, temperatura, corte de luz o botón)", len(apag)))
        r.acciones.append(t("Apagados repetidos: revisar la fuente, la temperatura y la instalación eléctrica"))
    elif apag:
        r.advertencias.append(t("{0}: puede ser un corte de luz o que lo apagaron con el botón; si se repite, revisar fuente y temperatura",
                                plural(len(apag), 'apagado inesperado', 'apagados inesperados')))

    hw = ev.get("hardware") or []
    graves = [x for x in hw if x.get("grave")]
    r.lineas.append(t("Errores de hardware informados por el procesador: {0}", len(hw)) + (t(" ({0} graves)", len(graves)) if graves else ""))
    r.lineas += ["  " + x["texto"] for x in graves[:3]]
    if graves:
        fallas.append(t("{0} de hardware (procesador, RAM, placa o fuente)", plural(len(graves), 'error grave', 'errores graves')))
        r.acciones.append(t("Errores de hardware: probar RAM y procesador, sacar overclock/XMP y revisar la fuente"))
    elif hw:
        r.advertencias.append(t("{0} de hardware: el equipo los pudo corregir, pero si aumentan hay un componente fallando",
                                plural(len(hw), 'error corregido', 'errores corregidos')))

    disco = ev.get("disco") or []
    dgraves = [x for x in disco if x.get("grave")]
    r.lineas.append(t("Errores de disco y del sistema de archivos: {0}", len(disco)) + (t(" ({0} graves)", len(dgraves)) if dgraves else ""))
    r.lineas += ["  " + x["texto"] for x in (dgraves or disco)[:3]]
    if dgraves:
        fallas.append(t("{0} de lectura del disco", plural(len(dgraves), 'error grave', 'errores graves')))
        r.acciones.append(t("Errores de disco: hacer copia de los datos y revisar el disco y su cable"))
    elif len(disco) >= 5:
        r.advertencias.append(t("{0} errores leves de disco (reintentos o reinicios del controlador): revisar cable y disco", len(disco)))
    elif disco:
        r.advertencias.append(t("{0} de disco", plural(len(disco), 'error leve', 'errores leves')))

    video = ev.get("video") or []
    r.lineas.append(t("Cuelgues del driver de video: {0}", len(video)))
    if video:
        r.advertencias.append(t("El driver de video se colgó {0}: probar la placa de video y reinstalar su driver", plural(len(video), 'vez', 'veces')))

    mem = ev.get("memoria") or []
    if mem:
        r.advertencias.append(t("El sistema se quedó sin memoria {0}: poca RAM para el uso que se le da", plural(len(mem), 'vez', 'veces')))

    drv = ev.get("drivers") or []
    if drv:
        r.lineas.append(t("Dispositivos con el driver con error: {0}", len(drv)))
        r.lineas += [t("  {0} (código {1})", d['nombre'], d.get('codigo')) for d in drv[:6]]
        r.advertencias.append(t("{0} sin driver o con el driver con error", plural(len(drv), 'dispositivo', 'dispositivos')))
        r.acciones.append(t("Instalar los drivers que faltan (del fabricante o de Windows Update)"))

    _espacio(r, volumenes)
    if fallas:
        r.poner(FALLA, "; ".join(fallas))
    else:
        r.poner(PASA, t("Sin pantallazos, apagados repetidos ni errores graves en {0}", plural(dias, 'día')))
    return r


def _espacio(r: Resultado, volumenes: list[dict]) -> None:
    for v in volumenes or []:
        if not v.get("total"):
            continue
        pct = 100 * v["libre"] / v["total"]
        r.lineas.append(t("Espacio libre en {0}: {1} de {2} ({3} %)", v['nombre'], tam(v['libre']), tam(v['total']), format(pct, '.0f')))
        if v.get("sistema") and (pct < 10 or v["libre"] < 10e9):
            r.advertencias.append(t("Queda poco espacio en {0} ({1} %): el sistema se pone lento y puede fallar al actualizarse",
                                    v['nombre'], format(pct, '.0f')))
            r.acciones.append(t("Liberar espacio en {0}", v['nombre']))


def ejecutar(ctx: Contexto) -> Resultado:
    ctx.progreso.set_fase(t("Sistema: leyendo los registros de errores..."))
    ref = ctx.config.referencia(ctx.plat.clave_equipo(ctx.equipo)) or {}
    dias = ctx.config.get("dias_eventos")
    desde = max(time.time() - dias * DIA, ref.get("desde") or 0)
    ev = ctx.plat.eventos(desde)
    ctx.progreso.set_porcentaje(80)
    try:
        vols = ctx.plat.volumenes()
    except Exception:  # noqa: BLE001
        vols = []
    return evaluar(ev, vols, desde, ref.get("motivo", "") if ref.get("desde", 0) >= desde else "")

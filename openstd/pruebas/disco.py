"""Prueba de disco. SOLO LECTURA: no escribe nada en el disco del cliente.

1) Salud SMART con smartctl (SATA, NVMe y la mayoría de los USB). En Windows, si no está smartctl, se usa
   lo que informa el propio Windows (estado de salud y contadores de confiabilidad).
2) Lectura de la superficie en bloques de 128 KB, midiendo cuánto tarda cada bloque y clasificándolo
   como hace Victoria: <5, <20, <50, <200, <600, >600 ms o ilegible.
   Modo rápido: 256 zonas de 16 MB repartidas por todo el disco. Modo completo: el disco entero.
"""
from __future__ import annotations

import json
import time

from ..i18n import t
from ..resultado import FALLA, NO_EVALUADO, PASA, Resultado
from ..util import correr, duracion, plural, tam
from . import Contexto

BLOQUE = 128 * 1024
ZONAS_RAPIDO = 256
BLOQUES_ZONA = 128               # 16 MB por zona
LIMITES_MS = (5, 20, 50, 200, 600)
NOMBRES_CLASE = ["", "<5 ms", "<20 ms", "<50 ms", "<200 ms", "<600 ms", ">600 ms", "ilegibles"]
CLAVES_SMART = ("smart_status", "ata_smart_attributes", "nvme_smart_health_information_log")


# ============================================================================ SMART
def _num(d, *claves):
    for k in claves:
        if not isinstance(d, dict) or k not in d:
            return None
        d = d[k]
    return d if isinstance(d, (int, float)) and not isinstance(d, bool) else None


def leer_smart(exe: str | None, disco: dict) -> tuple[dict | None, int, str]:
    """Corre smartctl. Devuelve (json, código de salida, motivo si no se pudo)."""
    if not exe:
        return None, 0, t("falta smartctl (paquete smartmontools)")
    intentos = [[]]
    if disco.get("es_usb"):
        intentos.append(["-d", "sat"])
    if disco.get("tipo") == "NVMe":
        intentos.append(["-d", "nvme"])
    ultimo = t("smartctl no respondió")
    for extra in intentos:
        cod, out = correr([exe, "-a", "-j"] + extra + [disco["smart_ruta"]], 120)
        try:
            j = json.loads(out[out.index("{"):])
        except ValueError:
            continue
        if any(k in j for k in CLAVES_SMART):
            return j, cod, ""
        msgs = (j.get("smartctl") or {}).get("messages") or []
        ultimo = t("el disco o su adaptador no informa SMART") + (f" ({msgs[0].get('string', '')})" if msgs else "")
    return None, 0, ultimo


def evaluar_smart(j: dict, cod: int = 0) -> tuple[list[str], list[str], list[str]]:
    """Devuelve (líneas, advertencias, fallas)."""
    L, A, F = [], [], []
    protocolo = str((j.get("device") or {}).get("protocol") or "")
    rot = _num(j, "rotation_rate")
    es_nvme = protocolo.lower() == "nvme" or "nvme_smart_health_information_log" in j
    es_ssd = es_nvme or rot == 0
    tipo = "SSD NVMe" if es_nvme else "SSD SATA" if rot == 0 else f"HDD {rot} rpm" if rot else protocolo or "?"
    L.append(t("Modelo: {0} · serie: {1} · firmware: {2} · {3}",
               j.get('model_name') or '-', j.get('serial_number') or '-', j.get('firmware_version') or '-', tipo))
    horas, ciclos, temp = _num(j, "power_on_time", "hours"), _num(j, "power_cycle_count"), _num(j, "temperature", "current")
    L.append(t("Horas de uso: {0}", horas if horas is not None else '-') + (t(" ({0} días)", format(horas / 24, '.0f')) if horas else "")
             + t(" · encendidos: {0}", ciclos if ciclos is not None else '-')
             + t(" · temperatura: {0}", str(temp) + ' °C' if temp is not None else '-'))
    paso = (j.get("smart_status") or {}).get("passed") if isinstance(j.get("smart_status"), dict) else None
    L.append(t("Estado SMART general: ") + (t("no informado") if paso is None else t("BIEN (PASSED)") if paso else t("MAL (FAILED)")))
    if paso is False:
        F.append(t("El propio disco informa que está fallando (SMART FAILED)"))

    vida = None
    for a in (j.get("ata_smart_attributes") or {}).get("table") or []:
        aid, nombre = a.get("id"), a.get("name", "")
        raw = _num(a, "raw", "value") or 0
        valor, umbral = a.get("value"), a.get("thresh")
        if a.get("when_failed") == "now":
            F.append(t("Atributo {0} ({1}) debajo del umbral del fabricante (valor {2}, umbral {3})", aid, nombre, valor, umbral))
        elif a.get("when_failed") == "past":
            A.append(t("El atributo {0} ({1}) estuvo debajo del umbral en el pasado", aid, nombre))
        if aid == 5:
            L.append(t("Sectores reasignados (5): {0}", raw))
            if raw > 0:
                A.append(t("El disco ya reemplazó {0} (atributo 5)", plural(raw, 'sector dañado', 'sectores dañados')))
        elif aid == 197:
            L.append(t("Sectores pendientes (197): {0}", raw))
            if raw > 0:
                F.append(t("{0}: ilegibles, esperando ser reemplazados (atributo 197)", plural(raw, 'sector pendiente', 'sectores pendientes')))
        elif aid == 198:
            L.append(t("Incorregibles (198): {0}", raw))
            if raw > 0:
                F.append(t("{0} (atributo 198)", plural(raw, 'sector incorregible', 'sectores incorregibles')))
        elif aid == 187 and raw > 0:
            A.append(t("{0} (atributo 187)", plural(raw, 'error incorregible informado', 'errores incorregibles informados')))
        elif aid == 199:
            L.append(t("Errores de comunicación (199): {0}", raw))
            if raw > 0:
                A.append(t("Errores de comunicación con el disco (atributo 199): revisar el cable SATA y el conector"))
        elif aid == 10 and raw > 0:
            A.append(t("Reintentos de arranque del motor (atributo 10): posible problema mecánico o de alimentación"))
        if es_ssd and vida is None and any(p in nombre.lower() for p in ("wear", "life")) and isinstance(valor, int) and 0 < valor <= 100:
            vida = (valor, nombre)
    if vida:
        L.append(t("Vida útil restante estimada: {0} % (indicador del fabricante: {1})", vida[0], vida[1]))
        if vida[0] <= 10:
            A.append(t("El SSD está cerca del fin de su vida útil ({0} % restante)", vida[0]))

    nv = j.get("nvme_smart_health_information_log")
    if isinstance(nv, dict):
        critico = nv.get("critical_warning") or 0
        reserva, umbral_res = nv.get("available_spare"), nv.get("available_spare_threshold")
        usado, err_medio = nv.get("percentage_used"), nv.get("media_errors")
        L.append(t("Desgaste: {0} % de la vida nominal · reserva: {1} % (umbral {2} %) · errores de integridad: {3}",
                   usado if usado is not None else '-', reserva if reserva is not None else '-',
                   umbral_res if umbral_res is not None else '-', err_medio if err_medio is not None else '-'))
        if nv.get("data_units_written"):
            L.append(t("Datos escritos: {0} TB", format(nv['data_units_written'] * 512000 / 1e12, '.1f')).replace(".", ","))
        if critico:
            F.append(t("Advertencia crítica NVMe activa (0x{0})", format(critico, '02X')))
        if reserva is not None and umbral_res is not None and reserva < umbral_res:
            F.append(t("La reserva de bloques está debajo del umbral del fabricante"))
        if err_medio:
            F.append(t("{0} de integridad de datos (media errors)", plural(err_medio, 'error', 'errores')))
        if usado is not None and usado >= 90:
            A.append(t("Desgaste del {0} % de la vida nominal del SSD", usado))

    if cod and cod > 0:
        if cod & 8 and paso is not False:
            F.append(t("smartctl informa que el disco está fallando"))
        if cod & 128:
            A.append(t("Hay autotests fallidos en el historial del disco"))
    if temp is not None and ((not es_ssd and temp >= 55) or (es_ssd and temp >= 75)):
        A.append(t("Temperatura alta del disco ({0} °C)", temp))
    return L, A, F


def evaluar_salud_so(s: dict | None) -> tuple[list[str], list[str], list[str]]:
    """Sin smartctl en Windows: estado de salud y contadores que informa el propio Windows."""
    L, A, F = [], [], []
    if not s:
        return L, A, F
    salud = str(s.get("salud") or "")
    L.append(t("Salud según el sistema: {0} · estado: {1}", salud or '-', s.get('estado') or '-'))
    if salud.lower() == "unhealthy":
        F.append(t("Windows informa que el disco está fallando"))
    elif salud.lower() == "warning":
        A.append(t("Windows marca el disco con advertencia (desgaste o reserva baja)"))
    c = s.get("rel")
    if isinstance(c, dict):
        horas = c.get("horas") if c.get("horas") is not None else "-"
        temp = f"{c['temp']} °C" if c.get("temp") else "-"
        desgaste = f"{c['desgaste']} %" if c.get("desgaste") is not None else "-"
        L.append(t("Horas de uso: {0} · temperatura: {1} · desgaste: {2}", horas, temp, desgaste))
        inc = (c.get("lect_inc") or 0) + (c.get("escr_inc") or 0)
        if inc:
            F.append(t("{0} de lectura/escritura sin corregir", plural(inc, 'error', 'errores')))
        if (c.get("desgaste") or 0) >= 90:
            A.append(t("Desgaste del {0} % de la vida útil", c['desgaste']))
    return L, A, F


# ============================================================================ superficie
def clase(ms: float) -> int:
    for i, lim in enumerate(LIMITES_MS):
        if ms < lim:
            return i + 1
    return 6


def escanear(lector, tam_bytes: int, sector: int, completo: bool, progreso, reloj=time.perf_counter) -> dict:
    """Lee el disco con el lector dado. Devuelve conteos por clase, ilegibles, curva de velocidad, etc."""
    est = {"conteo": [0] * 8, "ilegibles": [], "curva": [], "leidos": 0, "bytes": 0, "detenido": None, "error": None,
           "segundos": 0.0, "completo": False}
    total = tam_bytes // BLOQUE
    if total < 1:
        est["error"] = t("el disco es demasiado chico")
        return est
    if completo or total <= ZONAS_RAPIDO * BLOQUES_ZONA:
        zonas, largo = 1, total
        est["completo"] = True
    else:
        zonas, largo = ZONAS_RAPIDO, BLOQUES_ZONA
    planificados = zonas * largo
    tramo = largo if zonas > 1 else max(128, total // 500)        # bloques por punto de la curva
    buf = bytearray(BLOQUE)
    seguidos, t_ini, ultimo_aviso = 0, time.time(), 0.0
    try:
        for z in range(zonas):
            inicio = 0 if zonas == 1 else int(z * (total - largo) / (zonas - 1))
            b_tramo, ms_tramo, n_tramo, ini_tramo = 0, 0.0, 0, inicio
            for k in range(largo):
                if progreso.cancelado:
                    est["detenido"] = "cancelado"
                    return est
                bloque = inicio + k
                off = bloque * BLOQUE
                t0 = reloj()
                ok, err = True, ""
                try:
                    if lector.leer(off, buf) != BLOQUE:
                        ok, err = False, t("lectura incompleta")
                except OSError as e:
                    ok, err = False, e.strerror or str(e)
                ms = (reloj() - t0) * 1000
                salto = zonas > 1 and k == 0          # el primer bloque de cada zona incluye el salto del cabezal
                c = clase(ms) if ok else 7
                if not salto or not ok:
                    est["conteo"][c] += 1
                est["leidos"] += 1
                if ok:
                    seguidos = 0
                    est["bytes"] += BLOQUE
                    if not salto:
                        b_tramo += BLOQUE
                        ms_tramo += ms
                else:
                    seguidos += 1
                    if len(est["ilegibles"]) < 200:
                        est["ilegibles"].append(t("bloque ilegible en el sector {0} ({1})", format(off // sector, ','), err).replace(",", "."))
                        progreso.log(est["ilegibles"][-1])
                    if seguidos >= 50:
                        est["detenido"] = t("50 bloques seguidos ilegibles: se detuvo para no forzar más el disco")
                        return est
                    if est["conteo"][7] >= 500:
                        est["detenido"] = t("más de 500 bloques ilegibles: se detuvo para no forzar más el disco")
                        return est
                n_tramo += 1
                if n_tramo >= tramo or k == largo - 1:
                    if b_tramo and ms_tramo:
                        est["curva"].append(((ini_tramo + n_tramo / 2) / total, b_tramo / 1e6 / (ms_tramo / 1000)))
                    b_tramo, ms_tramo, n_tramo, ini_tramo = 0, 0.0, 0, bloque + 1
                ahora = time.time()
                if ahora - ultimo_aviso > 1:
                    ultimo_aviso = ahora
                    hechos = est["leidos"]
                    progreso.set_porcentaje(100.0 * hechos / planificados)
                    resta = (ahora - t_ini) * (planificados - hechos) / max(1, hechos)
                    vel = est["curva"][-1][1] if est["curva"] else 0
                    progreso.fase = t("Superficie: {0} % · {1} MB/s · faltan ≈ {2}",
                                      format(100.0 * hechos / planificados, '.1f'), format(vel, '.0f'), duracion(resta))
    finally:
        est["segundos"] = time.time() - t_ini
    return est


def evaluar_superficie(e: dict) -> tuple[list[str], list[str], list[str]]:
    L, A, F = [], [], []
    c = e["conteo"]
    if e["error"]:
        L.append(t("No se pudo leer la superficie: ") + e["error"])
    if e["leidos"]:
        L.append("Superficie: " + (t("lectura completa del disco") if e["completo"] else t("lectura rápida (256 zonas de 16 MB repartidas)"))
                 + t(" · {0} en {1}", tam(e['bytes']), duracion(e['segundos'])) + (t(" · interrumpida") if e["detenido"] else ""))
        L.append(t("Tiempos por bloque: ") + " · ".join(f"{NOMBRES_CLASE[i]}: {c[i]}" for i in range(1, 8)))
        if e["curva"]:
            vs = [v for _, v in e["curva"]]
            L.append(t("Velocidad de lectura: promedio {0} MB/s · mínima {1} · máxima {2} MB/s",
                       format(sum(vs) / len(vs), '.0f'), format(min(vs), '.0f'), format(max(vs), '.0f')))
        L += ["  " + x for x in e["ilegibles"][:8]]
        if len(e["ilegibles"]) > 8:
            L.append(t("  ... y {0} bloques ilegibles más", len(e['ilegibles']) - 8))
    if e["detenido"] and e["detenido"] != "cancelado":
        L.append(t("Lectura detenida: ") + e["detenido"])
    if c[7]:
        F.append(t("{0} en la superficie", plural(c[7], 'bloque ilegible', 'bloques ilegibles')))
    if c[6] >= 3:
        F.append(t("{0} bloques tardaron más de 600 ms (superficie dañada)", c[6]))
    elif c[6]:
        A.append(t("{0} más de 600 ms: zona lenta, conviene repetir la lectura", plural(c[6], 'bloque tardó', 'bloques tardaron')))
    if c[5] >= 10:
        A.append(t("{0} bloques entre 200 y 600 ms: la superficie puede estar degradándose", c[5]))
    return L, A, F


def _advertencia_velocidad(disco: dict, curva: list) -> str | None:
    if not curva:
        return None
    prom = sum(v for _, v in curva) / len(curva)
    if disco.get("tipo") == "HDD" and prom < 50:
        return t("Lectura lenta para un disco mecánico ({0} MB/s)", format(prom, '.0f'))
    if disco.get("tipo") == "NVMe" and prom < 300:
        return t("Lectura lenta para un SSD NVMe ({0} MB/s)", format(prom, '.0f'))
    if disco.get("tipo") == "SSD" and prom < 150 and not disco.get("es_usb"):
        return t("Lectura lenta para un SSD ({0} MB/s): puerto SATA lento, cable o SSD degradado", format(prom, '.0f'))
    return None


# ============================================================================ prueba completa
def ejecutar(ctx: Contexto, disco: dict, completo: bool | None = None) -> Resultado:
    p = ctx.progreso
    nombre = disco.get("id")
    r = Resultado(f"DISCO_{nombre}", t("Disco {0}: {1}", nombre, disco.get('modelo')))
    r.lineas.append(f"{disco.get('modelo')} · {tam(disco.get('tam') or 0)} · {disco.get('tipo')}"
                    + (f" · {disco['bus']}" if disco.get("bus") else "") + (t(" · tiene el sistema") if disco.get("es_sistema") else ""))
    if completo is None:
        completo = ctx.config.get("disco_modo") == "completo"

    p.set_fase(t("Disco {0}: leyendo la salud (SMART)...", nombre))
    j, cod, motivo = leer_smart(ctx.plat.smartctl(ctx.config.carpetas_herramientas), disco)
    if j:
        L, A, F = evaluar_smart(j, cod)
        hay_salud = True
    elif disco.get("salud_so"):
        L, A, F = evaluar_salud_so(disco["salud_so"])
        L.insert(0, t("SMART completo: no disponible ({0}); se usa lo que informa el sistema", motivo))
        hay_salud = True
    else:
        L, A, F = [t("SMART: no disponible ({0})", motivo)], [], []
        hay_salud = False
    r.lineas += L
    r.advertencias += A
    fallas = list(F)
    if p.cancelado:
        return r.poner(NO_EVALUADO, "Cancelado")

    p.set_fase(t("Disco {0}: lectura {1} de la superficie (solo lectura)...", nombre, t('completa') if completo else t('rápida')))
    try:
        lector = ctx.plat.abrir_disco(disco)
    except PermissionError:
        lector, error = None, t("acceso denegado: hay que abrir el programa como administrador (Windows) o con sudo (Linux)")
    except OSError as e:
        lector, error = None, t("no se pudo abrir el disco: {0}", e.strerror or e)
    if lector is None:
        e = {"conteo": [0] * 8, "ilegibles": [], "curva": [], "leidos": 0, "bytes": 0, "detenido": None, "error": error,
             "segundos": 0, "completo": False}
    else:
        try:
            e = escanear(lector, int(disco.get("tam") or 0), int(disco.get("sector") or 512), completo, p)
        finally:
            lector.cerrar()
    L, A, F = evaluar_superficie(e)
    r.lineas += L
    r.advertencias += A
    fallas += F
    if e["curva"]:
        r.grafico = {"tipo": "velocidad_disco", "puntos": [(round(x, 4), round(v, 1)) for x, v in e["curva"]]}
        lento = _advertencia_velocidad(disco, e["curva"])
        if lento:
            r.advertencias.append(lento)

    if fallas:
        r.poner(FALLA, "; ".join(fallas))
        r.acciones.append(t("Disco {0}: hacer una copia de los datos cuanto antes y reemplazarlo", nombre))
    elif e["detenido"] == "cancelado":
        r.poner(NO_EVALUADO, "Cancelado")
    elif e["error"] and not hay_salud:
        r.poner(NO_EVALUADO, t("No se pudo leer ni la salud ni la superficie: ") + e["error"])
    elif e["error"]:
        r.poner(NO_EVALUADO, t("La salud está bien, pero no se pudo leer la superficie: ") + e["error"])
    elif not hay_salud:
        r.poner(PASA, t("Superficie sin fallas (sin datos SMART para confirmar la salud)"))
    else:
        r.poner(PASA, t("Salud y superficie sin fallas") + ("" if e["completo"] else t(" (lectura rápida por muestreo)")))
    return r

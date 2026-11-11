"""Prueba de procesador: todos los hilos al 100 % con cálculos cuyo resultado se verifica.

Cada hilo calcula una y otra vez SHA-256, compresión, aritmética de enteros grandes y coma flotante,
y compara con el resultado de referencia. Un procesador inestable (temperatura, tensión, overclock)
da resultados distintos o se cuelga: eso es FALLA. Si los procesos de prueba no pueden arrancar
(por ejemplo, un antivirus), es NO EVALUADO.
"""
from __future__ import annotations

import math
import multiprocessing as mp
import os
import queue
import random
import time

from ..i18n import t
from ..resultado import FALLA, NO_EVALUADO, PASA, Resultado
from ..util import duracion, plural
from . import Contexto, cierre_por_hardware


def _calculo_flotante() -> float:
    x = 0.0
    for i in range(1, 4000):
        x += math.sin(i * 0.001) * math.sqrt(i) / (1.0 + math.log(i))
    return x


def _trabajador(fin: float, cola, idx: int, fallar: bool = False) -> None:
    """Corre en un proceso aparte, uno por hilo. Un error del propio programa se informa aparte
    para no confundirlo con una falla del procesador."""
    try:
        _calcular(fin, cola, idx, fallar)
    except BaseException as e:  # noqa: BLE001
        cola.put(("err", idx, f"{type(e).__name__}: {e}"[:200]))


def _calcular(fin: float, cola, idx: int, fallar: bool) -> None:
    import hashlib
    import zlib
    rnd = random.Random(1234 + idx)
    alfabeto = b"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .,;:-_()"
    datos = bytes(rnd.choice(alfabeto) for _ in range(1 << 18))
    ref_sha = hashlib.sha256(datos).digest()
    ref_z = zlib.compress(datos, 6)
    modulo = (1 << 2203) - 1
    base = rnd.getrandbits(2000) | 1
    exponente = (1 << 2048) + 12345 + idx
    ref_pow = pow(base, exponente, modulo)
    ref_f = _calculo_flotante() + (1.0 if fallar else 0.0)   # fallar: para probar que se detectan los errores
    ciclos, errores = 0, []
    while time.time() < fin and len(errores) < 20:
        if hashlib.sha256(datos).digest() != ref_sha:
            errores.append(t("hash SHA-256 distinto"))
        z = zlib.compress(datos, 6)
        if z != ref_z or zlib.decompress(z) != datos:
            errores.append(t("compresión distinta"))
        if pow(base, exponente, modulo) != ref_pow:
            errores.append(t("aritmética de enteros grandes distinta"))
        if _calculo_flotante() != ref_f:
            errores.append(t("cálculo de coma flotante distinto"))
        ciclos += 1
        if ciclos % 5 == 0:
            cola.put(("p", idx, ciclos))
    cola.put(("fin", idx, ciclos, errores))


def ejecutar(ctx: Contexto, segundos: float, hilos: int | None = None, _fallar: bool = False) -> Resultado:
    r = Resultado("CPU", "Procesador")
    p = ctx.progreso
    hilos = hilos or os.cpu_count() or 1
    seg = max(1.0, float(segundos))
    nombre = (ctx.equipo.get("cpu") or {}).get("nombre") or "?"
    p.set_fase(t("Procesador: {0} hilos al 100 % con verificación de resultados durante {1}", hilos, duracion(seg)))
    marca = ctx.muestreador.marca()
    mpctx = mp.get_context("spawn")
    cola = mpctx.Queue()
    t0 = time.time()
    fin = t0 + seg
    procesos = [mpctx.Process(target=_trabajador, args=(fin, cola, i, _fallar), daemon=True) for i in range(hilos)]
    try:
        for proc in procesos:
            proc.start()
    except OSError as e:
        r.poner(NO_EVALUADO, t("No se pudieron abrir los procesos de prueba: {0}", e))
        return r
    ciclos, errores, terminados, no_arrancaron, del_programa = {}, {}, set(), set(), []
    cancelado = False
    while len(terminados) < hilos:
        try:
            m = cola.get(timeout=0.5)
            if m[0] == "p":
                ciclos[m[1]] = m[2]
            elif m[0] == "err":
                del_programa.append(m[2])
                terminados.add(m[1])
            else:
                ciclos[m[1]] = m[2]
                errores[m[1]] = m[3]
                terminados.add(m[1])
        except queue.Empty:
            pass
        p.set_porcentaje(100 * min(1, (time.time() - t0) / seg))
        if p.cancelado:
            cancelado = True
            break
        if time.time() > fin + 90:                 # algún proceso no contestó
            break
        for i, proc in enumerate(procesos):
            if i in terminados or proc.is_alive() or proc.exitcode in (0, None):
                continue
            terminados.add(i)
            hw = cierre_por_hardware(proc.exitcode)
            if hw and ciclos.get(i) is not None:
                errores[i] = [t("un proceso de cálculo se cayó en plena carga ({0})", hw)]
            elif ciclos.get(i) is not None:
                del_programa.append(t("un proceso de cálculo se cerró (código {0}): ¿lo cerró el antivirus?", proc.exitcode))
            else:
                no_arrancaron.add(i)
    for proc in procesos:
        if proc.is_alive():
            proc.terminate()
    for proc in procesos:
        proc.join(timeout=5)
    corrido = min(time.time() - t0, seg)
    est = ctx.muestreador.estadisticas(marca)
    total_err = [e for lst in errores.values() for e in lst]

    r.lineas.append(f"Procesador: {nombre}")
    r.lineas.append(t("Hilos en carga: {0} · duración: {1} de {2}", hilos, duracion(corrido), duracion(seg)))
    r.lineas.append(t("Carga: cálculos verificados en todos los hilos (SHA-256, compresión, enteros grandes y coma flotante)"))
    r.lineas.append(t("Ciclos completados: {0}", format(sum(ciclos.values()), ',')).replace(",", ".") + f" · {plural(len(total_err), 'error', 'errores')}")
    r.lineas += ["  " + e for e in total_err[:5]]
    if est["uso_cpu"]:
        r.lineas.append(t("Uso medido del procesador: {0} %", format(est['uso_cpu']['prom'], '.0f')))
    alerta = ctx.config.get("temp_cpu_alerta")
    if est["cpu_temp"]:
        r.lineas.append(t("Temperatura: promedio {0} °C · máxima {1} °C", format(est['cpu_temp']['prom'], '.0f'), format(est['cpu_temp']['max'], '.0f'))
                        + (f" ({est['fuente_temp']})" if est["fuente_temp"] else ""))
        if est["cpu_temp"]["max"] >= alerta:
            r.advertencias.append(t("Llegó a {0} °C: revisar pasta térmica, disipador y ventiladores", format(est['cpu_temp']['max'], '.0f')))
            r.acciones.append(t("Limpiar el disipador y cambiar la pasta térmica del procesador"))
    else:
        r.lineas.append(t("Temperatura: el sistema no la informa en este equipo"))
    mhz = est["mhz"]
    if len(mhz) >= 20:
        v = max(3, len(mhz) // 5)
        inicio, final = sum(mhz[2:2 + v]) / v, sum(mhz[-v:]) / v
        r.lineas.append(t("Frecuencia bajo carga: al inicio {0} MHz · al final {1} MHz", format(inicio, '.0f'), format(final, '.0f')))
        if inicio and (1 - final / inicio) * 100 > 25:
            r.advertencias.append(t("La frecuencia bajó {0} % durante la carga: refrigeración insuficiente o plan de energía en ahorro",
                                    format((1 - final / inicio) * 100, '.0f')))

    if total_err:
        r.poner(FALLA, t("Errores de cálculo bajo carga: procesador, memoria, fuente o refrigeración inestables"))
        r.acciones.append(t("Sacar overclock/XMP, revisar temperaturas y fuente, y repetir la prueba"))
    elif cancelado:
        r.poner(NO_EVALUADO, "Cancelado")
    elif no_arrancaron:
        r.poner(NO_EVALUADO, t("{0} de {1} procesos de prueba no pudieron arrancar (¿antivirus?)", len(no_arrancaron), hilos))
    elif del_programa:
        r.poner(NO_EVALUADO, t("Se interrumpió por un problema del programa, no del procesador: ") + del_programa[0])
    elif len(terminados) < hilos:
        r.poner(FALLA, t("Un proceso de cálculo dejó de responder durante la carga (cuelgue)"))
        r.acciones.append(t("Revisar temperaturas y fuente, y repetir la prueba"))
    else:
        r.poner(PASA, t("Sin errores de cálculo ni cuelgues durante la carga"))
    return r

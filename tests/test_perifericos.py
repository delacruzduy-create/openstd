"""Chequeos de pantalla, audio, micrófono, cámara, teclado y touchpad (versión Pro): lo que marca el técnico en el
panel llega al reporte."""
import pypdf

from openstd import perifericos
from openstd.diagnostico import SOLO_PRO_PERIFERICOS, Diagnostico
from openstd.resultado import FALLA, PASA
from tests.conftest import PlataformaFalsa, activar_pro

MARCADOS = {"pantalla": {"ok": True, "detalle": ["Resolución: 1920 × 1080 (escala 125 %)"]},
            "camara": {"ok": False, "nota": "No se ve imagen", "detalle": ["Cámara HD · ? × ?"]},
            "teclado": {"ok": True, "nota": "La Ñ anda dura"}}


def test_convierte_lo_que_marco_el_tecnico():
    r = {x.codigo: x for x in perifericos.resultados(MARCADOS)}
    assert list(r) == ["PER_PANTALLA", "PER_CAMARA", "PER_TECLADO"]          # en el orden de la lista, no del pedido
    assert r["PER_PANTALLA"].veredicto == PASA and "1920 × 1080" in r["PER_PANTALLA"].lineas[0]
    assert r["PER_CAMARA"].veredicto == FALLA and r["PER_CAMARA"].motivo == "No se ve imagen" and r["PER_CAMARA"].acciones
    assert r["PER_TECLADO"].veredicto == PASA and "Observación: La Ñ anda dura" in r["PER_TECLADO"].lineas


def test_ignora_datos_raros():
    assert perifericos.resultados(None) == [] and perifericos.resultados("x") == []
    raro = {"pantalla": {"ok": "si"}, "impresora": {"ok": True}, "audio": {"ok": False, "detalle": ["x" * 999] * 50}}
    r = perifericos.resultados(raro)
    assert [x.codigo for x in r] == ["PER_AUDIO"]
    assert len(r[0].lineas) == 8 and all(len(x) <= 200 for x in r[0].lineas)
    assert r[0].motivo == "El técnico marcó que no funciona"


def _diag(cfg):
    d = Diagnostico(cfg, PlataformaFalsa())
    d.listar_gpu = lambda: ([], "")
    d.cargar_equipo(esperar=True)
    return d


def test_solo_pro(cfg):
    d = _diag(cfg)
    sin_pruebas = {"sistema": False, "bateria": False, "discos": []}
    assert d.iniciar({"pruebas": sin_pruebas, "perifericos": MARCADOS}) == SOLO_PRO_PERIFERICOS
    assert d.iniciar({"pruebas": sin_pruebas, "perifericos": {}}) == "Elegí al menos una prueba"


def test_solo_perifericos_van_al_reporte(cfg):
    d = activar_pro(_diag(cfg))
    assert d.iniciar({"orden": "15", "enviar": False, "pruebas": {"sistema": False, "bateria": False, "discos": []},
                      "perifericos": MARCADOS}) is None
    d.esperar()
    est = d.estado_publico()
    assert est["veredicto"] == "CON FALLAS" and [p["clave"] for p in est["pasos"]] == ["perifericos"]
    texto = "\n".join(p.extract_text() for p in pypdf.PdfReader(d.historial.ruta_pdf(est)).pages)
    for esperado in ("Pantalla", "Cámara", "Teclado", "No se ve imagen", "fallas de hardware (Cámara)"):
        assert esperado in texto, esperado


def test_se_suman_a_las_otras_pruebas(cfg):
    d = activar_pro(_diag(cfg))
    assert d.iniciar({"enviar": False, "pruebas": {"sistema": True, "bateria": False, "discos": []},
                      "perifericos": {"audio": {"ok": True}}}) is None
    d.esperar()
    codigos = [r["codigo"] for r in d.estado_publico()["resultados"]]
    assert codigos[0] == "PER_AUDIO" and "SISTEMA" in codigos

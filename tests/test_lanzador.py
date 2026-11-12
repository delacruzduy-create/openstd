"""El lanzador "OpenSTD Test.exe": compila con el csc.exe de Windows y lleva el nombre y la versión del programa."""
import os
import sys
import zipfile

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="el lanzador .exe se compila solo en Windows")

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "scripts"))


def test_compila_con_nombre_y_version(tmp_path, monkeypatch):
    pytest.importorskip("PIL")
    import compilar_lanzador as c

    from openstd import __version__
    monkeypatch.setattr(c, "DIST", str(tmp_path))
    monkeypatch.setattr(c, "EXE", str(tmp_path / "OpenSTD Test.exe"))
    exe = c.compilar()
    datos = open(exe, "rb").read()
    assert datos[:2] == b"MZ" and len(datos) < 200_000
    assert "OpenSTD Test".encode("utf-16-le") in datos
    assert __version__.encode("utf-16-le") in datos
    ruta = c.armar_zip()
    nombres = zipfile.ZipFile(ruta).namelist()
    assert "OpenSTD_Test/OpenSTD Test.exe" in nombres and "OpenSTD_Test/INICIAR.bat" in nombres
    assert not any(n.startswith("OpenSTD_Test/tests/") for n in nombres)


def test_version_de_cuatro_numeros():
    import compilar_lanzador as c
    assert 'AssemblyFileVersion("3.1.0.0")' in c.datos_ensamblado("3.1.0")
    assert 'AssemblyFileVersion("3.1.0.0")' in c.datos_ensamblado("3.1.0-beta")

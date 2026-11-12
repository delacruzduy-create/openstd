"""Compila el lanzador "OpenSTD Test.exe" con el compilador de C# que trae Windows (no hay que instalar nada).

    python scripts/compilar_lanzador.py            -> dist/OpenSTD Test.exe
    python scripts/compilar_lanzador.py --zip      -> además dist/OpenSTD_Test_<versión>.zip (la versión gratuita para GitHub)

El ícono sale de openstd/web/icono.png (hace falta Pillow, que viene con reportlab). En el .exe quedan el nombre
del producto y la versión del programa, como piden los servicios de firma de código.
"""
from __future__ import annotations

import glob
import os
import subprocess
import sys
import tempfile
import zipfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(RAIZ, "dist")
EXE = os.path.join(DIST, "OpenSTD Test.exe")
NO_VAN = ("tests/", ".github/", "pyproject.toml", ".gitignore")       # cosas de desarrollo que el usuario no necesita


def version() -> str:
    sys.path.insert(0, RAIZ)
    from openstd import __version__
    return __version__


def buscar_csc() -> str:
    raiz = os.environ.get("SystemRoot", r"C:\Windows")
    for patron in (r"Microsoft.NET\Framework64\v4.*\csc.exe", r"Microsoft.NET\Framework\v4.*\csc.exe"):
        encontrados = sorted(glob.glob(os.path.join(raiz, patron)))
        if encontrados:
            return encontrados[-1]
    raise SystemExit("No se encontró csc.exe (.NET Framework 4): solo se puede compilar en Windows")


def armar_icono(destino: str) -> None:
    from PIL import Image
    img = Image.open(os.path.join(RAIZ, "openstd", "web", "icono.png")).convert("RGBA")
    lado = max(img.size)
    cuadrada = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
    cuadrada.paste(img, ((lado - img.width) // 2, (lado - img.height) // 2))
    cuadrada.save(destino, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


def datos_ensamblado(ver: str) -> str:
    numeros = (ver.split("+")[0].split("-")[0].split(".") + ["0", "0", "0", "0"])[:4]
    v4 = ".".join(n if n.isdigit() else "0" for n in numeros)
    return f"""using System.Reflection;
[assembly: AssemblyTitle("OpenSTD Test")]
[assembly: AssemblyDescription("OpenSTD Test - diagnóstico de PC")]
[assembly: AssemblyProduct("OpenSTD Test")]
[assembly: AssemblyCompany("OpenSTD Test")]
[assembly: AssemblyCopyright("MIT License")]
[assembly: AssemblyVersion("{v4}")]
[assembly: AssemblyFileVersion("{v4}")]
[assembly: AssemblyInformationalVersion("{ver}")]
"""


def compilar() -> str:
    ver = version()
    os.makedirs(DIST, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        icono = os.path.join(tmp, "icono.ico")
        armar_icono(icono)
        info = os.path.join(tmp, "Version.cs")
        with open(info, "w", encoding="utf-8-sig") as f:
            f.write(datos_ensamblado(ver))
        cmd = [buscar_csc(), "/nologo", "/target:winexe", "/optimize+", "/platform:anycpu", "/codepage:65001",
               f"/out:{EXE}", f"/win32icon:{icono}", f"/win32manifest:{os.path.join(RAIZ, 'scripts', 'lanzador', 'app.manifest')}",
               "/reference:System.Windows.Forms.dll", os.path.join(RAIZ, "scripts", "lanzador", "OpenSTD.cs"), info]
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
        if r.returncode:
            raise SystemExit("No compiló el lanzador:\n" + r.stdout + r.stderr)
    print(f"Lanzador: {EXE} ({ver})")
    return EXE


def archivos() -> list[str]:
    p = subprocess.run(["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True, check=True)
    return [a for a in p.stdout.splitlines() if a and not a.startswith(NO_VAN) and os.path.isfile(os.path.join(RAIZ, a))]


def armar_zip() -> str:
    """La versión gratuita para la página de GitHub: el proyecto + el lanzador (sin Python portable)."""
    ruta = os.path.join(DIST, f"OpenSTD_Test_{version()}.zip")
    with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for a in archivos():
            z.write(os.path.join(RAIZ, a), os.path.join("OpenSTD_Test", a))
        z.write(EXE, os.path.join("OpenSTD_Test", os.path.basename(EXE)))
    print(f"Zip: {ruta}")
    return ruta


if __name__ == "__main__":
    compilar()
    if "--zip" in sys.argv:
        armar_zip()

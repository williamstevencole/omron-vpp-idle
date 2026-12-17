# PyInstaller: arma dist/vplus-idle/ (modo carpeta) con Python y todas las librerías.
#
#   .\.venv\Scripts\pyinstaller.exe empaquetado\vplus-idle.spec --noconfirm
#
# No incluye la DLL de ACE (Ace.Communication.dll): es de Omron y tiene que coincidir
# con el ACE instalado. pythonnet la carga en tiempo de ejecución desde ACE_BIN.
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules, copy_metadata

RAIZ = Path(SPECPATH).parent          # noqa: F821 - SPECPATH lo define PyInstaller

ocultos = (
    collect_submodules("vplus_idle")
    + collect_submodules("omron_ace")  # omron_ace.robot se importa recién al conectar
    + collect_submodules("rich")       # rich carga sus tablas de Unicode por nombre
)

a = Analysis(                           # noqa: F821
    [str(RAIZ / "empaquetado" / "vplus_idle_app.py")],
    pathex=[str(RAIZ / "src")],
    hiddenimports=ocultos,
    datas=copy_metadata("omron-vpp-idle"),   # para que vplus_idle.__version__ dé la versión
    excludes=["tkinter", "unittest", "pytest"],
)
pyz = PYZ(a.pure)                       # noqa: F821
exe = EXE(                              # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="vplus-idle",
    console=True,                       # es una consola: necesita su terminal
    icon=str(RAIZ / "empaquetado" / "vplus-idle.ico"),
)
coll = COLLECT(exe, a.binaries, a.datas, name="vplus-idle")   # noqa: F821

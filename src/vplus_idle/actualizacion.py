"""Actualizar V+ IDLE desde GitHub Releases (sin la consola: la usa /actualizar).

Cada versión publicada (tag vX.Y.Z, ver docs/16-instalador.md) trae dos archivos:

    VPlusIDLE-Setup-X.Y.Z.exe          el instalador
    VPlusIDLE-Setup-X.Y.Z.exe.sha256   su huella SHA-256

1. ultima() consulta la API pública de GitHub (el repositorio es público: no hace
   falta una clave). Solo se manda un User-Agent genérico, nada del usuario ni del robot.
2. descargar() baja el instalador a una carpeta temporal y comprueba la huella.
3. lanzar() abre el instalador en modo silencioso; la consola se cierra enseguida
   (Windows no deja reemplazar un .exe en uso) y el instalador la vuelve a abrir.

Solo la versión instalada (el ejecutable de PyInstaller) se actualiza así; desde el
código fuente se actualiza con git pull.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from dataclasses import dataclass
from datetime import date
from pathlib import Path

REPOSITORIO = "williamstevencole/omron-vpp-idle"
# VPLUS_IDLE_API cambia de dónde se lee la última versión (un fork, o un servidor de prueba)
API = os.environ.get("VPLUS_IDLE_API", f"https://api.github.com/repos/{REPOSITORIO}/releases/latest")
PAGINA = f"https://github.com/{REPOSITORIO}/releases"
AGENTE = "V+ IDLE (actualizador)"
PREFIJO = "vplus-idle-"   # carpetas temporales de las descargas
INSTALADOR = re.compile(r"^VPlusIDLE-Setup-.+\.exe$", re.I)

# Revisar al arrancar: como mucho una vez al día. VPLUS_IDLE_ACTUALIZAR=0 lo apaga
# (las pruebas lo hacen) y VPLUS_IDLE_ACTUALIZACION cambia dónde se recuerda.
CACHE = Path(os.environ.get("VPLUS_IDLE_ACTUALIZACION", Path.home() / ".vplus_idle_actualizacion.json"))


class ErrorActualizacion(Exception):
    """No se pudo consultar, descargar o verificar una versión."""


@dataclass(frozen=True)
class Version:
    """Una versión publicada en GitHub Releases."""
    version: str               # "0.3.0"
    notas: str                 # el texto del release (lo arma GitHub con los commits)
    url_instalador: str
    url_huella: str            # el .sha256; "" si el release no lo trae
    tamano: int                # bytes del instalador
    pagina: str = PAGINA


def numeros(version: str) -> tuple:
    """'v0.10.2' -> (0, 10, 2). Lo que no es un número (sufijos como -beta) se ignora."""
    return tuple(int(n) for n in re.findall(r"\d+", version.split("-")[0].split("+")[0])[:3])


def es_mas_nueva(publicada: str, instalada: str) -> bool:
    return numeros(publicada) > numeros(instalada)


def instalada() -> bool:
    """True en el ejecutable del instalador; False desde el código fuente (.venv)."""
    return bool(getattr(sys, "frozen", False))


def _pedir(url, timeout):
    pedido = urllib.request.Request(url, headers={"User-Agent": AGENTE,
                                                  "Accept": "application/vnd.github+json"})
    return urllib.request.urlopen(pedido, timeout=timeout)


def ultima(timeout=5.0) -> Version:
    """La última versión publicada. ErrorActualizacion si no hay red o no hay instalador."""
    try:
        with _pedir(API, timeout) as r:
            datos = json.load(r)
    except Exception as e:  # noqa: BLE001 - sin red, DNS, 404 (todavía no hay releases), JSON roto
        raise ErrorActualizacion(f"No pude consultar GitHub: {e}") from e
    assets = {a.get("name", ""): a for a in datos.get("assets", [])}
    instalador = next((a for n, a in assets.items() if INSTALADOR.match(n)), None)
    if not instalador:
        raise ErrorActualizacion(f"La versión {datos.get('tag_name', '?')} no trae instalador.")
    huella = assets.get(instalador["name"] + ".sha256", {})
    return Version(
        version=datos.get("tag_name", "").lstrip("vV"),
        notas=(datos.get("body") or "").strip(),
        url_instalador=instalador["browser_download_url"],
        url_huella=huella.get("browser_download_url", ""),
        tamano=int(instalador.get("size", 0)),
        pagina=datos.get("html_url", PAGINA),
    )


def descargar(version: Version, carpeta=None, progreso=None, timeout=30.0) -> Path:
    """Baja el instalador y comprueba su SHA-256. progreso(bajados, total) se llama
    mientras descarga. Devuelve la ruta del instalador."""
    carpeta = Path(carpeta or tempfile.mkdtemp(prefix=PREFIJO))
    carpeta.mkdir(parents=True, exist_ok=True)
    destino = carpeta / version.url_instalador.rsplit("/", 1)[-1]
    if not version.url_huella:
        raise ErrorActualizacion("El release no trae la huella (.sha256): no lo instalo sin verificarlo.")
    try:
        with _pedir(version.url_huella, timeout) as r:
            esperada = r.read().decode("utf-8", "replace").split()[0].lower()
        sha = hashlib.sha256()
        bajados = 0
        with _pedir(version.url_instalador, timeout) as r, open(destino, "wb") as f:
            total = int(r.headers.get("Content-Length") or version.tamano or 0)
            while bloque := r.read(256 * 1024):
                f.write(bloque)
                sha.update(bloque)
                bajados += len(bloque)
                if progreso:
                    progreso(bajados, total)
    except ErrorActualizacion:
        raise
    except Exception as e:  # noqa: BLE001 - red cortada, disco lleno
        raise ErrorActualizacion(f"No pude descargar el instalador: {e}") from e
    if sha.hexdigest().lower() != esperada:
        destino.unlink(missing_ok=True)
        raise ErrorActualizacion("El instalador descargado no coincide con su huella SHA-256: lo borré.")
    return destino


def lanzar(instalador: Path):
    """Abre el instalador en modo silencioso, sin esperarlo. La consola tiene que salir
    enseguida: el instalador la cierra si sigue abierta y después la vuelve a abrir."""
    argumentos = [str(instalador), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
                  "/CLOSEAPPLICATIONS", "/RELANZAR=1"]
    banderas = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen(argumentos, close_fds=True, creationflags=banderas)


def limpiar_descargas(carpeta=None):
    """Borra los instaladores de actualizaciones anteriores. Durante la actualización no
    se puede: el instalador corre desde ahí, así que se hace al arrancar la próxima vez."""
    for d in Path(carpeta or tempfile.gettempdir()).glob(PREFIJO + "*"):
        if d.is_dir():
            shutil.rmtree(d, ignore_errors=True)


# -- revisión al arrancar ----------------------------------------------------------
def revisar_hoy() -> bool:
    """Si toca revisar al arrancar: en la versión instalada, una vez al día."""
    if os.environ.get("VPLUS_IDLE_ACTUALIZAR", "1") == "0" or not instalada():
        return False
    try:
        return json.loads(CACHE.read_text(encoding="utf-8")).get("revisado") != date.today().isoformat()
    except (OSError, ValueError):
        return True


def recordar_revision(version=""):
    try:
        CACHE.write_text(json.dumps({"revisado": date.today().isoformat(), "ultima": version,
                                     "cuando": int(time.time())}), encoding="utf-8")
    except OSError:
        pass

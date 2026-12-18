"""Deteccion de ACE (instalado y abierto) y de su emulador de controlador.

Para hablar con un controlador (real o emulado) hace falta ACE INSTALADO:
la conexion usa su DLL Ace.Communication.dll. Abierto solo hace falta para
el emulador (ACEEmulator.exe).

La carpeta de ACE se busca en las instalaciones estandar (Program Files y
Program Files (x86), cualquier version ACE 4.x) o en la variable ACE_BIN.

El emulador solo existe mientras ACE tiene un proyecto en modo emulacion
online. Su port offset va en la linea de comandos del proceso; en ACE 4.7/4.8
aparece como "portoffset=1020" (sin guiones) y cambia de una PC a otra.
"""

import glob
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field

_DLL_RELATIVA = os.path.join("Modules", "Ace", "Ace.Communication.dll")
_VERSION_ACE = re.compile(r"ACE\s+(\d+(?:\.\d+)*)", re.I)


def _clave_version(ruta_bin: str):
    """Tupla numérica de la versión en la carpeta de ACE (para ordenar 4.10 > 4.8)."""
    m = _VERSION_ACE.search(os.path.basename(os.path.dirname(ruta_bin)))
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def carpetas_bin_ace(program_files=None) -> list:
    """Carpetas bin de ACE encontradas, de la versión más nueva a la más vieja.

    `program_files` es la lista de carpetas base (por defecto Program Files y
    Program Files (x86) del entorno; si no están, sus rutas estándar de Windows).
    """
    if program_files is None:
        bases = [os.environ.get(v) for v in ("ProgramFiles", "ProgramFiles(x86)")]
        if not any(bases):
            bases = [r"C:\Program Files", r"C:\Program Files (x86)"]
        program_files = [b for b in bases if b]
    rutas = []
    for base in program_files:
        for ruta in glob.glob(os.path.join(base, "OMRON", "ACE*", "bin")):
            if os.path.isdir(ruta) and ruta not in rutas:
                rutas.append(ruta)
    rutas.sort(key=lambda r: (_clave_version(r), r.lower()), reverse=True)
    return rutas


def resolver_ace():
    """(carpeta bin, ruta de la DLL) de ACE. Respeta ACE_BIN si está definida."""
    forzada = os.environ.get("ACE_BIN")
    if forzada:
        return forzada, os.path.join(forzada, _DLL_RELATIVA)
    rutas = carpetas_bin_ace()
    for bin_ace in rutas:
        dll = os.path.join(bin_ace, _DLL_RELATIVA)
        if os.path.exists(dll):
            return bin_ace, dll
    # Para el mensaje de error: la versión instalada más nueva, o la ruta esperada.
    esperada = rutas[0] if rutas else r"C:\Program Files\OMRON\ACE 4.8\bin"
    return esperada, os.path.join(esperada, _DLL_RELATIVA)


# Carpeta bin de ACE y ruta de su DLL. Se puede forzar con la variable ACE_BIN.
ACE_BIN, DLL_ACE = resolver_ace()


def ace_instalado() -> bool:
    """Si esta la DLL de comunicacion de ACE (sin cargarla)."""
    return os.path.exists(DLL_ACE)


_OFFSET = re.compile(r"(?:^|[\s\"])-*portoffset\s*[= ]\s*(\d+)", re.I)


def leer_offset(linea_de_comandos: str):
    """El port offset de la linea de comandos de ACEEmulator.exe, o None."""
    m = _OFFSET.search(linea_de_comandos or "")
    return int(m.group(1)) if m else None


@dataclass
class EstadoAce:
    ace_abierto: bool = False
    emuladores: list = field(default_factory=list)   # [(pid, offset)]
    error: str = ""

    @property
    def offset_unico(self):
        """El offset si hay exactamente un emulador con offset conocido; si no, None."""
        if len(self.emuladores) == 1:
            return self.emuladores[0][1]
        return None

    def resumen(self) -> str:
        if self.error:
            return f"No pude revisar los procesos: {self.error}"
        if not self.ace_abierto and not self.emuladores:
            return "ACE no está abierto."
        if not self.emuladores:
            return ("ACE está abierto, pero no hay un controlador emulado online.\n"
                    "Abre un proyecto en modo emulación y ponlo online (barra amarilla).")
        lineas = ["ACE está abierto con un proyecto en emulación online."]
        for pid, offset in self.emuladores:
            lineas.append(f"  emulador pid {pid}: port offset {offset if offset is not None else '?'}")
        return "\n".join(lineas)


def analizar_procesos(procesos) -> EstadoAce:
    """Arma el EstadoAce a partir de dicts con Name, ProcessId y CommandLine."""
    estado = EstadoAce()
    for p in procesos:
        if (p.get("Name") or "").lower() == "aceemulator.exe":
            estado.emuladores.append((p.get("ProcessId"), leer_offset(p.get("CommandLine"))))
        else:
            estado.ace_abierto = True
    return estado


def buscar_ace() -> EstadoAce:
    """Lista los procesos de ACE con PowerShell (solo Windows)."""
    if sys.platform != "win32":
        return EstadoAce(error="la detección automática solo funciona en Windows")
    script = ("Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'Ace*' } | "
              "Select-Object Name, ProcessId, CommandLine | ConvertTo-Json -Compress")
    try:
        salida = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, text=True, timeout=15,
        ).stdout.strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return EstadoAce(error=str(e))
    if not salida:
        return EstadoAce()
    datos = json.loads(salida)
    return analizar_procesos(datos if isinstance(datos, list) else [datos])

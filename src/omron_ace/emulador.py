"""Deteccion de ACE (instalado y abierto) y de su emulador de controlador.

Para hablar con un controlador (real o emulado) hace falta ACE INSTALADO:
la conexion usa su DLL Ace.Communication.dll. Abierto solo hace falta para
el emulador (ACEEmulator.exe).

El emulador solo existe mientras ACE tiene un proyecto en modo emulacion
online. Su port offset va en la linea de comandos del proceso; en ACE 4.8
aparece como "portoffset=1020" (sin guiones) y cambia de una PC a otra.
"""

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field

# Carpeta bin de ACE. Si ACE esta en otra ruta, definir la variable de entorno ACE_BIN.
ACE_BIN = os.environ.get("ACE_BIN", r"C:\Program Files\OMRON\ACE 4.8\bin")
DLL_ACE = os.path.join(ACE_BIN, "Modules", "Ace", "Ace.Communication.dll")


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

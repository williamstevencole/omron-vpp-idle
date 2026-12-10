"""Conexión con Omron ACE: detectar el emulador y hablar con el controlador eV+.

- buscar_ace(): revisa si ACE está abierto y si hay un controlador emulado
  online (ACEEmulator.exe), y lee su port offset de la línea de comandos.
- BackendAce: el mismo contrato que Simulador (ejecutar(linea) -> Resultado),
  pero manda todo al controlador por ace_robot.AceRobot (Ace.Communication.dll).

pythonnet y la DLL de ACE se cargan recién al conectar, así el modo simulador
funciona en una PC sin ACE.
"""

import json
import re
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from .backends import Resultado

# Instrucciones de programa: en el monitor solo corren con DO. Si el usuario
# escribe "MOVE p2", se manda como "DO MOVE p2" (igual que en el simulador).
INSTRUCCIONES_PROGRAMA = {
    "MOVE", "MOVES", "APPRO", "APPROS", "DEPART", "DEPARTS", "READY", "DRIVE",
    "OPEN", "OPENI", "CLOSE", "CLOSEI", "RELAX", "RELAXI", "DELAY", "SIGNAL",
    "BREAK", "ATTACH", "DETACH", "LEFTY", "RIGHTY", "ABOVE", "BELOW",
}

ESTADOS_ROBOT = {  # STATE(1), ver docs/07-referencia-vplus.md
    0: "reiniciando", 1: "error fatal", 2: "potencia apagada", 3: "inicializando",
    4: "listo (manual)", 5: "calibrando", 7: "control de programa",
    8: "sin calibrar", 10: "presione botón de potencia", 11: "presione botón de potencia",
}


# ---------------------------------------------------------------------------
# Detección de ACE y del emulador
# ---------------------------------------------------------------------------
@dataclass
class EstadoAce:
    ace_abierto: bool = False
    emuladores: list = field(default_factory=list)   # [(pid, offset)]
    error: str = ""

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
    procesos = datos if isinstance(datos, list) else [datos]

    estado = EstadoAce()
    for p in procesos:
        nombre = (p.get("Name") or "").lower()
        if nombre == "aceemulator.exe":
            # ACE 4.8 lo pasa como "portoffset=1020"; se acepta también "--portoffset=1020"
            m = re.search(r"(?:^|[\s\"])-*portoffset\s*[= ]\s*(\d+)", p.get("CommandLine") or "", re.I)
            estado.emuladores.append((p.get("ProcessId"), int(m.group(1)) if m else None))
        else:
            estado.ace_abierto = True
    return estado


# ---------------------------------------------------------------------------
# Backend
# ---------------------------------------------------------------------------
def _cargar_ace_robot():
    """Importa ace_robot.py (en la raíz del repo) solo cuando hace falta."""
    raiz = str(Path(__file__).resolve().parent.parent)
    if raiz not in sys.path:
        sys.path.insert(0, raiz)
    try:
        import ace_robot
    except ModuleNotFoundError as e:
        if e.name in ("pythonnet", "clr"):
            raise ConnectionError("Falta pythonnet. Instálalo con: pip install -r requirements.txt") from e
        raise
    except Exception as e:  # noqa: BLE001 - la DLL de ACE lanza excepciones de .NET
        raise ConnectionError(
            f"No pude cargar Ace.Communication.dll ({e}).\n"
            "¿Está instalado ACE 4.8? Si está en otra carpeta, define la variable ACE_BIN "
            "con la ruta de su carpeta bin."
        ) from e
    return ace_robot


class BackendAce:
    """Habla con un controlador eV+ (emulado o real) a través de AceRobot."""

    INTERVALO_POSE = 0.5  # s entre lecturas de posición para la barra de estado

    def __init__(self, ip="127.0.0.1", offset=2020, real=False, robot=1, timeout=15.0):
        self.ip, self.offset, self.real = ip, offset, real
        self.nombre = f"{ip}:{offset}"
        ace_robot = _cargar_ace_robot()
        self.VPlusError = ace_robot.VPlusError

        # OpenEthernet puede quedarse colgado si no hay nadie del otro lado:
        # se conecta en un hilo y se abandona si no responde a tiempo.
        caja = {}

        def abrir():
            try:
                caja["r"] = ace_robot.AceRobot(ip, offset, robot)
            except Exception as e:  # noqa: BLE001
                caja["e"] = e

        hilo = threading.Thread(target=abrir, daemon=True)
        hilo.start()
        hilo.join(timeout)
        if hilo.is_alive():
            raise ConnectionError(f"El controlador en {self.nombre} no respondió en {timeout:g} s.")
        if "e" in caja:
            motivo = str(caja["e"]).strip().splitlines()[0]  # sin el rastro de .NET
            consejo = ("Revisa la IP, la red y el firewall (UDP 1992-1997, TCP 1999)." if real else
                       "¿ACE está online con el proyecto en emulación? ¿Es el offset correcto? (usa /ace)")
            raise ConnectionError(f"No pude conectar a {self.nombre}: {motivo}\n{consejo}")
        self.robot = caja["r"]

        # Estado en caché: la barra de estado se redibuja 2 veces por segundo
        # y no debe hacer consultas al controlador.
        self.velocidad = None
        self.estado = None
        self.pose = None
        self._ultimo_error = ""
        self._vivo = True
        self.refrescar()
        threading.Thread(target=self._vigilar, daemon=True).start()

    # -- estado ---------------------------------------------------------------
    def refrescar(self):
        """Lee estado del robot, velocidad y posición. Cada lectura por separado:
        si una falla (por ejemplo SPEED(1), no verificada en el emulador) las demás siguen."""
        lecturas = {
            "estado": lambda: int(self.robot.eval("state(1)")),
            "velocidad": lambda: self.robot.eval("speed(1)"),  # velocidad del monitor
            "pose": self.robot.where,
        }
        for atributo, leer in lecturas.items():
            try:
                setattr(self, atributo, leer())
            except Exception as e:  # noqa: BLE001 - se refleja en la barra
                self._ultimo_error = str(e)

    def _vigilar(self):
        """Hilo: lee la posición en vivo (y cada tanto el estado) para la barra."""
        n = 0
        while self._vivo:
            time.sleep(self.INTERVALO_POSE)
            try:
                self.pose = self.robot.where()
                n += 1
                if n % 6 == 0:
                    self.estado = int(self.robot.eval("state(1)"))
            except Exception as e:  # noqa: BLE001
                self._ultimo_error = str(e)

    def estado_corto(self) -> str:
        modo = "REAL" if self.real else "EMU"
        partes = [f"ACE {modo} {self.nombre}"]
        if self.estado is not None:
            partes.append(ESTADOS_ROBOT.get(self.estado, f"estado {self.estado}"))
        if self.velocidad is not None:
            partes.append(f"vel:{self.velocidad:g}%")
        if self.pose:
            x, y, z = self.pose[:3]
            partes.append(f"X{x:.1f} Y{y:.1f} Z{z:.1f}")
        return "  ".join(partes)

    @staticmethod
    def fmt_pose(p):
        etiquetas = ["X", "Y", "Z", "y", "p", "r"]
        return "  ".join(f"{e}={v:9.3f}" for e, v in zip(etiquetas, p))

    # -- comandos -------------------------------------------------------------
    def ejecutar(self, linea: str) -> Resultado:
        linea = linea.strip()
        if not linea:
            return Resultado("")
        if linea.upper().startswith(".PROGRAM"):
            return Resultado(
                "Cargar programas al controlador desde el IDLE todavía no está soportado.\n"
                "Crea el programa en el proyecto de ACE (V+ Module) y ejecútalo aquí con EXECUTE nombre.",
                ok=False, tipo="error")
        partes = linea.split(None, 1)
        cmd = partes[0].upper()
        try:
            if cmd == "DO":
                return self._do(partes[1] if len(partes) > 1 else "")
            if cmd in INSTRUCCIONES_PROGRAMA:
                r = self._do(linea)
                if r.ok:
                    r.texto += f"\n(enviado como DO {linea})"
                return r
            if cmd == "EXECUTE":
                return self._execute(linea)
            texto = self.robot.command(linea)
            if cmd == "SPEED":
                self.refrescar()
            error = texto.lstrip().startswith("*")  # V+ marca errores con *...*
            return Resultado(texto, ok=not error, tipo="error" if error else "info")
        except self.VPlusError as e:
            return Resultado(f"Error V+: {e}", ok=False, tipo="error")
        except TimeoutError as e:
            return Resultado(f"Error: {e}", ok=False, tipo="error")
        except Exception as e:  # noqa: BLE001 - errores de .NET / red
            return Resultado(f"Error de comunicación: {e}", ok=False, tipo="error")

    def _do(self, instruccion: str) -> Resultado:
        """DO que espera a que termine y revisa ERROR(0) (AceRobot.do)."""
        if not instruccion:
            return Resultado("Uso: DO instrucción", ok=False, tipo="error")
        self.robot.do(instruccion)
        self.pose = self.robot.where()
        return Resultado(f"{instruccion} -> {self.fmt_pose(self.pose)}", tipo="movimiento")

    def _execute(self, linea: str) -> Resultado:
        """EXECUTE regresa apenas arranca el programa: se espera a que la tarea 0
        termine y se revisa su error, para que la consola sepa cuándo acabó."""
        texto = self.robot.command(linea)
        if texto.lstrip().startswith("*"):
            return Resultado(texto, ok=False, tipo="error")
        self.robot.wait_idle(timeout=24 * 3600)
        err = int(self.robot.eval("error(0)"))
        if err < 0:
            msg = self.robot.link.GetErrorString(err)
            return Resultado(f"El programa terminó con error {err}: {msg}", ok=False, tipo="error")
        self.pose = self.robot.where()
        return Resultado((texto + "\n" if texto else "") + "Programa terminado.", tipo="movimiento")

    # -- acciones de los comandos / ------------------------------------------
    def detener(self):
        """ABORT 0: termina el DO o el programa de la tarea 0."""
        self.robot.stop()

    def panico(self):
        """PANIC: detiene todos los robots de inmediato, sin apagar la potencia."""
        self.robot.command("panic")

    def donde(self):
        return self.robot.where(), self.robot.joints()

    def alcance(self, *coords):
        return self.robot.in_range(*coords)

    def poner_velocidad(self, pct: int):
        self.robot.speed(pct)
        self.velocidad = float(pct)

    def potencia(self, encender: bool) -> str:
        texto = self.robot.command("enable power" if encender else "disable power")
        self.refrescar()
        return texto

    def cerrar(self):
        self._vivo = False
        try:
            self.robot.close()
        except Exception:  # noqa: BLE001
            pass

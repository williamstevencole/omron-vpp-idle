"""Fixtures comunes. RobotFalso imita a omron_ace.robot.AceRobot sin ACE ni pythonnet."""

import sys
import time
import types

import pytest

import omron_ace
from omron_ace.errores import VPlusError


@pytest.fixture(autouse=True)
def _home_temporal(tmp_path, monkeypatch):
    """Ninguna prueba toca el home real: el historial y el registro van a tmp_path."""
    import logging

    from vplus_idle import registro
    from vplus_idle.consola import app

    casa = tmp_path / "home"
    casa.mkdir()
    for var in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(var, str(casa))
    monkeypatch.setenv("VPLUS_IDLE_LOG", str(casa / ".vplus_idle.log"))
    monkeypatch.setenv("VPLUS_IDLE_ACTUALIZAR", "0")      # ninguna prueba consulta GitHub
    monkeypatch.setattr(app, "HISTORIAL", casa / ".vplus_idle_history")
    monkeypatch.setattr(registro, "ARCHIVO", casa / ".vplus_idle.log")
    monkeypatch.setattr(registro, "_configurado", False)
    yield
    log = logging.getLogger("vplus_idle")   # cierra el archivo de registro de esta prueba
    for manejador in list(log.handlers):
        log.removeHandler(manejador)
        manejador.close()


def esperar(condicion, tope=5):
    """Espera hasta que condicion() sea verdadera, mirando cada 10 ms; como mucho `tope`
    segundos. Devuelve el último valor de condicion() (las pruebas lo afirman)."""
    limite = time.monotonic() + tope
    while time.monotonic() < limite:
        if condicion():
            return True
        time.sleep(0.01)
    return condicion()


class LinkFalso:
    def GetErrorString(self, codigo):
        return {-610: "Location out of range"}.get(codigo, "error")


class RobotFalso:
    """Se comporta como el emulador según lo documentado en docs/01 y docs/07."""

    tarea0 = None   # lo que devuelve task0_program(); las pruebas lo cambian en la clase

    def __init__(self, ip="127.0.0.1", port_offset=2020, robot=1, attach=True):
        self.ip, self.port_offset, self.attach = ip, port_offset, attach
        self.pose = [250.0, 0.0, 150.0, 0.0, 180.0, 180.0]
        self.velocidad = 50.0
        self.error = 0
        self.enviados = []
        self.link = LinkFalso()
        self.cerrado = False
        self.programas = {"program0": [".PROGRAM program0()", "        MOVE pick", ".END"]}
        self.modulos_ = {"program0": ["program0"]}
        self.posiciones = {"pick": [196.595, -190.892, 151.47, 0.0, 180.0, -36.806],
                           "lejos": [900.0, 0.0, 150.0, 0.0, 180.0, 0.0]}
        self.corriendo = False
        self.salida = None
        self.jogs = []

    def command(self, texto):
        self.enviados.append(texto)
        u = texto.upper()
        if u.startswith("SPEED"):
            self.velocidad = float(u.split()[1])
            return ""
        if u.startswith("FOO"):
            return "*Unknown command*"
        return f"(respuesta a {texto})"

    def eval(self, expr):
        return {"state(1)": 4.0, "speed(1)": self.velocidad,
                "error(0)": float(self.error), "task(1,0)": 0.0}[expr]

    def do(self, instruccion):
        self.enviados.append(f"do {instruccion}")
        if "9999" in instruccion:
            raise VPlusError(f"{instruccion!r} -> -610 Location out of range")
        self.pose[0] += 10

    def wait_idle(self, timeout=30.0):
        pass

    def take_robot(self, timeout=5.0, kill_stopped=True):
        self.enviados.append("take_robot" if kill_stopped else "take_robot sin kill")

    modo = "COMP mode"   # "Power wait": sin alta potencia, no se puede tomar el robot

    def comp_mode(self):
        return "COMP" in self.modo

    def _modo_robot(self):
        return self.modo

    def robot_state(self):
        return 8 if self.modo == "Not calibrated" else (7 if "COMP" in self.modo else 2)

    def calibrate_and_wait(self, timeout=90.0):
        self.enviados.append("calibrate")
        self.modo = "COMP mode"

    def enable_power_and_wait(self, timeout=30.0):
        self.enviados.append("enable_power")
        self.modo = "COMP mode"

    def task0_program(self):
        return self.tarea0

    def where(self):
        return tuple(self.pose)

    def joints(self):
        return (-44.4, 88.8, 92.5, 44.4)

    TEXTO_ID = ("Controller:  3000-0000000\n             Product Emulator\n"
                "Robot 1:     5430-0 1000-0-0 6\n             i4 350L 180mm Robot.\n"
                "             6.102C9 (Build Date: Nov  5 2025)")

    def ident(self):
        from omron_ace.identidad import leer_id
        return leer_id(self.TEXTO_ID)

    def in_range(self, x, y, z, *orientacion):
        return [] if x < 500 else ["demasiado lejos"]

    def speed(self, pct):
        self.velocidad = float(pct)

    def stop(self):
        self.command("abort 0")

    def modules(self, include_system=False):
        from omron_ace.programas import Modulo
        return [Modulo(n) for n in sorted(self.modulos_)]

    def programs(self, module):
        return list(self.modulos_.get(module, []))

    def program_exists(self, name):
        return name in self.programas

    def read_program(self, name):
        return list(self.programas[name])

    def send_program(self, lines, module=None):
        from omron_ace.programas import nombre_del_programa
        nombre = nombre_del_programa(lines)
        # Como el controlador: guarda aunque haya errores y los marca con "?"
        self.programas[nombre] = [("?" + l[1:]) if "MOVE (" in l else l for l in lines]
        if module:
            for progs in self.modulos_.values():
                if nombre in progs:
                    progs.remove(nombre)
            self.modulos_.setdefault(module, []).append(nombre)
        return [i for i, l in enumerate(self.programas[nombre], 1) if l.startswith("?")]

    # -- posiciones ------------------------------------------------------------
    def locations(self):
        from omron_ace.posiciones import Posicion
        return [Posicion(n, tuple(v)) for n, v in sorted(self.posiciones.items())]

    def here(self, name):
        self.enviados.append(f"do here {name}")
        self.posiciones[name] = list(self.pose)

    def set_location(self, name, *valores):
        self.enviados.append(f"do set {name}")
        self.posiciones[name] = list(valores)

    def location_in_range(self, name):
        return self.in_range(*self.posiciones[name])

    # -- jog continuo (programa idle.jog) ---------------------------------------
    jog_error = None     # si no es None, jog_open lo lanza (como *Robot power off*)
    jog_cae = None       # si no es None, jog_keep lo lanza (el programa se detuvo)

    def jog_open(self):
        if self.jog_error:
            raise VPlusError(self.jog_error)
        self.jogs.append(("open",))

    def jog_move(self, axis, step, speed):
        self.jogs.append(("move", axis, step, speed))

    def jog_keep(self):
        if self.jog_cae:
            raise VPlusError(self.jog_cae)
        self.jogs.append(("keep",))

    def jog_halt(self):
        self.jogs.append(("halt",))

    def jog_close(self):
        self.jogs.append(("close",))
        self.enviados.append("take_robot sin kill")

    # -- programas en ejecución -------------------------------------------------
    def on_output(self, callback):
        self.salida = callback          # las pruebas lo llaman para simular un TYPE

    def execute(self, program, task=0):
        self.enviados.append(f"execute {program}")
        if program == "no_existe":
            raise VPlusError("EXECUTE no_existe: *Undefined program or variable name*")
        self.corriendo = True
        return ""

    def task_running(self, task=0):
        return self.corriendo

    def last_error(self, task=0):
        return (self.error, self.link.GetErrorString(self.error)) if self.error < 0 else None

    def close(self):
        self.cerrado = True


@pytest.fixture
def robot_falso(monkeypatch):
    """Reemplaza omron_ace.robot por un módulo con RobotFalso. Devuelve la lista
    de robots creados, para revisar lo que se les mandó."""
    creados = []

    def fabrica(*args, **kwargs):
        r = RobotFalso(*args, **kwargs)
        creados.append(r)
        return r

    modulo = types.ModuleType("omron_ace.robot")
    modulo.AceRobot, modulo.VPlusError = fabrica, VPlusError
    monkeypatch.setitem(sys.modules, "omron_ace.robot", modulo)
    monkeypatch.setattr(omron_ace, "robot", modulo, raising=False)
    return creados


@pytest.fixture
def backend_ace(robot_falso):
    from vplus_idle.backends import BackendAce

    b = BackendAce("127.0.0.1", 1020)
    yield b
    b.cerrar()

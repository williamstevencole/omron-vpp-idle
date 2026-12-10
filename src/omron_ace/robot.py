"""Conexion minima a un controlador eV+ (o al emulador de Omron ACE) desde Python.

Usa la DLL Ace.Communication.dll que viene con ACE 4.8 (via pythonnet / .NET Framework)
para abrir un enlace ActiveV y mandar comandos de monitor V+ ("do move ...", "where", etc.).
"""
import os
import sys
import threading
import time

import pythonnet

pythonnet.load("netfx")  # ACE es .NET Framework 4.x

# Carpeta bin de ACE. Si ACE esta en otra ruta, definir la variable de entorno ACE_BIN.
ACE_BIN = os.environ.get("ACE_BIN", r"C:\Program Files\OMRON\ACE 4.8\bin")
sys.path += [ACE_BIN, ACE_BIN + r"\Modules\Ace"]

import clr  # noqa: E402

clr.AddReference("Ace.Communication")
from Ace.Communication.Services.Link import ActiveVLink  # noqa: E402


class VPlusError(RuntimeError):
    pass


# Bits 13+ del valor de INRANGE (los bits 1-12 son "la articulacion N limita")
INRANGE_BITS = {
    4096: "colision detectada",
    8192: "demasiado cerca de la base",
    16384: "demasiado lejos",
    32768: "limita un motor (no la articulacion)",
    65536: "orientacion fuera de rango (Quattro)",
    131072: "no hay solucion cinematica",
}


class AceRobot:
    def __init__(self, ip="127.0.0.1", port_offset=2020, robot=1):
        """port_offset: el emulador de ACE usa un offset (mira --portoffset del proceso
        ACEEmulator.exe; en esta PC es 2020). Para un controlador real es 0."""
        self.robot = robot
        # Un solo comando a la vez por el enlace: permite leer la posicion desde otro
        # hilo (por ejemplo, una interfaz) mientras se espera a que termine un movimiento.
        self._lock = threading.RLock()
        self.link = ActiveVLink()
        self.link.OpenEthernet(ip, port_offset)
        # El robot tiene que estar "attached" a la tarea del monitor (tarea 0) para moverse con DO.
        self.do("attach")

    # --- bajo nivel ---------------------------------------------------------
    def command(self, text):
        """Manda un comando de monitor V+ y devuelve lo que imprime."""
        with self._lock:
            rc, out = self.link.SendString(text, "")
            if rc < 0:
                raise VPlusError(f"{text!r} -> {rc} {self.link.GetErrorString(rc)}")
        return (out or "").strip()

    def eval(self, expr):
        """Evalua una expresion real de V+ (ej. 'state(2)') y devuelve float."""
        return float(self.command(f"listr {expr}"))

    def do(self, statement, timeout=60.0):
        """Ejecuta una instruccion V+ con DO, espera a que termine y lanza VPlusError si fallo."""
        self.command(f"do {statement}")
        self.wait_idle(timeout)
        err = int(self.eval("error(0)"))  # ultimo error de la tarea 0 (0 = sin error)
        if err < 0:
            msg = self.link.GetErrorString(err)
            if -1099 <= err <= -1000:
                # Errores de servo: error(0,1) es una mascara de bits con las articulaciones/motores
                mask = int(self.eval("error(0,1)"))
                msg += " " + ",".join(str(i + 1) for i in range(12) if mask >> i & 1)
            raise VPlusError(f"{statement!r} -> {err} {msg}")

    def wait_idle(self, timeout=30.0):
        """Espera a que la tarea 0 (donde corren los DO) termine."""
        t0 = time.time()
        while self.eval("task(1,0)") != 0:  # 0 = inactiva, 4 = ejecutando
            if time.time() - t0 > timeout:
                raise TimeoutError("el movimiento no termino a tiempo")
            time.sleep(0.05)

    # --- alto nivel ---------------------------------------------------------
    def where(self):
        """(x, y, z, yaw, pitch, roll) en mm/grados."""
        with self._lock:
            return tuple(float(v) for v in self.link.WhereWorld(self.robot).ToString().split())

    def joints(self):
        with self._lock:
            return tuple(float(v) for v in self.link.WhereJoint(self.robot).ToString().split(","))

    def in_range(self, x, y, z, yaw=0.0, pitch=180.0, roll=180.0):
        """Revisa con INRANGE si el robot puede llegar a un punto, SIN moverlo.
        Devuelve una lista de motivos; vacia = alcanzable."""
        code = int(self.eval(f"inrange(trans({x},{y},{z},{yaw},{pitch},{roll}))"))
        motivos = [f"articulacion {i + 1} en su limite" for i in range(12) if code >> i & 1]
        for bit, texto in INRANGE_BITS.items():
            if code & bit:
                motivos.append(texto)
        return motivos

    def move(self, x, y, z, yaw=0.0, pitch=180.0, roll=180.0, straight=False):
        """Mueve el efector a una posicion cartesiana (MOVE articulado o MOVES en linea recta)."""
        instr = "moves" if straight else "move"
        self.do(f"{instr} trans({x},{y},{z},{yaw},{pitch},{roll})")
        return self.where()

    def move_joints(self, *j):
        """Mueve a valores articulares (grados / mm para el eje Z)."""
        self.do(f"move #ppoint({','.join(str(v) for v in j)})")
        return self.joints()

    def speed(self, percent):
        """Velocidad del monitor (1-100 %)."""
        self.command(f"speed {percent}")

    def stop(self):
        """Termina lo que corre en la tarea 0 (ABORT 0). El robot se detiene al terminar
        el movimiento actual. Para parar de inmediato: command("panic")."""
        self.command("abort 0")

    def close(self):
        with self._lock:
            self.link.Close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

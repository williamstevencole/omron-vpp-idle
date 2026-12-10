"""BackendAce: el mismo contrato que Simulador (ejecutar(linea) -> Resultado),
pero manda todo al controlador eV+ por omron_ace.AceRobot (Ace.Communication.dll).

Si el usuario escribe una instrucción de programa ("MOVE p2"), se manda como
"DO MOVE p2" (igual que en el simulador).

pythonnet y la DLL de ACE se cargan recién al conectar, así el modo simulador
funciona en una PC sin ACE.
"""

import threading

from omron_ace.errores import VPlusError
from omron_ace.programas import nombre_del_programa
from omron_ace.vplus import ESTADOS_ROBOT, INSTRUCCIONES_PROGRAMA

from .base import Resultado


def _cargar_ace_robot():
    """Importa omron_ace.robot (pythonnet + DLL de ACE) solo cuando hace falta."""
    try:
        from omron_ace import robot as ace_robot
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

    def __init__(self, ip="127.0.0.1", offset=2020, real=False, robot=1, timeout=15.0, tomar=True):
        """tomar=False conecta sin tomar el robot: quien conecta revisa antes
        programa_en_tarea0() y luego llama a tomar_robot()."""
        self.ip, self.offset, self.real = ip, offset, real
        self.nombre = f"{ip}:{offset}"
        ace_robot = _cargar_ace_robot()

        # OpenEthernet puede quedarse colgado si no hay nadie del otro lado:
        # se conecta en un hilo y se abandona si no responde a tiempo.
        caja = {}

        def abrir():
            try:
                caja["r"] = ace_robot.AceRobot(ip, offset, robot, attach=tomar)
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
        self._parar = threading.Event()
        self.refrescar()
        self._vigia = threading.Thread(target=self._vigilar, daemon=True)
        self._vigia.start()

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
        while not self._parar.wait(self.INTERVALO_POSE):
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
            return self._guardar_bloque(linea)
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
        except VPlusError as e:
            return Resultado(f"Error V+: {e}", ok=False, tipo="error")
        except TimeoutError as e:
            return Resultado(f"Error: {e}", ok=False, tipo="error")
        except Exception as e:  # noqa: BLE001 - errores de .NET / red
            return Resultado(f"Error de comunicación: {e}", ok=False, tipo="error")

    def _guardar_bloque(self, bloque: str) -> Resultado:
        """Un .PROGRAM ... .END escrito en la consola va a la memoria del controlador."""
        lineas = bloque.splitlines()
        try:
            nombre = nombre_del_programa(lineas)
            errores = self.guardar_programa(lineas)
        except (ValueError, VPlusError) as e:
            return Resultado(f"No se guardó: {e}", ok=False, tipo="error")
        if errores:
            return Resultado(f"Programa {nombre} guardado en el controlador, con errores de sintaxis en "
                             f"la línea {', '.join(map(str, errores))}. Ábrelo con /programa {nombre}",
                             ok=False, tipo="error")
        return Resultado(f"Programa {nombre} guardado en el controlador. Ejecútalo con EXECUTE {nombre}")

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
        try:
            self.robot.wait_idle(timeout=24 * 3600)
            err = int(self.robot.eval("error(0)"))
        finally:
            # Terminado o detenido con ABORT, el programa queda en la pila de la tarea 0
            # con el robot: hay que recuperarlo para que DO y el próximo /conectar sirvan.
            self.robot.take_robot()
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

    # -- programas (backends.base.ConProgramas) ------------------------------
    def modulos(self) -> dict:
        return {m.nombre: self.robot.programs(m.nombre) for m in self.robot.modules()}

    def leer_programa(self, nombre: str):
        return self.robot.read_program(nombre) if self.robot.program_exists(nombre) else None

    def guardar_programa(self, lineas, modulo=None) -> list:
        return self.robot.send_program(lineas, module=modulo)

    def donde(self):
        return self.robot.where(), self.robot.joints()

    def alcance(self, *coords):
        return self.robot.in_range(*coords)

    def poner_velocidad(self, pct: int):
        self.robot.speed(pct)
        self.velocidad = float(pct)

    def programa_en_tarea0(self):
        """(estado, programa) de lo que ocupa la tarea 0, o None."""
        return self.robot.task0_program()

    def tomar_robot(self, descartar_detenido=True):
        """ATTACH en la tarea 0; con descartar_detenido, antes saca un programa detenido (KILL 0)."""
        self.robot.take_robot(kill_stopped=descartar_detenido)

    def potencia(self, encender: bool) -> str:
        texto = self.robot.command("enable power" if encender else "disable power")
        self.refrescar()
        return texto

    def cerrar(self):
        # Primero se detiene el hilo de la barra y se espera; después se cierra el
        # enlace. Así ningún hilo queda llamando a la DLL cuando Python se apaga.
        self._parar.set()
        self._vigia.join(timeout=2 * self.INTERVALO_POSE + 1)
        try:
            self.robot.close()
        except Exception:  # noqa: BLE001
            pass

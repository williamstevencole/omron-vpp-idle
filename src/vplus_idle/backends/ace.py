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
        self.juntas = ()
        self._ultimo_error = ""
        self._parar = threading.Event()
        # Tiempo real: quien abre la consola cambia estos ganchos.
        self.al_imprimir = None     # al_imprimir(tarea, texto): lo que imprime un programa (TYPE)
        self.al_terminar = None     # al_terminar(Resultado): terminó el programa de /correr
        self.en_fondo = None        # nombre del programa corriendo con /correr
        try:
            self.robot.on_output(self._salida_programa)
        except Exception as e:  # noqa: BLE001 - sin salida en vivo, lo demás funciona
            self._ultimo_error = str(e)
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
        """Hilo: lee la posición en vivo (y cada tanto el estado) para la barra,
        y avisa cuando termina el programa de /correr."""
        n = 0
        while not self._parar.wait(self.INTERVALO_POSE):
            try:
                self.pose = self.robot.where()
                n += 1
                if n % 6 == 0:
                    self.estado = int(self.robot.eval("state(1)"))
                if self.en_fondo and not self.robot.task_running(0):
                    self._fin_de_fondo()
            except Exception as e:  # noqa: BLE001
                self._ultimo_error = str(e)

    def _salida_programa(self, tarea, texto):
        """Evento de la DLL (otro hilo): un programa imprimió con TYPE."""
        if self._parar.is_set():
            return
        texto = (texto or "").rstrip("\r\n")
        if texto and self.al_imprimir:
            try:
                self.al_imprimir(tarea, texto)
            except Exception:  # noqa: BLE001 - nunca dejar caer el hilo de .NET
                pass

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
        if self.en_fondo and (cmd in ("DO", "EXECUTE") or cmd in INSTRUCCIONES_PROGRAMA):
            return Resultado(f"{self.en_fondo} está corriendo en la tarea 0: espera a que termine "
                             "o detenlo con /parar. Mientras tanto puedes usar WHERE, STATUS, LISTL...",
                             ok=False, tipo="error")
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
        termine y se revisa su error, para que la consola sepa cuándo acabó.
        Lo que el programa imprime llega mientras tanto por al_imprimir."""
        texto = self.robot.command(linea)
        if texto.lstrip().startswith("*"):
            return Resultado(texto, ok=False, tipo="error")
        try:
            self.robot.wait_idle(timeout=24 * 3600)
        finally:
            resultado = self._recuperar_tarea0(linea.split(None, 1)[-1])
        if resultado.ok and texto:
            resultado.texto = texto + "\n" + resultado.texto
        return resultado

    def _recuperar_tarea0(self, programa) -> Resultado:
        """Después de un programa: lee su error y recupera el robot. Terminado o detenido
        con ABORT, el programa queda en la pila de la tarea 0 con el robot; hay que
        sacarlo para que DO y el próximo /conectar sirvan."""
        try:
            error = self.robot.last_error(0)
        finally:
            self.robot.take_robot()
        if error:
            return Resultado(f"{programa} terminó con error {error[0]}: {error[1]}", ok=False, tipo="error")
        self.pose = self.robot.where()
        return Resultado(f"Programa {programa} terminado.", tipo="movimiento")

    # -- /correr: un programa en segundo plano ------------------------------
    def correr_en_fondo(self, programa: str) -> Resultado:
        """Arranca el programa en la tarea 0 y regresa sin esperar: la consola queda libre
        para comandos de monitor (WHERE, STATUS, LISTL). El hilo de la barra avisa al
        terminar con al_terminar(Resultado)."""
        if self.en_fondo:
            return Resultado(f"Ya está corriendo {self.en_fondo}. Detenlo con /parar.", ok=False, tipo="error")
        try:
            self.robot.execute(programa)
        except VPlusError as e:
            return Resultado(f"Error V+: {e}", ok=False, tipo="error")
        self.en_fondo = programa
        return Resultado(f"{programa} corriendo en segundo plano. La consola sigue libre: "
                         "WHERE, STATUS, LISTL... /parar lo detiene.")

    def _fin_de_fondo(self):
        programa, self.en_fondo = self.en_fondo, None
        try:
            resultado = self._recuperar_tarea0(programa)
        except Exception as e:  # noqa: BLE001
            resultado = Resultado(f"{programa} terminó, pero no pude recuperar el robot: {e}",
                                  ok=False, tipo="error")
        if self.al_terminar:
            try:
                self.al_terminar(resultado)
            except Exception:  # noqa: BLE001
                pass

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

    # -- posiciones (backends.base.ConPosiciones) ----------------------------
    def posiciones(self) -> list:
        return self.robot.locations()

    def alcance_de(self, nombre):
        return self.robot.location_in_range(nombre)

    def guardar_posicion(self, nombre):
        self.robot.here(nombre)

    def definir_posicion(self, nombre, valores):
        self.robot.set_location(nombre, *valores)

    # -- jog continuo (backends.base.ConJogContinuo) ------------------------
    EJES_JOG = {"dx": 1, "dy": 2, "dz": 3, "droll": 6}

    def leer_juntas(self):
        self.juntas = tuple(self.robot.joints())
        return self.juntas

    def jog_mover(self, eje, signo, velocidad):
        """Mientras se llame seguido, el robot se mueve a 'velocidad' % de la velocidad
        manual. eje: "j1".."j6" (una articulación) o dx, dy, dz, droll (mundo). La
        primera llamada (o un cambio de eje) arranca el jog; las siguientes lo mantienen
        vivo."""
        if not getattr(self, "_jog_sesion", False):
            # JOG no funciona con el robot tomado por una tarea (*Robot interlocked*):
            # se suelta de la tarea 0 y jog_terminar() lo vuelve a tomar.
            self.robot.do("detach")
            self._jog_sesion = True
        clave = (eje, signo, velocidad)
        try:
            if getattr(self, "_jog", None) != clave:
                self._jog = None
                if eje.startswith("j"):
                    modo, eje_jog = self.robot.JOG_JOINT, int(eje[1:])
                else:
                    modo, eje_jog = self.robot.JOG_WORLD, self.EJES_JOG[eje]
                pose = self.robot.jog_start(eje_jog, signo * velocidad, mode=modo)
                # Si el controlador ignoró el JOG, sigue en modo COMP (probado con un
                # robot real: JOG respondió sin error y STATE(3) siguió en 5).
                if int(self.robot.eval("state(3)")) == self.robot.JOG_COMP:
                    raise VPlusError("el controlador ignoró JOG (sigue en control de programa, "
                                     "STATE(3)=5)")
                self._jog = clave
            else:
                pose = self.robot.jog_continue()
        except Exception:
            self._jog = None
            raise
        if pose:
            self.pose = pose
        self.leer_juntas()
        return self.pose

    def jog_detener(self):
        if getattr(self, "_jog", None) is None:
            return
        self._jog = None
        self.robot.jog_stop()

    def jog_terminar(self):
        """Al salir de /jog: para, vuelve al modo COMP y toma el robot otra vez para DO."""
        if not getattr(self, "_jog_sesion", False):
            return
        self._jog_sesion = False
        try:
            self._jog = True        # fuerza jog_stop: vuelve al modo COMP aunque ya estuviera parado
            self.jog_detener()
        finally:
            self.robot.take_robot(kill_stopped=False)
            self.pose = self.robot.where()

    def mover_articulacion(self, junta, cambio):
        """Jog en pasos: mueve una sola articulación (DRIVE), en grados o mm."""
        self.robot.do(f"drive {junta}, {cambio:g}, 100")
        self.pose = self.robot.where()
        return self.leer_juntas()

    def mover_relativo(self, dx=0.0, dy=0.0, dz=0.0, droll=0.0):
        """Jog: línea recta (MOVES) desde la posición actual. Devuelve la nueva posición."""
        x, y, z, yaw, pitch, roll = self.robot.where()
        self.robot.do(f"moves trans({x + dx:.3f},{y + dy:.3f},{z + dz:.3f},{yaw:.3f},{pitch:.3f},{roll + droll:.3f})")
        self.pose = self.robot.where()
        return self.pose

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

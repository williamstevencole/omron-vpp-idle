"""BackendAce: el mismo contrato que Simulador (ejecutar(linea) -> Resultado),
pero manda todo al controlador eV+ por omron_ace.AceRobot (Ace.Communication.dll).

Si el usuario escribe una instrucción de programa ("MOVE p2"), se manda como
"DO MOVE p2" (igual que en el simulador).

pythonnet y la DLL de ACE se cargan recién al conectar, así el modo simulador
funciona en una PC sin ACE.
"""

import logging
import threading
import time

from omron_ace.errores import VPlusError
from omron_ace.identidad import IdRobot, articulaciones, con_limites_leidos, limites_de_catalogo, tipo_de_robot
from omron_ace.programas import nombre_del_programa
from omron_ace.vplus import ESTADOS_ROBOT, INSTRUCCIONES_PROGRAMA

from .base import BackendBase, Capacidad, EstadoEnlace, FichaRobot, Resultado

_log = logging.getLogger("vplus_idle.ace")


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


def _cerrar_abandonada(robot, nombre):
    """Cierra una conexión que llegó tarde (la consola ya se había rendido). Nunca lanza."""
    _log.warning("La conexión a %s llegó después del tiempo de espera: se cierra.", nombre)
    try:
        robot.close()
    except Exception:  # noqa: BLE001 - la DLL de ACE lanza excepciones de .NET
        _log.exception("No pude cerrar la conexión abandonada a %s", nombre)


class BackendAce(BackendBase):
    """Habla con un controlador eV+ (emulado o real) a través de AceRobot."""

    capacidades = frozenset({
        Capacidad.CONTROLADOR, Capacidad.PROGRAMAS, Capacidad.MODULOS, Capacidad.POSICIONES,
        Capacidad.JOG_MUNDO, Capacidad.JOG_ARTICULAR, Capacidad.JOG_CONTINUO,
        Capacidad.ALCANCE, Capacidad.DETENER, Capacidad.PANICO, Capacidad.FONDO,
    })
    INTERVALO_POSE = 0.5  # s entre lecturas de posición para la barra de estado

    def __init__(self, ip="127.0.0.1", offset=2020, real=False, robot=1, timeout=15.0, tomar=True):
        """tomar=False conecta sin tomar el robot: quien conecta revisa antes
        programa_en_tarea0() y luego llama a tomar_robot()."""
        self.ip, self.offset, self.real = ip, offset, real
        self.nombre = f"{ip}:{offset}"
        ace_robot = _cargar_ace_robot()

        # OpenEthernet puede quedarse colgado si no hay nadie del otro lado:
        # se conecta en un hilo y se abandona si no responde a tiempo. Si el hilo
        # termina después de abandonado, cierra él mismo la conexión: nadie la va a
        # usar y, abierta, podría quedarse con el robot real.
        caja = {}
        cerrojo = threading.Lock()
        nombre = self.nombre

        def abrir():
            try:
                r = ace_robot.AceRobot(ip, offset, robot, attach=tomar)
            except Exception as e:  # noqa: BLE001
                with cerrojo:
                    caja["e"] = e
                return
            with cerrojo:
                if not caja.get("abandonada"):
                    caja["r"] = r
                    return
            _cerrar_abandonada(r, nombre)

        hilo = threading.Thread(target=abrir, daemon=True, name=f"conectar {nombre}")
        hilo.start()
        hilo.join(timeout)
        with cerrojo:
            if "r" not in caja and "e" not in caja:
                caja["abandonada"] = True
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
        # Salud del enlace (estado_enlace): cuándo fue la última lectura buena de la
        # posición y con qué falló la última mala.
        self._ultima_lectura = None     # time.monotonic()
        self._error_lectura = ""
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
        self.id_robot = self._identificar()
        # Primero los límites de catálogo; el hilo de vigilancia los reemplaza con los
        # del controlador (leer_limites) antes de empezar a refrescar.
        self.articulaciones = articulaciones(self.id_robot.robot, len(self.juntas))
        self.origen_limites = ("de catálogo, aproximados" if limites_de_catalogo(self.id_robot.robot)
                               else "")
        self.limites_leidos = threading.Event()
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
            "juntas": lambda: tuple(self.robot.joints()),
        }
        posicion_ok = True
        for atributo, leer in lecturas.items():
            try:
                setattr(self, atributo, leer())
            except Exception as e:  # noqa: BLE001 - se refleja en la barra
                self._ultimo_error = str(e)
                if atributo in ("pose", "juntas"):
                    posicion_ok = False
                    self._fallo_lectura(e)
        if posicion_ok:
            self._lectura_ok()

    # -- salud del enlace ----------------------------------------------------
    def _lectura_ok(self):
        self._ultima_lectura = time.monotonic()
        self._error_lectura = ""

    def _fallo_lectura(self, e):
        self._error_lectura = (str(e).strip().splitlines() or [type(e).__name__])[0]

    @property
    def ultimo_error(self) -> str:
        """El último error de cualquier lectura o consulta en segundo plano ("" = ninguno)."""
        return self._ultimo_error

    @property
    def ultima_lectura(self):
        """time.monotonic() de la última lectura buena de la posición, o None."""
        return self._ultima_lectura

    @property
    def estado_enlace(self) -> EstadoEnlace:
        """Si la posición en caché está al día: el panel y la franja la muestran
        como vieja si la última lectura falló o hace rato que no hay una buena."""
        ultima = self._ultima_lectura
        hace = None if ultima is None else max(0.0, time.monotonic() - ultima)
        return EstadoEnlace(error=self._error_lectura, hace=hace)

    def _vigilar(self):
        """Hilo: lee la posición en vivo (y cada tanto el estado) para la barra,
        y avisa cuando termina el programa de /correr."""
        self.leer_limites()
        n = 0
        while not self._parar.wait(self.INTERVALO_POSE):
            try:
                self.pose = self.robot.where()
                self.juntas = tuple(self.robot.joints())
                self._lectura_ok()
            except Exception as e:  # noqa: BLE001 - el panel lo muestra como datos viejos
                self._ultimo_error = str(e)
                self._fallo_lectura(e)
                continue
            try:
                n += 1
                if n % 6 == 0:
                    self.estado = int(self.robot.eval("state(1)"))
                if self.en_fondo and not self.robot.task_running(0):
                    self._fin_de_fondo()
            except Exception as e:  # noqa: BLE001
                self._ultimo_error = str(e)

    def leer_limites(self):
        """Límites de software de las articulaciones, del controlador (AceRobot.joint_limits,
        con INRANGE). Una sola vez, al conectar: son ~150 consultas. Si falla, quedan los
        de catálogo."""
        try:
            leidos = self.robot.joint_limits()
            if any(lim is not None for par in leidos for lim in par):
                self.articulaciones = con_limites_leidos(self.articulaciones, leidos)
                self.origen_limites = "leídos del controlador (INRANGE)"
        except Exception as e:  # noqa: BLE001 - sin límites del controlador, sigue el catálogo
            self._ultimo_error = str(e)
        finally:
            self.limites_leidos.set()

    def _identificar(self):
        """ID del controlador. Si falla, la consola sigue: la ficha muestra '?'."""
        try:
            return self.robot.ident()
        except Exception as e:  # noqa: BLE001
            self._ultimo_error = str(e)
            return IdRobot()

    def ficha(self) -> FichaRobot:
        """Lo que muestra /robot. Usa los valores en caché (refrescar() los actualiza)."""
        i = self.id_robot
        return FichaRobot(
            conexion="ROBOT REAL" if self.real else "Emulador de ACE",
            direccion=self.nombre,
            modelo=i.robot or "?",
            tipo=tipo_de_robot(i.robot, len(self.juntas)),
            codigo=i.codigo_robot,
            controlador=" · ".join(x for x in (i.controlador, i.serie_controlador) if x) or "?",
            version=i.version,
            estado=ESTADOS_ROBOT.get(self.estado, f"estado {self.estado}") if self.estado is not None else "?",
            velocidad=self.velocidad,
            pose=tuple(self.pose or ()),
            juntas=tuple(self.juntas),
            articulaciones=self.articulaciones,
            origen_limites=self.origen_limites,
        )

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
    def donde_programas(self, modulo=None) -> str:
        return f"ACE · módulo {modulo}"

    def titulo_programas(self) -> str:
        return "V+ Modules del controlador"

    def modulos(self) -> dict:
        return {m.nombre: self.robot.programs(m.nombre) for m in self.robot.modules()}

    def leer_programa(self, nombre: str):
        return self.robot.read_program(nombre) if self.robot.program_exists(nombre) else None

    def guardar_programa(self, lineas, modulo=None) -> list:
        return self.robot.send_program(lineas, module=modulo)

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
    # Programa idle.jog en el controlador (omron_ace.jog): encadena movimientos
    # cortos mientras la consola lo mantiene vivo.
    EJES_JOG = {"dx": 11, "dy": 12, "dz": 13, "droll": 16}

    def leer_juntas(self):
        self.juntas = tuple(self.robot.joints())
        self._lectura_ok()
        return self.juntas

    def leer_posicion(self):
        """Pose y articulaciones de ahora, sin esperar al hilo de vigilancia."""
        self.pose = self.robot.where()
        self.leer_juntas()

    @staticmethod
    def paso_jog(eje, velocidad):
        """Tamaño de cada movimiento corto. Con tramos muy cortos el robot no alcanza a
        acelerar y el jog se siente lento (visto con un Viper: 1° a 25 %); con tramos
        largos tarda más en parar al soltar (termina el tramo en curso)."""
        if eje in ("dx", "dy", "dz"):
            return min(30.0, max(6.0, velocidad * 0.6))   # mm: 10 % → 6; 50 % → 30 (tope)
        return min(8.0, max(2.0, velocidad / 5))          # grados: 10 % → 2; 40 % o más → 8 (tope)

    def jog_mover(self, eje, signo, velocidad):
        """Mientras se llame seguido, el robot se mueve en 'eje' ("j1".."j6" o dx, dy,
        dz, droll) a 'velocidad' % de la velocidad del monitor. Devuelve la posición."""
        if not getattr(self, "_jog_sesion", False):
            self._jog_sesion = True                # aunque falle a la mitad, jog_terminar limpia
            self.robot.jog_open()                  # suelta la tarea 0 y arranca idle.jog
        clave = (eje, signo, velocidad)
        try:
            if getattr(self, "_jog", None) != clave:
                self._jog = None
                eje_jog = int(eje[1:]) if eje.startswith("j") else self.EJES_JOG[eje]
                self.robot.jog_move(eje_jog, signo * self.paso_jog(eje, velocidad), velocidad)
                self._jog = clave
            else:
                self.robot.jog_keep()
        except Exception:
            self._jog = None
            raise
        self.pose = self.robot.where()
        self.leer_juntas()
        return self.pose

    def jog_detener(self):
        if getattr(self, "_jog", None) is None:
            return
        self._jog = None
        self.robot.jog_halt()

    def jog_terminar(self):
        """Al salir de /jog: termina idle.jog y toma el robot otra vez para DO."""
        if not getattr(self, "_jog_sesion", False):
            return
        self._jog_sesion = False
        self._jog = None
        try:
            self.robot.jog_close()
        finally:
            self.pose = self.robot.where()
            self.leer_juntas()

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

    def poner_potencia(self, encender: bool) -> str:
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

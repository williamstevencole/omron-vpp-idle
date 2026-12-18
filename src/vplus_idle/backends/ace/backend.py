"""BackendAce: el mismo contrato que Simulador (ejecutar(linea) -> Resultado),
pero manda todo al controlador eV+ por omron_ace.AceRobot (Ace.Communication.dll).

Si el usuario escribe una instrucción de programa ("MOVE p2"), se manda como
"DO MOVE p2" (igual que en el simulador).

Aquí están la conexión, los comandos y los programas; lo que se lee en segundo plano
está en lectura.py y el jog en jog.py.
"""

import threading

from omron_ace.errores import VPlusError
from omron_ace.identidad import IdRobot, articulaciones, limites_de_catalogo, tipo_de_robot
from omron_ace.programas import nombre_del_programa
from omron_ace.vplus import ESTADOS_ROBOT, INSTRUCCIONES_PROGRAMA

from ..base import BackendBase, Capacidad, FichaRobot, Resultado
from .conexion import conectar
from .jog import JogAce
from .lectura import LecturaAce


class BackendAce(LecturaAce, JogAce, BackendBase):
    """Habla con un controlador eV+ (emulado o real) a través de AceRobot."""

    capacidades = frozenset({
        Capacidad.CONTROLADOR, Capacidad.PROGRAMAS, Capacidad.MODULOS, Capacidad.POSICIONES,
        Capacidad.JOG_MUNDO, Capacidad.JOG_ARTICULAR, Capacidad.JOG_CONTINUO,
        Capacidad.ALCANCE, Capacidad.DETENER, Capacidad.PANICO, Capacidad.FONDO,
    })

    def __init__(self, ip="127.0.0.1", offset=2020, real=False, robot=1, timeout=15.0, tomar=True):
        """tomar=False conecta sin tomar el robot: quien conecta revisa antes
        programa_en_tarea0() y luego llama a tomar_robot()."""
        self.ip, self.offset, self.real = ip, offset, real
        self.nombre = f"{ip}:{offset}"
        self.robot = conectar(ip, offset, robot, tomar, timeout, real)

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

    # -- robot ------------------------------------------------------------------
    def alcance(self, *coords):
        return self.robot.in_range(*coords)

    def poner_velocidad(self, pct: int):
        self.robot.speed(pct)
        self.velocidad = float(pct)

    def programa_en_tarea0(self):
        """(estado, programa) de lo que ocupa la tarea 0, o None."""
        return self.robot.task0_program()

    def en_modo_comp(self):
        """Si se puede tomar el robot: con alta potencia y el pendant en COMP."""
        return self.robot.comp_mode()

    def modo_robot(self):
        """Lo que dice STATUS del robot: "COMP mode", "Power wait"..."""
        return self.robot._modo_robot()

    def falta_calibrar(self):
        """Con alta potencia pero sin calibrar (STATE(1) = 8): hay que CALIBRATE."""
        return self.robot.robot_state() == 8

    def calibrar(self):
        """CALIBRATE y espera el modo COMP (VPlusError con el motivo si no llega)."""
        self.robot.calibrate_and_wait()

    def encender_alta_potencia(self):
        """ENABLE POWER y espera el modo COMP (VPlusError con el motivo si no llega)."""
        self.robot.enable_power_and_wait()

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

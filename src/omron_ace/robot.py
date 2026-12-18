"""Conexion minima a un controlador eV+ (o al emulador de Omron ACE) desde Python.

Usa la DLL Ace.Communication.dll que viene con Omron ACE (4.7, 4.8, ...)
(via pythonnet / .NET Framework) para abrir un enlace ActiveV y mandar
comandos de monitor V+ ("do move ...", "where", etc.).
"""
import sys
import threading
import time

import pythonnet

pythonnet.load("netfx")  # ACE es .NET Framework 4.x

from .emulador import ACE_BIN  # noqa: E402 - la ruta se puede cambiar con la variable ACE_BIN

sys.path += [ACE_BIN, ACE_BIN + r"\Modules\Ace"]

import clr  # noqa: E402

clr.AddReference("Ace.Communication")
from Ace.Communication.Services.Link import ActiveVLink  # noqa: E402

from . import jog  # noqa: E402
from .errores import VPlusError  # noqa: E402,F401 - se reexporta para quien importe de aqui
from .identidad import leer_id  # noqa: E402
from .posiciones import leer_listl  # noqa: E402
from .programas import leer_mdirectory, lineas_con_error, nombre_del_programa, nombre_sin_firma  # noqa: E402
from .vplus import motivos_inrange, programa_en_tarea  # noqa: E402


class AceRobot:
    def __init__(self, ip="127.0.0.1", port_offset=2020, robot=1, attach=True):
        """port_offset: el emulador de ACE usa un offset (portoffset=NNNN en la linea de
        comandos de ACEEmulator.exe; ver omron_ace.emulador). Para un controlador real es 0.
        attach=False conecta sin tomar el robot: para revisar antes task0_program() y
        llamar despues a take_robot()."""
        self.robot = robot
        # Un solo comando a la vez por el enlace: permite leer la posicion desde otro
        # hilo (por ejemplo, una interfaz) mientras se espera a que termine un movimiento.
        self._lock = threading.RLock()
        self._do_lock = threading.RLock()   # un DO a la vez: la tarea 0 no acepta dos (-311)
        self._closed = False
        self.link = ActiveVLink()
        self.link.OpenEthernet(ip, port_offset)
        # El robot tiene que estar "attached" a la tarea del monitor (tarea 0) para moverse con DO.
        if attach:
            self.take_robot()

    # --- bajo nivel ---------------------------------------------------------
    def _check_open(self):
        """Despues de close() no se toca la DLL: un hilo que siguiera llamandola
        mientras Python se apaga tumba el proceso con una excepcion de .NET."""
        if self._closed:
            raise VPlusError("La conexión con el controlador está cerrada")

    def command(self, text):
        """Manda un comando de monitor V+ y devuelve lo que imprime."""
        with self._lock:
            self._check_open()
            rc, out = self.link.SendString(text, "")
            if rc < 0:
                raise VPlusError(f"{text!r} -> {rc} {self.link.GetErrorString(rc)}")
        return (out or "").strip()

    def eval(self, expr):
        """Evalua una expresion real de V+ (ej. 'state(2)') y devuelve float."""
        return float(self.command(f"listr {expr}"))

    def do(self, statement, timeout=60.0):
        """Ejecuta una instruccion V+ con DO, espera a que termine y lanza VPlusError si fallo.

        Un DO a la vez, y solo con la tarea 0 libre: si no, el controlador responde
        -311 Invalid when program task active (visto con un robot real)."""
        with self._do_lock:
            t0 = time.time()
            while self.task_running(0):         # un DO anterior que todavia no termina
                if time.time() - t0 > 2.0:
                    raise VPlusError(f"{statement!r}: la tarea 0 esta ejecutando un programa")
                time.sleep(0.02)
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

    def take_robot(self, timeout=5.0, kill_stopped=True):
        """Deja la tarea 0 lista para DO y toma el robot (ATTACH).

        Un programa detenido con ABORT sigue en la pila de la tarea 0 y conserva el
        robot: un "do attach" se quedaria esperando para siempre (probado en el
        emulador). Con kill_stopped, primero se saca con KILL 0, que solo funciona si
        la tarea no esta ejecutando: un programa que corre no se toca. En un robot de
        produccion ese programa puede estar pausado a proposito: revisar antes con
        task0_program()."""
        self._soltar_jog_abandonado()
        if kill_stopped:
            self._kill0()
        try:
            self.do("attach", timeout=timeout)
        except TimeoutError:
            self.command("abort 0")
            self._kill0()
            # ATTACH tambien se queda esperando si el sistema no esta en modo COMP (sin alta
            # potencia, o el pendant en manual): visto con un SCARA real ("Power wait").
            modo = self._modo_robot()
            if modo and "COMP" not in modo.upper():
                raise VPlusError(
                    f"No pude tomar el robot: el controlador no está en modo COMP (STATUS dice "
                    f"«{modo}»), y así ATTACH se queda esperando. Enciende la alta potencia (botón "
                    "del panel frontal o COMP/PWR en el pendant; el pendant en COMP, no en manual) "
                    "y vuelve a conectar.") from None
            raise VPlusError("No pude tomar el robot: lo tiene otro programa (en ACE o en otra consola). "
                             "Revisa con STATUS y detenlo.") from None

    def comp_mode(self):
        """True si el sistema esta en modo COMP (con alta potencia y sin el pendant en
        manual): sin eso ATTACH se queda esperando. Si no se puede leer, True."""
        modo = self._modo_robot()
        return not modo or "COMP" in modo.upper()

    def robot_state(self):
        """STATE(1): 2 sin alta potencia, 7 control de programa, 8 sin calibrar..."""
        return int(self.eval("state(1)"))

    def enable_power_and_wait(self, timeout=30.0):
        """ENABLE POWER y espera el modo COMP, o que pida calibrar (STATE(1) = 8): eso
        lo resuelve calibrate_and_wait(). Mientras tanto el controlador puede pedir que
        se pulse un boton (STATE(1) = 10 panel frontal, 11 COMP/PWR del pendant)."""
        self.command("enable power")
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.comp_mode() or self.robot_state() == 8:
                return
            time.sleep(0.3)
        self._sin_comp(f"La alta potencia no se encendió en {timeout:g} s")

    def calibrate_and_wait(self, timeout=90.0):
        """CALIBRATE (con alta potencia) y espera el modo COMP. ACE lo hace solo al
        encender la potencia; sin calibrar, el robot no se puede tomar ni mover."""
        self.command("calibrate")
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.comp_mode():
                return
            time.sleep(0.3)
        self._sin_comp(f"El robot no quedó calibrado en {timeout:g} s")

    def _sin_comp(self, que):
        estado = self.robot_state()
        motivo = {1: "error fatal: no se puede encender la potencia",
                  2: "sigue esperando que se encienda (¿paro de emergencia presionado?)",
                  4: "el pendant está en modo manual",
                  8: "el robot no está calibrado",
                  10: "falta pulsar el botón de alta potencia del panel frontal",
                  11: "falta pulsar COMP/PWR en el pendant"}.get(estado, f"STATE(1) = {estado}")
        raise VPlusError(f"{que}: {motivo}. STATUS: {self._modo_robot() or '?'}")

    def _modo_robot(self):
        """Lo que dice STATUS en la linea ROBOT: ("COMP mode", "Power wait"...), o ""."""
        try:
            for linea in self.command("status").splitlines():
                if linea.strip().upper().startswith("ROBOT:"):
                    return linea.split(":", 1)[1].split("Monitor speed")[0].strip()
        except VPlusError:
            pass
        return ""

    def _soltar_jog_abandonado(self):
        """Si quedo idle.jog de una sesion anterior (la consola se cerro o se cayo con
        /jog abierto), sigue con el robot tomado y el ATTACH de la tarea 0 falla ("lo
        tiene otro programa"). Visto con un SCARA real. Se termina por las buenas
        (idle.jog.on = 0: frena, restablece ACCEL y suelta el robot) y se saca de la
        tarea. Solo toca idle.jog: un programa del usuario no se toca."""
        try:
            en_tarea = programa_en_tarea(self.command("status"), jog.TAREA)
        except VPlusError:
            return
        if not en_tarea or en_tarea[1].lower() != jog.PROGRAMA:
            return
        if self.task_running(jog.TAREA):
            self.set_real("idle.jog.eje", 0)
            self.set_real("idle.jog.on", 0)
            t0 = time.time()
            while self.task_running(jog.TAREA) and time.time() - t0 < 3.0:
                time.sleep(0.05)
        self._jog_clear(jog.TAREA)       # si no termino, ABORT; y KILL para vaciar la tarea

    def task0_program(self):
        """(estado, programa) de lo que hay en la pila de la tarea 0, o None si esta vacia."""
        return programa_en_tarea(self.command("status"), 0)

    def _kill0(self):
        with self._lock:
            self._check_open()
            try:
                self.link.Kill(0)
            except Exception:  # noqa: BLE001 - la tarea esta ejecutando o ya estaba vacia
                pass

    def wait_idle(self, timeout=30.0):
        """Espera a que la tarea 0 (donde corren los DO) termine."""
        t0 = time.time()
        while self.task_running(0):
            if time.time() - t0 > timeout:
                raise TimeoutError("el movimiento no termino a tiempo")
            time.sleep(0.05)

    # --- alto nivel ---------------------------------------------------------
    def where(self):
        """(x, y, z, yaw, pitch, roll) en mm/grados."""
        with self._lock:
            self._check_open()
            return tuple(float(v) for v in self.link.WhereWorld(self.robot).ToString().split())

    def joints(self):
        with self._lock:
            self._check_open()
            return tuple(float(v) for v in self.link.WhereJoint(self.robot).ToString().split(","))

    def ident(self):
        """Qué controlador y qué robot es (comando ID), como omron_ace.identidad.IdRobot."""
        return leer_id(self.command("id"), self.robot)

    def joint_limits(self, span=2000.0, precision=0.05):
        """[(minimo, maximo)] de cada articulacion segun el controlador, SIN mover el robot.
        Un extremo que no se pudo encontrar queda en None.

        La DLL no tiene una funcion para los limites de software (estan en la
        configuracion del robot, la que edita SPEC o ACE) y V+ tampoco. Se buscan con
        INRANGE(#PPOINT(...)): con las demas articulaciones donde estan, se busca por
        biseccion el valor mas lejano en que INRANGE no marca el bit de esa articulacion
        (bits 1-12, ver vplus.motivos_inrange). Unas 18 consultas por extremo: hacerlo
        una vez al conectar, no en cada refresco. En el emulador de ACE (eV+ 6.1) INRANGE
        no acepta un #PPOINT (-454 Missing argument) y esto falla enseguida: quien lo
        llama debe tener un plan B (los limites de catalogo)."""
        actuales = list(self.joints())
        return [(self._joint_limit(actuales, i, -1, span, precision),
                 self._joint_limit(actuales, i, +1, span, precision)) for i in range(len(actuales))]

    def _joint_limit(self, actuales, i, sign, span, precision):
        def inside(valor):
            p = list(actuales)
            p[i] = valor
            codigo = int(self.eval(f"inrange(#ppoint({','.join(f'{v:.4f}' for v in p)}))"))
            return not codigo >> i & 1

        dentro, fuera = actuales[i], actuales[i] + sign * span
        if not inside(dentro) or inside(fuera):
            return None        # ya fuera de su limite (o INRANGE no lo dice), o sin limite cercano
        while abs(fuera - dentro) > precision:
            medio = (dentro + fuera) / 2
            if inside(medio):
                dentro = medio
            else:
                fuera = medio
        return round(dentro, 1)

    def in_range(self, x, y, z, yaw=0.0, pitch=180.0, roll=180.0):
        """Revisa con INRANGE si el robot puede llegar a un punto, SIN moverlo.
        Devuelve una lista de motivos; vacia = alcanzable."""
        return motivos_inrange(int(self.eval(f"inrange(trans({x},{y},{z},{yaw},{pitch},{roll}))")))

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

    # --- posiciones guardadas -----------------------------------------------
    def locations(self):
        """Las variables de ubicacion globales (LISTL), como omron_ace.posiciones.Posicion."""
        return leer_listl(self.command("listl"))

    def here(self, name):
        """Guarda la posicion actual en la variable name (HERE). Con DO: el comando
        de monitor HERE pide confirmar cambios y dejaria la conexion esperando."""
        self.do(f"here {name}")

    def set_location(self, name, x, y, z, yaw=0.0, pitch=180.0, roll=180.0):
        """Define name = TRANS(...) sin mover el robot."""
        self.do(f"set {name} = trans({x},{y},{z},{yaw},{pitch},{roll})")

    def location_in_range(self, name):
        """Como in_range(), para una variable de ubicacion: lista de motivos; vacia = alcanzable."""
        return motivos_inrange(int(self.eval(f"inrange({name})")))

    # --- jog continuo (programa idle.jog, ver omron_ace.jog) -----------------
    # El comando JOG de V+ no movio un Viper real (STATE(3) siguio en 5): este jog
    # usa un programa que encadena movimientos cortos, como el modo pasos.
    # Las variables se escriben con SetR de la DLL, no con DO: varios DO seguidos
    # chocan en la tarea 0 (-311 Invalid when program task active, visto en el robot).
    REVISAR_JOG = 0.3   # s entre revisiones del estado de idle.jog mientras se mueve

    def set_real(self, name, value):
        """Asigna una variable global real (SetR), sin usar ninguna tarea."""
        self._net(f"SetR {name}", self.link.SetR, name, float(value))

    def jog_open(self, task=jog.TAREA):
        """Carga idle.jog, suelta el robot de la tarea 0 y arranca el programa en 'task'.
        Queda quieto hasta jog_move()."""
        self._jog_task = task
        # Un intento anterior puede haber dejado idle.jog detenido en la tarea: no se
        # puede recargar un programa que esta en la pila (-366). Se saca primero.
        self._jog_clear(task)
        errores = self.send_program(jog.LINEAS, module=jog.MODULO)
        if errores:
            raise VPlusError(f"{jog.PROGRAMA}: el controlador marco error en las lineas {errores}")
        for name, value in (("on", 1), ("eje", 0), ("paso", 0), ("vel", 0), ("vivo", 0),
                            ("plazo", jog.PLAZO_MS), ("margen", jog.MARGEN)):
            self.set_real(f"idle.jog.{name}", value)
        self._jog_sentido = None
        self.do("detach")
        self.execute(jog.PROGRAMA, task)
        t0 = time.time()                      # que arranque antes de pedirle movimientos
        while True:
            estado = int(self.eval(f"task(1,{task})"))
            if estado == 4:
                return
            if estado in (2, 3) or time.time() - t0 > 2.0:   # 2 error, 3 abortado
                error = self.last_error(task)
                raise VPlusError(f"{jog.PROGRAMA} no arranco (estado {estado})" +
                                 (f": {error[0]} {error[1]}" if error else ""))
            time.sleep(0.05)

    def _jog_clear(self, task):
        """Aborta (si ejecuta) y vacia la tarea del jog."""
        if self.task_running(task):
            try:
                self.command(f"abort {task}")
            except VPlusError:
                pass                          # termino justo antes: ya no esta activa
            t0 = time.time()
            while self.task_running(task) and time.time() - t0 < 3.0:
                time.sleep(0.05)
        with self._lock:
            self._check_open()
            try:
                self.link.Kill(task)
            except Exception:  # noqa: BLE001 - la tarea ya estaba vacia
                pass

    def jog_move(self, axis, step, speed):
        """Empieza a mover: axis 1-6 (articulacion) u 11/12/13/16 (X/Y/Z/giro); step con
        signo (grados o mm por movimiento corto); speed en % de la velocidad del monitor.
        Si idle.jog se detuvo (por un error anterior), lo vuelve a arrancar."""
        task = getattr(self, "_jog_task", None)
        if task is None or not self.task_running(task):
            self.jog_open(jog.TAREA if task is None else task)
        sentido = (axis, step > 0)
        if getattr(self, "_jog_sentido", None) == sentido:
            # Mismo eje y sentido, otra velocidad: sin frenar, el siguiente tramo ya la usa
            self.set_real("idle.jog.paso", step)
            self.set_real("idle.jog.vel", speed)
            self.set_real("idle.jog.vivo", 1)
            return
        self._jog_sentido = None
        self.set_real("idle.jog.eje", 0)      # frena; y que no mezcle eje viejo con paso nuevo
        self.set_real("idle.jog.paso", step)
        self.set_real("idle.jog.vel", speed)
        self.set_real("idle.jog.vivo", 1)
        self.set_real("idle.jog.eje", axis)
        self._jog_sentido = sentido
        self._jog_revisado = time.monotonic()

    def jog_keep(self):
        """Mantiene vivo el movimiento. Lanza VPlusError si el programa se detuvo por un
        error (fuera de alcance, limite de articulacion...). Se llama cada ~50 ms: solo
        un SetR; el estado de la tarea se revisa cada REVISAR_JOG segundos."""
        ahora = time.monotonic()
        if ahora - getattr(self, "_jog_revisado", 0.0) >= self.REVISAR_JOG:
            self._jog_revisado = ahora
            self._jog_check()
        self.set_real("idle.jog.vivo", 1)

    def jog_halt(self):
        """Deja de mover: idle.jog frena con BRAKE (sin terminar el tramo en curso)."""
        self._jog_sentido = None
        self.set_real("idle.jog.eje", 0)
        self._jog_check()

    def _jog_check(self):
        task = getattr(self, "_jog_task", None)
        if task is None or self.task_running(task):
            return
        error = self.last_error(task)
        raise VPlusError(f"{jog.PROGRAMA} se detuvo: {error[0]} {error[1]}" if error
                         else f"{jog.PROGRAMA} se detuvo")

    def jog_close(self):
        """Termina idle.jog (o lo aborta si no termina) y toma el robot otra vez para DO."""
        task = getattr(self, "_jog_task", None)
        self._jog_task = None
        try:
            if task is not None:
                if self.task_running(task):
                    self.set_real("idle.jog.eje", 0)
                    self.set_real("idle.jog.on", 0)
                    t0 = time.time()
                    while self.task_running(task) and time.time() - t0 < 2.0:
                        time.sleep(0.05)
                self._jog_clear(task)
        finally:
            self.take_robot(kill_stopped=False)
            if task is not None:
                # Si idle.jog termino abortado, la aceleracion del jog sigue en el robot
                try:
                    self.do("accel idle.jog.a1, idle.jog.a2")
                except VPlusError:
                    pass                      # no llego a guardarla: nunca la cambio

    # --- programas en ejecucion ---------------------------------------------
    def execute(self, program, task=0):
        """Arranca un programa (EXECUTE) y regresa sin esperar. Lanza VPlusError si no arranca."""
        out = self.command(f"execute {task} {program}" if task else f"execute {program}")
        if out.lstrip().startswith("*"):
            raise VPlusError(f"EXECUTE {program}: {out.strip()}")
        return out

    def task_running(self, task=0):
        """True mientras la tarea ejecuta un programa (TASK(1,t) = 4)."""
        # TASK(1,t): 0 inactiva, 1 termino, 2 error, 3 abortada, 4 ejecutando, 5 pausa,
        # 7 paso a paso. Solo 4 es ejecutando: con un programa detenido en la pila, la
        # tarea no esta activa y ABORT responde -318 (visto con un robot real).
        return self.eval(f"task(1,{task})") == 4

    def last_error(self, task=0):
        """(codigo, mensaje) del ultimo error de la tarea, o None si no hubo."""
        code = int(self.eval(f"error({task})"))
        if code >= 0:
            return None
        msg = self._net("GetErrorString", self.link.GetErrorString, code)
        if -1099 <= code <= -1000:
            # Como en do(): error(t,1) dice que articulaciones; si no, queda "Jt" a secas
            try:
                mask = int(self.eval(f"error({task},1)"))
                msg += " " + ",".join(str(i + 1) for i in range(12) if mask >> i & 1)
            except Exception:  # noqa: BLE001
                pass
        return code, msg.strip()

    # --- programas y modulos V+ ---------------------------------------------
    def _net(self, accion, funcion, *args):
        """Llama a la DLL con el candado y convierte sus excepciones en VPlusError."""
        with self._lock:
            self._check_open()
            try:
                return funcion(*args)
            except Exception as e:  # noqa: BLE001 - VPException de .NET
                raise VPlusError(f"{accion}: {str(e).strip().splitlines()[0]}") from e

    def modules(self, include_system=False):
        """Modulos V+ cargados (los "V+ Modules" del proyecto de ACE).
        Lista de omron_ace.programas.Modulo; sin los de ACE ("a.*") salvo include_system."""
        modulos = leer_mdirectory(self.command("mdirectory"))
        return [m for m in modulos if include_system or not m.de_sistema]

    def programs(self, module):
        """Nombres de los programas de un modulo, sin la firma: ['program0']."""
        infos = self._net(f"MDirectory {module}", self.link.MDirectory, module) or []
        return [nombre_sin_firma(i.Name) for i in infos]

    def module_of(self, name):
        """El modulo donde esta el programa, o None si no existe."""
        for m in self.modules(include_system=True):
            if name.lower() in (p.lower() for p in self.programs(m.nombre)):
                return m.nombre
        return None

    def program_exists(self, name):
        return any(nombre_sin_firma(i.Name).lower() == name.lower()
                   for i in (self._net("Directory", self.link.Directory, name) or []))

    def read_program(self, name):
        """Las lineas del programa, de .PROGRAM a .END, como las muestra LISTP.
        Las lineas con error de sintaxis empiezan con '?'."""
        return [str(l) for l in self._net(f"ListP {name}", self.link.ListP, name)]

    def send_program(self, lines, module=None):
        """Carga (o reemplaza) un programa en la memoria del controlador.

        lines: de .PROGRAM a .END. module: modulo al que se asigna (si no existe, se
        crea); None lo deja en el que estaba (uno nuevo va a "global"). Devuelve los numeros de linea que el
        controlador marco con error: el programa se guarda igual, como en ACE."""
        lines = [str(l) for l in lines]
        name = nombre_del_programa(lines)
        if not module:
            # Al reemplazar un programa, el controlador lo pasa al modulo "global"
            # (probado en el emulador): se devuelve al modulo que tenia.
            module = self.module_of(name)
        self._net(f"SendProgram {name}", self.link.SendProgram, name, lines)
        if module:
            self._net(f"Module {module}", self.link.Module, module, name)
        return lineas_con_error(self.read_program(name))

    def on_output(self, callback):
        """Llama callback(tarea, texto) cada vez que un programa imprime (TYPE/PRINT)."""
        self.link.ProgramOutput += lambda _remitente, e: callback(int(e.Task), str(e.Message or ""))

    def stop(self):
        """Termina lo que corre en la tarea 0 (ABORT 0). El robot se detiene al terminar
        el movimiento actual. Para parar de inmediato: command("panic")."""
        self.command("abort 0")

    def close(self):
        """Espera a que termine la llamada en curso (el candado) y cierra. Es seguro
        llamarlo mas de una vez."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self.link.Close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

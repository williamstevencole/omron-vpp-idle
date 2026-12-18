"""Jog continuo de AceRobot (programa idle.jog) contra un enlace falso que imita al
controlador en lo que falló con el robot real:

- un DO mientras la tarea 0 todavía ejecuta el anterior: -311;
- ABORT de una tarea que no está ejecutando (programa detenido en la pila): -318;
- recargar un programa que está en la pila de una tarea: -366.

Necesita la DLL de ACE para importar omron_ace.robot; sin ella se salta.
"""
import threading

import pytest

try:
    from omron_ace.robot import AceRobot, VPlusError
except Exception:  # noqa: BLE001 - sin pythonnet o sin ACE instalado
    pytest.skip("omron_ace.robot necesita ACE instalado", allow_module_level=True)

from omron_ace import jog


class Texto:
    def __init__(self, texto):
        self.texto = texto

    def ToString(self):
        return self.texto


class EnlaceFalso:
    """Lo mínimo de ActiveVLink para el jog, con las reglas del controlador."""

    def __init__(self):
        self.estado = {0: 0, 1: 0}          # TASK(1,t): 0 inactiva, 2 error, 4 ejecutando
        self.programa = {0: None, 1: None}  # programa en la pila de cada tarea
        self.error = {0: 0, 1: 0}
        self.ocupada0 = 0                   # lecturas de TASK(1,0) que faltan para terminar el DO
        self.variables = {}
        self.programas = {}
        self.enviados = []                  # comandos de monitor, en orden

    # -- SendString -------------------------------------------------------
    def SendString(self, texto, _):
        self.enviados.append(texto)
        t = texto.lower()
        if t.startswith("listr task(1,"):
            tarea = int(t[len("listr task(1,"):-1])
            if tarea == 0 and self.ocupada0:
                self.ocupada0 -= 1
                return 0, "4"
            return 0, str(self.estado.get(tarea, 0))
        if t == "status":
            estados = {0: "Not active", 1: "Program completed", 2: "Execution error",
                       3: "Program aborted", 4: "Program Running"}
            filas = [f"  {k}     {estados.get(v, 'Not active'):16} {self.programa[k] or 'none':16} "
                     f"{self.programa[k] or '':16} 1      0    0.0" for k, v in self.estado.items()]
            return 0, "ROBOT: COMP mode   Monitor speed: 10\n\nTASK    STATE            MAIN PROGRAM     " \
                      "CURRENT PROGRAM  STEP   CYCLES  STACK\n" + "\n".join(filas)
        if t.startswith("listr error("):
            return 0, str(self.error.get(int(t[len("listr error("):-1]), 0))
        if t.startswith("do "):
            if self.ocupada0:
                return -311, ""
            self.ocupada0 = 1               # el DO termina en la siguiente lectura
            return 0, ""
        if t.startswith("execute "):
            _, tarea, programa = t.split()
            if self.estado[int(tarea)] == 4:
                return 0, "*Program already running*"
            self.estado[int(tarea)], self.programa[int(tarea)] = 4, programa
            return 0, ""
        if t.startswith("abort "):
            tarea = int(t.split()[1])
            if self.estado[tarea] != 4:
                return -318, ""
            self.estado[tarea] = 3
            return 0, ""
        raise AssertionError(f"comando inesperado: {texto}")

    def GetErrorString(self, codigo):
        return {-311: "Invalid when program task active", -318: "Program task not active",
                -1003: "Joint 3 limit"}.get(codigo, "error")

    # -- variables, programas y tareas -----------------------------------------
    def SetR(self, nombre, valor):
        self.enviados.append(f"SetR {nombre} {valor:g}")
        self.variables[nombre] = valor
        if nombre == "idle.jog.on" and valor == 0 and self.estado[1] == 4:
            self.estado[1] = 1              # idle.jog sale del WHILE y termina

    def SendProgram(self, nombre, lineas):
        if nombre in self.programa.values():
            raise Exception("Invalid when program on stack (-366)")
        self.programas[nombre] = list(lineas)

    def Module(self, modulo, nombre):
        pass

    def ListP(self, nombre):
        return self.programas[nombre]

    def MDirectory(self, modulo):
        return []

    def Kill(self, tarea):
        if self.estado[tarea] == 4:
            raise Exception("Invalid when program task active")
        if self.programa[tarea] is None:
            raise Exception("Program not on stack")
        self.estado[tarea], self.programa[tarea], self.error[tarea] = 0, None, 0
        self.enviados.append(f"Kill {tarea}")

    def WhereWorld(self, robot):
        return Texto("0 400 300 0 180 0")

    def WhereJoint(self, robot):
        return Texto("0,-90,180,0,0,0")

    def Close(self):
        pass


@pytest.fixture
def robot():
    r = AceRobot.__new__(AceRobot)          # sin abrir la conexión
    r.robot, r._closed = 1, False
    r._lock, r._do_lock = threading.RLock(), threading.RLock()
    r.link = EnlaceFalso()
    return r


def dos(link):
    return [c for c in link.enviados if c.lower().startswith("do ")]


def test_jog_completo_sin_do_para_las_variables(robot):
    link = robot.link
    robot.jog_open()
    robot.jog_move(2, -1.0, 25)
    robot.jog_keep()
    robot.jog_keep()
    robot.jog_halt()
    assert link.estado[1] == 4 and link.programa[1] == jog.PROGRAMA
    assert dos(link) == ["do detach"]                   # las variables van por SetR
    assert link.variables["idle.jog.eje"] == 0 and link.variables["idle.jog.paso"] == -1.0
    assert link.variables["idle.jog.vel"] == 25 and link.variables["idle.jog.vivo"] == 1
    assert link.variables["idle.jog.plazo"] == jog.PLAZO_MS and link.variables["idle.jog.margen"] == jog.MARGEN
    robot.jog_close()
    assert dos(link) == ["do detach", "do attach", "do accel idle.jog.a1, idle.jog.a2"]
    assert link.variables["idle.jog.on"] == 0 and link.programa[1] is None


def test_jog_open_saca_un_idle_jog_detenido_sin_abortarlo(robot):
    link = robot.link
    link.estado[1], link.programa[1], link.error[1] = 2, jog.PROGRAMA, -1003   # intento anterior
    robot.jog_open()                                    # antes: -318 en ABORT o -366 al cargar
    assert not any(c.startswith("abort") for c in link.enviados)
    assert "Kill 1" in link.enviados and link.estado[1] == 4


def test_jog_open_aborta_un_idle_jog_que_sigue_ejecutando(robot):
    link = robot.link
    link.estado[1], link.programa[1] = 4, jog.PROGRAMA
    robot.jog_open()
    assert "abort 1" in link.enviados and link.estado[1] == 4


def test_error_durante_el_jog_y_la_siguiente_tecla_lo_rearranca(robot):
    link = robot.link
    robot.jog_open()
    robot.jog_move(3, 1.0, 25)
    link.estado[1], link.error[1] = 2, -1003           # llegó al límite de J3
    robot._jog_revisado = 0.0                                      # se nota en la siguiente revisión (≤ 0,3 s)
    with pytest.raises(VPlusError, match="Joint 3 limit"):
        robot.jog_keep()
    robot.jog_move(3, -1.0, 25)                         # hacia el otro lado: vuelve a arrancar
    assert link.estado[1] == 4 and link.enviados.count(f"execute 1 {jog.PROGRAMA}") == 2


def test_do_espera_a_que_termine_el_do_anterior(robot):
    link = robot.link
    link.ocupada0 = 2                                   # un DO todavía ejecutando
    robot.do("drive 1, 1, 100")                         # antes: -311
    assert dos(link) == ["do drive 1, 1, 100"]


def test_do_no_espera_para_siempre_a_un_programa_en_la_tarea_0(robot):
    link = robot.link
    link.ocupada0 = 10 ** 6                             # un programa corriendo en la tarea 0
    with pytest.raises(VPlusError, match="tarea 0"):
        robot.do("drive 1, 1, 100")
    assert dos(link) == []


def test_idle_jog_tiene_la_estructura_que_espera_la_consola():
    from omron_ace.programas import nombre_del_programa
    assert nombre_del_programa(jog.LINEAS) == jog.PROGRAMA
    cuerpo = [l.strip().split(";")[0].strip() for l in jog.LINEAS]
    abre = sum(l.startswith(("WHILE ", "IF ", "CASE ")) for l in cuerpo)
    assert abre == cuerpo.count("END")
    nombres = ("eje", "paso", "vel", "vivo", "plazo", "margen", "on", "a1", "a2", "p")
    for nombre in nombres:
        assert any(f"idle.jog.{nombre}" in l for l in cuerpo)
    assert all(len(f"idle.jog.{n}") <= 15 for n in nombres) and len(jog.PROGRAMA) <= 15


def test_idle_jog_suaviza_la_aceleracion_y_la_restablece():
    cuerpo = [l.strip() for l in jog.LINEAS]
    i = cuerpo.index(f"ACCEL {jog.ACELERACION}, {jog.ACELERACION}")
    assert cuerpo.index("idle.jog.a1 = ACCEL(1)") < i       # guarda la original antes
    assert cuerpo.index("ACCEL idle.jog.a1, idle.jog.a2") > cuerpo.index("WHILE idle.jog.on DO")
    assert jog.ACELERACION < 100


# -- frenar al soltar (el lag del jog) -------------------------------------------------
def setr(link):
    return [c for c in link.enviados if c.startswith("SetR")]


def test_keep_es_un_solo_setr_y_revisa_la_tarea_cada_tanto(robot):
    link = robot.link
    robot.jog_open()
    robot.jog_move(2, 3.0, 25)
    link.enviados.clear()
    robot.jog_keep()                                    # recién revisada: sin TASK()
    assert link.enviados == ["SetR idle.jog.vivo 1"]
    robot._jog_revisado = 0.0                                      # pasó el intervalo: revisa una vez
    link.enviados.clear()
    robot.jog_keep()
    assert any(c.lower().startswith("listr task(1,1)") for c in link.enviados)
    assert link.enviados[-1] == "SetR idle.jog.vivo 1"


def test_cambiar_velocidad_no_frena(robot):
    link = robot.link
    robot.jog_open()
    robot.jog_move(2, 3.0, 25)
    link.enviados.clear()
    robot.jog_move(2, 5.0, 50)                          # + en el teclado, misma tecla
    assert setr(link) == ["SetR idle.jog.paso 5", "SetR idle.jog.vel 50", "SetR idle.jog.vivo 1"]


def test_cambiar_de_sentido_o_de_eje_frena_primero(robot):
    link = robot.link
    robot.jog_open()
    robot.jog_move(2, 3.0, 25)
    for eje, paso in ((2, -3.0), (4, -3.0)):
        link.enviados.clear()
        robot.jog_move(eje, paso, 25)
        assert setr(link)[0] == "SetR idle.jog.eje 0"   # antes de cambiar el paso
        assert setr(link)[-1] == f"SetR idle.jog.eje {eje}"


def test_soltar_y_volver_a_apretar_escribe_todo_de_nuevo(robot):
    link = robot.link
    robot.jog_open()
    robot.jog_move(2, 3.0, 25)
    robot.jog_halt()
    link.enviados.clear()
    robot.jog_move(2, 3.0, 25)
    assert setr(link)[-1] == "SetR idle.jog.eje 2"


def test_idle_jog_frena_con_brake_sin_esperar_dentro_de_un_drive():
    cuerpo = [l.strip() for l in jog.LINEAS]
    # pide el siguiente tramo solo cuando al actual le queda poco (no queda bloqueado)
    i_drive = cuerpo.index("DRIVE ej, paso, vel")
    assert any("STATE(9) <= idle.jog.margen" in l for l in cuerpo[:i_drive])
    # al soltar, sin noticias de la PC o al cambiar de sentido: BRAKE
    cond = next(l for l in cuerpo if l.startswith("IF (ej == 0)"))
    assert "dt > idle.jog.plazo" in cond and "paso*antp < 0" in cond
    assert cuerpo[cuerpo.index(cond) + 2] == "BRAKE"
    # y frena también lo que estaba en cola (BRAKE sigue con el siguiente movimiento)
    assert cuerpo.count("BRAKE") == 4
    # el reloj en ms del controlador, sin tocar los timers 1-15 del usuario
    assert not any(l.startswith("TIMER ") for l in cuerpo)

"""La consola: comandos / y la mascota."""

import pytest
from rich.console import Console

from vplus_idle.backends import BackendAce, Simulador
from vplus_idle.consola import IDLE
from vplus_idle.consola.comandos import COMANDOS, ejecutar_comando, entradas
from vplus_idle.mascota import ANIMOS, Cubo


@pytest.fixture
def idle():
    i = IDLE(interactivo=False)
    i.consola = Console(record=True, width=120, force_terminal=False)
    yield i
    i.cerrar_backend()


def salida(idle):
    return idle.consola.export_text(clear=False)


def test_comandos_registrados():
    for nombre in ("/ayuda", "/ace", "/conectar", "/desconectar", "/estado",
                   "/alcance", "/velocidad", "/potencia", "/parar", "/panico", "/cargar", "/guardar"):
        assert nombre in COMANDOS
    en_la_ayuda = {e.nombre for e in entradas()}
    assert "/conectar real" in en_la_ayuda and "/salir" in en_la_ayuda


def test_salir(idle):
    assert ejecutar_comando(idle, "/salir") is False


def test_comando_desconocido(idle):
    assert ejecutar_comando(idle, "/noexiste [x]") is True
    assert "Comando desconocido: /noexiste" in salida(idle)


def test_ayuda_no_se_come_los_corchetes(idle):
    ejecutar_comando(idle, "/ayuda")
    assert "/programa [nombre]" in salida(idle)


def test_alcance_sin_ace_avisa(idle):
    ejecutar_comando(idle, "/alcance 1 2 3")
    assert "No hay conexión con ACE" in salida(idle)


def test_conectar_y_desconectar(idle, robot_falso):
    ejecutar_comando(idle, "/conectar 1020")
    assert isinstance(idle.backend, BackendAce)
    assert idle.cubo.conexion == "emulador"
    assert "Conectado a emulador de ACE en 127.0.0.1:1020" in salida(idle)

    ejecutar_comando(idle, "/alcance 900 0 150")
    assert "NO alcanzable: demasiado lejos" in salida(idle)

    ejecutar_comando(idle, "/desconectar")
    assert isinstance(idle.backend, Simulador)
    assert robot_falso[0].cerrado


def test_conectar_sin_emulador(idle, monkeypatch):
    from omron_ace.emulador import EstadoAce
    from vplus_idle.backends import fabrica

    monkeypatch.setattr(fabrica, "buscar_ace", lambda: EstadoAce(ace_abierto=True))
    ejecutar_comando(idle, "/conectar emulador")
    assert isinstance(idle.backend, Simulador)
    assert "no hay un controlador emulado online" in salida(idle)


@pytest.mark.parametrize("animo", list(ANIMOS))
@pytest.mark.parametrize("variante", [
    {}, {"cara": True}, {"brazos": "saludo"}, {"brazos": "arriba"},
    {"cara": True, "pinza": "abierta"}, {"cara": True, "pinza": "cerrada"},
])
def test_dibujo_sin_deformarse(animo, variante):
    """Todas las filas del dibujo miden lo mismo, en cualquier ánimo y pose."""
    cubo = Cubo()
    cubo.poner(animo)
    filas = cubo.dibujo(**variante).plain.split("\n")
    assert len({len(f) for f in filas}) == 1, filas


# ---------------------------------------------------------------------------
# /programa y /cargar
# ---------------------------------------------------------------------------
class EditorFalso:
    """Simula al usuario: agrega una línea antes de .END y guarda."""
    abiertos = []

    def __init__(self, titulo, lineas, guardar, destino="", cubo=None):
        self.lineas, self.guardar, self.destino = lineas, guardar, destino
        EditorFalso.abiertos.append(self)

    def correr(self):
        from vplus_idle.editor import ResultadoEditor
        texto = self.lineas[:-1] + ["    OPENI", ".END"]
        self.errores = self.guardar(texto)
        return ResultadoEditor(True, texto)


@pytest.fixture
def con_editor_falso(idle, monkeypatch):
    from vplus_idle.consola.comandos import programas
    EditorFalso.abiertos = []
    monkeypatch.setattr(programas, "Editor", EditorFalso)
    idle.interactivo = True  # "hay terminal"
    return idle


def test_programa_lista_el_simulador(idle):
    ejecutar_comando(idle, "/programa")
    assert "No hay programas" in salida(idle)
    idle.backend.guardar_programa([".PROGRAM pick()", ".END"])
    ejecutar_comando(idle, "/programa")
    assert "Programas del simulador" in salida(idle) and "pick" in salida(idle)


def test_programa_lista_los_modulos_de_ace(idle, robot_falso):
    ejecutar_comando(idle, "/conectar 1020")
    ejecutar_comando(idle, "/programa")
    assert "V+ Modules del controlador" in salida(idle)
    assert "program0" in salida(idle)


def test_programa_sin_terminal_avisa(idle):
    ejecutar_comando(idle, "/programa pick")
    assert "necesita una terminal" in salida(idle)


def test_programa_nuevo_en_el_simulador(con_editor_falso):
    idle = con_editor_falso
    ejecutar_comando(idle, "/programa pick")
    ed = EditorFalso.abiertos[0]
    assert ed.lineas[0] == ".PROGRAM pick()"      # plantilla
    assert ed.destino == "simulador"
    assert "    OPENI" in idle.backend.leer_programa("pick")
    assert "Programa pick guardado en simulador" in salida(idle)


def test_programa_existente_en_ace(con_editor_falso, robot_falso):
    idle = con_editor_falso
    ejecutar_comando(idle, "/conectar 1020")
    ejecutar_comando(idle, "/programa program0")
    ed = EditorFalso.abiertos[0]
    assert ed.lineas[1] == "        MOVE pick"     # lo leyó del controlador
    assert ed.destino == "ACE · módulo program0"
    assert robot_falso[0].programas["program0"][-2] == "    OPENI"


def test_programa_nuevo_en_ace_va_a_su_modulo(con_editor_falso, robot_falso):
    idle = con_editor_falso
    ejecutar_comando(idle, "/conectar 1020")
    ejecutar_comando(idle, "/programa paletizar celda1")
    assert EditorFalso.abiertos[0].destino == "ACE · módulo celda1"
    assert robot_falso[0].modulos_["celda1"] == ["paletizar"]


def test_cargar_archivo_en_ace(idle, robot_falso):
    from pathlib import Path
    ejemplo = Path(__file__).resolve().parent.parent / "ejemplos" / "ejemplo.v2"
    ejecutar_comando(idle, "/conectar 1020")
    ejecutar_comando(idle, f"/cargar {ejemplo}")
    assert robot_falso[0].modulos_["ejemplo"] == ["pick", "dejar"]
    assert "Programa pick cargado en el módulo ejemplo" in salida(idle)


# ---------------------------------------------------------------------------
# /conectar: simulación o robot real, y el modo real seguro
# ---------------------------------------------------------------------------
@pytest.fixture
def responde(idle):
    """responde("2", "192.168.0.10", "si"): lo que el usuario contesta a cada pregunta."""
    preguntas = []

    def preparar(*respuestas):
        cola = list(respuestas)

        def preguntar(texto):
            preguntas.append(texto)
            return cola.pop(0)
        idle.preguntar = preguntar
        return preguntas
    return preparar


@pytest.fixture
def con_emulador(monkeypatch):
    from omron_ace.emulador import EstadoAce
    from vplus_idle.backends import fabrica
    monkeypatch.setattr(fabrica, "buscar_ace", lambda: EstadoAce(ace_abierto=True, emuladores=[(1, 1020)]))


def conectar_real(idle, responde, *extra):
    responde("2", "192.168.0.10", "si", *extra)
    ejecutar_comando(idle, "/conectar")


def test_conectar_pregunta_y_elige_simulacion(idle, responde, robot_falso, con_emulador):
    preguntas = responde("1")
    ejecutar_comando(idle, "/conectar")
    assert "¿A qué te quieres conectar?" in preguntas[0] and "Elige 1 o 2" in preguntas[0]
    assert "Simulación" in salida(idle) and "Robot real" in salida(idle)
    assert idle.cubo.conexion == "emulador" and robot_falso[0].port_offset == 1020


def test_conectar_cancelado(idle, responde):
    responde("")
    ejecutar_comando(idle, "/conectar")
    assert isinstance(idle.backend, Simulador) and "Conexión cancelada" in salida(idle)


def test_conectar_real_pide_ip(idle, responde, robot_falso):
    conectar_real(idle, responde)
    robot = robot_falso[0]
    assert idle.cubo.conexion == "real" and idle.backend.real
    assert (robot.ip, robot.port_offset) == ("192.168.0.10", 0)
    assert robot.attach is False                    # conecta sin tomar el robot...
    assert robot.velocidad == 10
    assert "take_robot sin kill" in robot.enviados  # ...y como la tarea 0 está libre, no hace KILL
    assert "Conectado al ROBOT REAL en 192.168.0.10:0 (velocidad 10%)" in salida(idle)


def test_conectar_real_ip_invalida(idle, responde, robot_falso):
    responde("2", "192.168.0")
    ejecutar_comando(idle, "/conectar")
    assert isinstance(idle.backend, Simulador) and "no es una IP válida" in salida(idle)
    assert robot_falso == []


def test_conectar_real_sin_ace_instalado(idle, responde, robot_falso, monkeypatch):
    from vplus_idle.backends import fabrica
    monkeypatch.setattr(fabrica, "ace_instalado", lambda: False)
    responde("2")
    ejecutar_comando(idle, "/conectar")
    assert "ACE no está instalado" in salida(idle) and robot_falso == []


def test_conectar_real_atajo_con_ip(idle, responde, robot_falso):
    responde("si")
    ejecutar_comando(idle, "/conectar real 10.0.0.5")
    assert robot_falso[0].ip == "10.0.0.5" and idle.backend.real


def test_conectar_real_con_programa_en_tarea0(idle, responde, robot_falso, monkeypatch):
    from conftest import RobotFalso
    monkeypatch.setattr(RobotFalso, "tarea0", ("Not active", "produccion"))
    conectar_real(idle, responde, "si")
    assert "La tarea 0 tiene el programa produccion" in salida(idle)
    assert "take_robot" in robot_falso[0].enviados      # confirmó: KILL 0 y ATTACH


def test_conectar_real_rechaza_sacar_el_programa(idle, responde, robot_falso, monkeypatch):
    from conftest import RobotFalso
    monkeypatch.setattr(RobotFalso, "tarea0", ("Not active", "produccion"))
    conectar_real(idle, responde, "no")
    assert isinstance(idle.backend, Simulador)
    assert robot_falso[0].cerrado and "produccion sigue en la tarea 0" in salida(idle)


def test_real_ctrl_c_manda_panic(idle, responde, robot_falso):
    from vplus_idle.consola import ejecucion
    conectar_real(idle, responde)
    ejecucion.interrumpir(idle)
    assert "panic" in robot_falso[0].enviados and "PANIC enviado" in salida(idle)


def test_emulador_ctrl_c_manda_abort(idle, robot_falso):
    from vplus_idle.consola import ejecucion
    ejecutar_comando(idle, "/conectar 1020")
    ejecucion.interrumpir(idle)
    assert "abort 0" in robot_falso[0].enviados and "panic" not in robot_falso[0].enviados


def test_real_velocidad_alta_pide_confirmar(idle, responde, robot_falso):
    conectar_real(idle, responde)
    responde("no")
    ejecutar_comando(idle, "/velocidad 50")
    assert robot_falso[0].velocidad == 10
    ejecutar_comando(idle, "/velocidad 25")          # hasta 30 % no pregunta
    assert robot_falso[0].velocidad == 25


def test_real_execute_pide_confirmar(idle, responde, robot_falso):
    conectar_real(idle, responde)
    responde("no", "si")
    assert idle.confirmar_en_real("EXECUTE pick") is False
    assert idle.confirmar_en_real("EXECUTE pick") is True
    assert idle.confirmar_en_real("WHERE") is True   # no pregunta (la cola ya está vacía)


def test_confirmar_sin_terminal_acepta_numero_o_texto(idle, responde):
    responde("1", "sí", "Si", "2", "no", "", "quizas")
    assert [idle.confirmar("¿Seguro?") for _ in range(7)] == [True, True, True, False, False, False, False]


def test_eco_de_la_linea_como_en_el_chat():
    from vplus_idle.consola.formato import eco_de_linea
    from vplus_idle.paleta import ACENTO as AZUL_VPLUS, NUMERO as AMBAR
    t = eco_de_linea("MOVE TRANS(250,0,150,0,180,180)")
    assert t.plain == "❯ MOVE TRANS(250,0,150,0,180,180)"
    estilos = {t.plain[s.start:s.end]: str(s.style) for s in t.spans}
    assert estilos["MOVE"] == f"bold {AZUL_VPLUS}" and estilos["250"] == AMBAR
    assert "p1" not in estilos and eco_de_linea("/ir pick").plain == "❯ /ir pick"


def test_resultado_de_un_movimiento_en_el_chat():
    from vplus_idle.backends import Resultado
    from vplus_idle.consola.formato import resultado_chat
    from vplus_idle.paleta import NUMERO as AMBAR
    r = Resultado("move p1 -> X=   81.099  Y= -268.528\n(enviado como DO move p1)", tipo="movimiento")
    t = resultado_chat(r)
    assert t.plain == "move p1 -> X=   81.099  Y= -268.528   · con DO"   # sin la línea de ruido
    assert sum(1 for s in t.spans if str(s.style) == AMBAR) == 2

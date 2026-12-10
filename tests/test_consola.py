"""La consola: comandos / y la mascota."""

import pytest
from rich.console import Console

from vplus_idle.backends import BackendAce, Simulador
from vplus_idle.consola import IDLE
from vplus_idle.consola.comandos import AYUDA_COMANDOS, COMANDOS, ejecutar_comando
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
    for nombre in ("/ayuda", "/ace", "/conectar", "/desconectar", "/estado", "/donde",
                   "/alcance", "/velocidad", "/potencia", "/parar", "/panico", "/cargar", "/guardar"):
        assert nombre in COMANDOS
    assert "/conectar real" in AYUDA_COMANDOS and "/salir" in AYUDA_COMANDOS


def test_salir(idle):
    assert ejecutar_comando(idle, "/salir") is False


def test_comando_desconocido(idle):
    assert ejecutar_comando(idle, "/noexiste [x]") is True
    assert "Comando desconocido: /noexiste" in salida(idle)


def test_ayuda_no_se_come_los_corchetes(idle):
    ejecutar_comando(idle, "/ayuda")
    assert "/alcance x y z [yaw pitch roll]" in salida(idle)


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
    from vplus_idle.consola import comandos

    monkeypatch.setattr(comandos, "buscar_ace", lambda: EstadoAce(ace_abierto=True))
    ejecutar_comando(idle, "/conectar")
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
    from vplus_idle.consola import comandos
    EditorFalso.abiertos = []
    monkeypatch.setattr(comandos, "Editor", EditorFalso)
    idle.sesion = object()  # "hay terminal"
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

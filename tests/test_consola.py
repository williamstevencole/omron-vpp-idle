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
    return idle.consola.export_text()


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

"""Ficha del robot: /robot y al conectar."""

from rich.console import Console

from vplus_idle.consola import IDLE
from vplus_idle.consola.comandos import COMANDOS, ejecutar_comando

from conftest import RobotFalso

import pytest


@pytest.fixture
def idle():
    i = IDLE(interactivo=False)
    i.consola = Console(record=True, width=120, force_terminal=False)
    yield i
    i.cerrar_backend()


def salida(idle):
    return idle.consola.export_text(clear=False)


def test_robot_registrado():
    assert "/robot" in COMANDOS


def test_robot_en_el_simulador(idle):
    ejecutar_comando(idle, "/robot")
    texto = salida(idle)
    assert "Robot simulado" in texto and "Simulador" in texto
    assert "J6" in texto and "Sin cinemática" in texto


def test_al_conectar_muestra_la_ficha(idle, robot_falso):
    ejecutar_comando(idle, "/conectar 1020")
    texto = salida(idle)
    assert "i4 350L 180mm Robot." in texto and "SCARA" in texto
    assert "Product Emulator" in texto
    assert "92.500 mm" in texto and "-44.400 °" in texto
    assert "Eje vertical" in texto


def test_robot_con_ace(idle, robot_falso):
    ejecutar_comando(idle, "/conectar 1020")
    idle.consola.export_text(clear=True)
    ejecutar_comando(idle, "/info")
    assert "Articulaciones" in salida(idle)


def test_ficha_si_falla_id(robot_falso, monkeypatch):
    def falla(self):
        raise RuntimeError("sin ID")
    monkeypatch.setattr(RobotFalso, "ident", falla)
    from vplus_idle.backends import BackendAce
    b = BackendAce("127.0.0.1", 1020)
    try:
        f = b.ficha()
        assert f.modelo == "?" and len(f.juntas) == 4
    finally:
        b.cerrar()


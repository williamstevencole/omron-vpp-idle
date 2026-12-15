"""La pantalla completa, manejada con teclas por una tubería (sin terminal real)."""

import threading
import time

import pytest
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput

from vplus_idle.consola import IDLE


@pytest.fixture
def pantalla():
    """(idle, escribir): escribir(texto) manda teclas y espera a que la consola se desocupe."""
    with create_pipe_input() as entrada:
        idle = IDLE(interactivo=True, input=entrada, output=DummyOutput())
        p = idle.pantalla

        def escribir(texto, esperar=True):
            entrada.send_text(texto)
            time.sleep(0.15)
            t0 = time.time()
            while esperar and p.ocupado is not None and time.time() - t0 < 5:
                time.sleep(0.05)

        hilo = threading.Thread(target=idle.correr, daemon=True)
        hilo.start()
        t0 = time.time()
        while not p.app.is_running and time.time() - t0 < 5:
            time.sleep(0.05)
        yield idle, escribir
        if hilo.is_alive():
            entrada.send_text("\x04")   # Ctrl+D
            hilo.join(5)
        assert not hilo.is_alive()


def test_linea_v_y_salida(pantalla):
    idle, escribir = pantalla
    escribir("SPEED 30\r")
    texto = idle.pantalla.texto()
    assert "V+ ❯ SPEED 30" in texto and "Velocidad del monitor: 30%" in texto


def test_programa_de_varias_lineas(pantalla):
    idle, escribir = pantalla
    escribir(".PROGRAM saludo()\r", esperar=False)
    escribir('TYPE "hola desde el programa"\r', esperar=False)
    escribir(".END\r")
    escribir("EXECUTE saludo\r")
    assert "hola desde el programa" in idle.pantalla.texto()


def test_selector_dentro_de_la_pantalla(pantalla):
    idle, escribir = pantalla
    escribir("/conectar\r", esperar=False)
    assert idle.pantalla._selector is not None
    escribir("\x03")   # Ctrl+C cancela el selector
    assert "Conexión cancelada" in idle.pantalla.texto()


def test_robot_y_salir(pantalla):
    idle, escribir = pantalla
    escribir("/robot\r")
    assert "Robot simulado" in idle.pantalla.texto()
    escribir("/salir\r")
    time.sleep(0.3)
    assert not idle.pantalla.app.is_running


def test_ancho_del_panel_lateral():
    from vplus_idle.consola.pantalla import ancho_lateral
    assert ancho_lateral(80) == 0          # angosta: sin panel
    assert ancho_lateral(100) == 34        # nunca menos de 34
    assert ancho_lateral(200) == 60        # 30 %


def test_franja_arriba(pantalla):
    idle, escribir = pantalla
    p = idle.pantalla
    # DummyOutput: 80 columnas y 40 filas, sin panel lateral
    assert p.ancho_izquierda() == 80 and p._tamano_banda() == "grande"
    franja = "".join(t for _, t in p._banda())
    assert "Esperando un comando" in franja and "pensando" in franja
    escribir("SPEED 30\r")
    assert p.comando == "SPEED 30"

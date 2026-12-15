"""Selector con flechas: se maneja con un teclado simulado (sin terminal)."""

import pytest
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput

from vplus_idle.consola.selector import Opcion, Selector

OPCIONES = [Opcion("a", "Uno"), Opcion("b", "Dos", "con descripción"), Opcion("c", "Tres")]
ABAJO, ARRIBA, ENTER = "\x1b[B", "\x1b[A", "\r"


def elegir(teclas, inicial=0):
    with create_pipe_input() as entrada:
        entrada.send_text(teclas)
        return Selector("¿Cuál?", OPCIONES, inicial, input=entrada, output=DummyOutput()).correr()


@pytest.mark.parametrize("teclas, inicial, esperado", [
    (ENTER, 0, "a"),                       # Enter elige la opción inicial
    (ENTER, 1, "b"),
    (ABAJO + ENTER, 0, "b"),
    (ABAJO + ABAJO + ENTER, 0, "c"),
    (ABAJO * 3 + ENTER, 0, "a"),           # al pasar la última vuelve a la primera
    (ARRIBA + ENTER, 0, "c"),
    ("3", 0, "c"),                         # el número elige de una vez
    ("\x03", 0, None),                     # Ctrl+C cancela
])
def test_selector(teclas, inicial, esperado):
    assert elegir(teclas, inicial) == esperado


def test_selector_dibuja_la_opcion_actual():
    s = Selector("¿Cuál?", OPCIONES, 1, output=DummyOutput())
    texto = "".join(t for _, t in s._dibujar())
    assert "¿Cuál?" in texto and " ❯ 2. Dos" in texto and "con descripción" in texto
    assert "Enter elegir" in texto


def test_selector_sin_opciones():
    with pytest.raises(ValueError):
        Selector("¿Cuál?", [])

"""El editor, manejado con un teclado simulado (sin terminal)."""

from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput

from vplus_idle.editor import Editor

CTRL_S, CTRL_Q, CTRL_E = "\x13", "\x11", "\x05"
PROGRAMA = [".PROGRAM pick()", "    MOVE p1", ".END"]


def correr(teclas, guardar, lineas=PROGRAMA):
    with create_pipe_input() as entrada:
        entrada.send_text(teclas)
        editor = Editor("pick", list(lineas), guardar, destino="prueba", input=entrada, output=DummyOutput())
        return editor, editor.correr()


def test_guardar_y_salir():
    guardados = []
    _, r = correr("; hola" + CTRL_S + CTRL_Q, lambda l: guardados.append(l) or [])
    assert r.guardado
    assert guardados[0][0] == "; hola.PROGRAM pick()"
    assert r.lineas == guardados[0]


def test_salir_sin_cambios():
    _, r = correr(CTRL_Q, lambda l: [])
    assert not r.guardado and r.lineas == PROGRAMA


def test_salir_con_cambios_pide_confirmar():
    guardados = []
    # El primer Ctrl+Q solo avisa; el segundo sale sin guardar
    editor, r = correr("x" + CTRL_Q + CTRL_Q, lambda l: guardados.append(l) or [])
    assert not r.guardado and guardados == []
    assert r.lineas[0] == "x.PROGRAM pick()"


def test_error_al_guardar_no_pierde_el_texto():
    def falla(lineas):
        raise ValueError("La última línea debe ser .END")

    editor, r = correr("x" + CTRL_S + CTRL_Q + CTRL_Q, falla)
    assert not r.guardado
    assert r.lineas[0] == "x.PROGRAM pick()"


def test_lineas_con_error_y_saltar():
    editor, r = correr(CTRL_S + CTRL_E + CTRL_Q, lambda l: [2])
    assert r.guardado
    assert editor.errores == [2]
    assert editor.texto.document.cursor_position_row == 1  # Ctrl+E fue a la línea 2


def test_enter_mantiene_la_sangria():
    # Bajar a la línea 2 ("    MOVE p1"), ir al final, Enter y escribir
    abajo = "\x1b[B"
    with create_pipe_input() as entrada:
        entrada.send_text(abajo + "\x1b[F" + "\r" + "OPENI" + CTRL_S + CTRL_Q)
        guardados = []
        editor = Editor("pick", list(PROGRAMA), lambda l: guardados.append(l) or [],
                        input=entrada, output=DummyOutput())
        editor.correr()
    assert guardados[0][2] == "    OPENI"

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


# -- mensajes y aspecto --------------------------------------------------------

def texto_de(fragmentos):
    return "".join(t for _, t, *_ in fragmentos)


def test_error_con_motivo_lo_dice_en_la_barra():
    editor, _ = correr(CTRL_S + CTRL_Q, lambda l: [(2, "falta la coma antes de 50")])
    assert editor.errores == [2]
    assert editor.mensaje == "Error de sintaxis en la línea 2: falta la coma antes de 50"
    assert editor.estilo_mensaje == "barra.aviso"


def test_error_sin_motivo_muestra_el_codigo_de_la_linea():
    editor, _ = correr(CTRL_S + CTRL_Q, lambda l: [2])
    assert editor.mensaje == "Error de sintaxis en la línea 2: «MOVE p1»"


def test_varios_errores_y_ctrl_e_dice_cual():
    lineas = [".PROGRAM pick()", "    MOVE p1", "    APPRO p1 50", ".END"]
    editor, _ = correr(CTRL_S + CTRL_E + CTRL_E + CTRL_Q, lambda l: [3, (2, "sin motivo claro")], lineas)
    assert editor.errores == [2, 3]
    assert editor.texto.document.cursor_position_row == 2  # 1.ª vez a la línea 2, 2.ª a la 3
    assert editor.mensaje == "Línea 3 (2 de 2): «APPRO p1 50»"


def test_excepcion_con_numero_de_linea():
    def falla(lineas):
        raise SyntaxError("Falta .END al final del programa", ("", 3, 0, ""))

    editor, _ = correr(CTRL_S + CTRL_Q, falla)
    assert editor.mensaje == "No se guardó (línea 3): Falta .END al final del programa"
    assert editor.estilo_mensaje == "barra.error"


def test_pestana_barra_y_atajos():
    from vplus_idle.editor import vista

    editor, _ = correr("x" + CTRL_Q + CTRL_Q, lambda l: [])
    assert texto_de(vista.pestana(editor)) == " pick ●   prueba"
    barra = texto_de(vista.barra(editor))
    assert barra.startswith("  línea 1, col 2   ● sin guardar   Hay cambios sin guardar")
    assert vista.estilo_barra(editor) == "class:banda-barra.aviso"
    assert texto_de(vista.atajos()).startswith(" Ctrl+S guardar   Ctrl+Q salir")


def test_guardado_pinta_la_barra_de_verde():
    from vplus_idle.editor import vista

    editor, _ = correr(CTRL_S + CTRL_Q, lambda l: [])
    assert "✓ guardado" in texto_de(vista.barra(editor))
    assert editor.mensaje == "Guardado en prueba" and vista.estilo_barra(editor) == "class:banda-barra.ok"

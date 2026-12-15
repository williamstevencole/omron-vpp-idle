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
    assert texto_de(vista.pestana(editor)) == " pick ● "
    assert texto_de(vista.destino(editor)) == "  prueba"
    barra = texto_de(vista.barra(editor))
    assert barra.startswith(" línea 1, col 2   ● sin guardar   Hay cambios sin guardar")
    assert vista.estilo_barra(editor) == "class:ed-banda-barra.aviso"
    assert texto_de(vista.atajos()).startswith(" Ctrl+S guardar   Ctrl+Q salir")


def test_pestana_sin_cambios_tiene_el_mismo_ancho():
    from vplus_idle.editor import vista

    editor = Editor("pick", list(PROGRAMA), lambda l: [])
    assert texto_de(vista.pestana(editor)) == " pick   "
    assert vista.ancho_pestana(editor) == len(" pick ● ")


def test_guardado_pinta_la_barra_de_verde():
    from vplus_idle.editor import vista

    editor, _ = correr(CTRL_S + CTRL_Q, lambda l: [])
    assert "✓ guardado" in texto_de(vista.barra(editor))
    assert editor.mensaje == "Guardado en prueba" and vista.estilo_barra(editor) == "class:ed-banda-barra.ok"


# -- como vista del área de la pantalla ------------------------------------------

def test_vista_del_area():
    from prompt_toolkit.key_binding import KeyBindings
    from prompt_toolkit.layout import FloatContainer

    editor = Editor("pick", list(PROGRAMA), lambda l: [])
    assert isinstance(editor.contenedor(), FloatContainer)   # con el menú de completado
    assert editor.contenedor() is editor.contenedor()
    assert isinstance(editor.teclas(), KeyBindings)
    assert editor.foco() is editor.texto
    assert editor.estilo() is not None


def pulsar(editor, tecla):
    """Corre el atajo de una tecla como lo haría la pantalla (sin aplicación)."""
    from prompt_toolkit.keys import Keys
    nombre = {"c-s": Keys.ControlS, "c-q": Keys.ControlQ, "c-e": Keys.ControlE}[tecla]
    (atajo,) = [b for b in editor.teclas().bindings if b.keys == (nombre,)]
    atajo.handler(None)


def test_salir_llama_a_al_terminar():
    editor = Editor("pick", list(PROGRAMA), lambda l: [])
    resultados = []
    editor.al_terminar = resultados.append
    pulsar(editor, "c-s")
    pulsar(editor, "c-q")
    assert len(resultados) == 1
    assert resultados[0].guardado and resultados[0].lineas == PROGRAMA


def test_salir_con_cambios_no_termina_a_la_primera():
    editor = Editor("pick", list(PROGRAMA), lambda l: [])
    resultados = []
    editor.al_terminar = resultados.append
    editor.texto.text = "x" + editor.texto.text
    pulsar(editor, "c-q")
    assert resultados == []
    assert editor.banda()["titular"] == "¿Salir sin guardar?"
    pulsar(editor, "c-q")
    assert not resultados[0].guardado and resultados[0].lineas[0] == "x.PROGRAM pick()"


def test_correr_no_deja_al_terminar_puesto():
    editor, r = correr(CTRL_Q, lambda l: [])
    assert editor.al_terminar is None and not r.guardado


def test_en_area_sin_pantalla_corre_el_editor():
    from vplus_idle.consola.app import IDLE

    if not hasattr(IDLE, "en_area"):
        import pytest
        pytest.skip("en_area todavía no está en la consola")
    idle = IDLE(interactivo=False)
    with create_pipe_input() as entrada:
        entrada.send_text(";x" + CTRL_S + CTRL_Q)
        editor = Editor("pick", list(PROGRAMA), lambda l: [], input=entrada, output=DummyOutput())
        r = idle.en_area(editor)
    assert r.guardado and r.lineas[0] == ";x.PROGRAM pick()"


# -- lo que dice la franja -----------------------------------------------------------

def test_banda_mientras_se_edita():
    editor = Editor("pick", list(PROGRAMA), lambda l: [], destino="ACE · módulo pick")
    assert editor.banda() == {"animo": "normal", "titular": "Editando pick",
                              "linea2": "ACE · módulo pick", "linea3": "Ctrl+S guarda, Ctrl+Q sale."}


def test_banda_guardado_con_un_error():
    lineas = [".PROGRAM pick()", "    APPRO alimentador 50", ".END"]
    editor = Editor("pick", lineas, lambda l: [(2, "falta la coma antes de 50")])
    pulsar(editor, "c-s")
    assert editor.banda() == {"animo": "error", "titular": "Guardado con un error",
                              "linea2": "Línea 2: APPRO alimentador 50", "linea3": "Ctrl+E lleva a la línea."}
    assert editor.mensaje == "Error de sintaxis en la línea 2: falta la coma antes de 50"
    editor.texto.text = "x" + editor.texto.text    # al editar, vuelve a "Editando"
    assert editor.banda()["animo"] == "normal"


def test_banda_varios_errores_y_guardado_bien():
    lineas = [".PROGRAM pick()", "    MOVE p1", "    APPRO p1 50", ".END"]
    editor = Editor("pick", lineas, lambda l: [2, 3])
    pulsar(editor, "c-s")
    assert editor.banda()["titular"] == "Guardado con 2 errores"
    pulsar(editor, "c-e")
    assert editor.banda()["linea2"] == "Línea 2: MOVE p1"

    editor = Editor("pick", list(PROGRAMA), lambda l: [], destino="simulador")
    pulsar(editor, "c-s")
    assert editor.banda()["animo"] == "listo" and editor.banda()["linea2"] == "simulador"


def test_banda_si_no_se_guardo():
    def falla(lineas):
        raise ValueError("La última línea debe ser .END")

    editor = Editor("pick", list(PROGRAMA), falla)
    pulsar(editor, "c-s")
    assert editor.banda()["animo"] == "error" and editor.banda()["titular"] == "No se guardó"
    assert editor.banda()["linea2"] == "La última línea debe ser .END"


def test_atajos_bajan_de_linea_sin_cortarse():
    from vplus_idle.editor import vista

    texto = texto_de(vista.atajos(60))
    assert all(len(linea) <= 60 for linea in texto.split("\n"))
    assert "\n Ctrl+E ir al error" in texto or "\n Tab completar o sangría" in texto
    assert "\n" not in texto_de(vista.atajos())


def test_no_sugiere_nada_sin_una_palabra_empezada():
    # Al apretar Enter la línea nueva copia la sangría: no debe abrirse el menú con todo
    from prompt_toolkit.completion import CompleteEvent
    from prompt_toolkit.document import Document
    from vplus_idle.editor.editor import CompletarPalabra
    c = CompletarPalabra(["SPEED", "SIGNAL", "MOVE"])
    evento = CompleteEvent(text_inserted=True)
    for texto in ("", "    ", "SPEED 30\n    ", "MOVE p1, "):
        assert list(c.get_completions(Document(texto), evento)) == [], repr(texto)
    assert [x.text for x in c.get_completions(Document("    sp"), evento)] == ["SPEED"]

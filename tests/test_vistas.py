"""El contrato de las vistas del área (vistas.Vista): el jog y el editor lo cumplen."""

import pytest
from prompt_toolkit.output import DummyOutput

from vplus_idle.backends import Simulador
from vplus_idle.consola.jog import Jog
from vplus_idle.consola.pantalla import Pantalla
from vplus_idle.editor import Editor
from vplus_idle.vistas import EstadoBanda, Vista


def _jog():
    return Jog(Simulador(potencia=True), en_hilo=False, output=DummyOutput())


def _editor():
    return Editor("pick", [".PROGRAM pick()", ".END"], lambda lineas: [])


@pytest.mark.parametrize("hacer", [_jog, _editor], ids=["jog", "editor"])
def test_jog_y_editor_cumplen_el_contrato(hacer):
    vista = hacer()
    assert isinstance(vista, Vista)
    assert vista.contenedor() is not None and vista.teclas() is not None
    assert isinstance(vista.banda(), EstadoBanda)


def test_lo_que_no_cumple_el_contrato_no_entra_al_area():
    class Incompleta:
        def contenedor(self):
            return None

    assert not isinstance(Incompleta(), Vista)
    with pytest.raises(TypeError):     # antes de tocar la pantalla
        Pantalla.en_area(object.__new__(Pantalla), Incompleta())

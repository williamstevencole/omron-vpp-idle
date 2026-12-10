"""omron_ace.programas: texto de programas y módulos, con salidas reales del emulador."""

import pytest

from omron_ace.programas import (
    leer_mdirectory, lineas_con_error, nombre_del_programa, nombre_sin_firma, plantilla, revisar,
)

# Salida real de MDIRECTORY en el emulador de ACE 4.8 (con un módulo sin guardar)
MDIRECTORY = """     .MODULE a.ace_srvr
     .MODULE a.pmgr
M  .MODULE idle_mod
     .MODULE program0"""


def test_leer_mdirectory():
    modulos = leer_mdirectory(MDIRECTORY)
    assert [m.nombre for m in modulos] == ["a.ace_srvr", "a.pmgr", "idle_mod", "program0"]
    assert [m.nombre for m in modulos if not m.de_sistema] == ["idle_mod", "program0"]
    assert [m.nombre for m in modulos if m.modificado] == ["idle_mod"]


@pytest.mark.parametrize("firma, nombre", [
    ("program0()", "program0"),
    ("get_queue_size(queue_index, size)", "get_queue_size"),
    ("sv.q_mgr", "sv.q_mgr"),
])
def test_nombre_sin_firma(firma, nombre):
    assert nombre_sin_firma(firma) == nombre


def test_nombre_del_programa():
    assert nombre_del_programa(["", ".PROGRAM pick.place(a, b)", ".END"]) == "pick.place"
    with pytest.raises(ValueError):
        nombre_del_programa(["MOVE p1"])


def test_revisar():
    assert revisar(plantilla("nuevo")) == []
    assert "La última línea debe ser .END" in revisar([".PROGRAM x()", "MOVE p"])
    assert any("más de un .PROGRAM" in p for p in revisar([".PROGRAM a()", ".END", ".PROGRAM b()", ".END"]))


def test_lineas_con_error():
    # Así devolvió ListP un programa con "MOVE (" en el emulador
    listado = [".PROGRAM idle_malo()", "        x = 1", "?      MOVE (", "        IF x THEN", ".END"]
    assert lineas_con_error(listado) == [3]

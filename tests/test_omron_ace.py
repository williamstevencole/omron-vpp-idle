"""omron_ace: lo que no necesita la DLL (constantes de V+ y detección del emulador)."""

import pytest

from omron_ace.emulador import EstadoAce, analizar_procesos, leer_offset
from omron_ace.vplus import motivos_inrange


@pytest.mark.parametrize("linea, esperado", [
    # Formato real de ACE 4.8 (observado en el emulador)
    ('"C:\\...\\ACEEmulator.exe" silent=yes com=0 portoffset=1020 root="C:\\x"', 1020),
    ("ACEEmulator.exe --portoffset=2020", 2020),
    ("ACEEmulator.exe --portoffset 3030", 3030),
    ("ACEEmulator.exe noportoffset=9", None),
    ("", None),
    (None, None),
])
def test_leer_offset(linea, esperado):
    assert leer_offset(linea) == esperado


def test_analizar_procesos_con_emulador():
    estado = analizar_procesos([
        {"Name": "Ace.AppMgr.exe", "ProcessId": 1, "CommandLine": "Ace.AppMgr.exe"},
        {"Name": "ACEEmulator.exe", "ProcessId": 2, "CommandLine": "x portoffset=1020"},
    ])
    assert estado.ace_abierto
    assert estado.emuladores == [(2, 1020)]
    assert estado.offset_unico == 1020


def test_ace_abierto_sin_proyecto_online():
    estado = analizar_procesos([{"Name": "Ace.AppMgr.exe", "ProcessId": 1}])
    assert estado.offset_unico is None
    assert "no hay un controlador emulado" in estado.resumen()


def test_varios_emuladores_no_tienen_offset_unico():
    estado = EstadoAce(ace_abierto=True, emuladores=[(1, 1020), (2, 2020)])
    assert estado.offset_unico is None


def test_ace_cerrado():
    assert EstadoAce().resumen() == "ACE no está abierto."


def test_motivos_inrange():
    assert motivos_inrange(0) == []
    assert motivos_inrange(2) == ["articulacion 2 en su limite"]
    assert motivos_inrange(16384 + 1) == ["articulacion 1 en su limite", "demasiado lejos"]

"""omron_ace: lo que no necesita la DLL (constantes de V+ y detección del emulador)."""

import os

import pytest

from omron_ace import emulador
from omron_ace.emulador import EstadoAce, analizar_procesos, carpetas_bin_ace, leer_offset, resolver_ace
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


def _ace_falso(base, version, con_dll=True):
    bin_ace = base / "OMRON" / f"ACE {version}" / "bin"
    carpeta = bin_ace / "Modules" / "Ace"
    carpeta.mkdir(parents=True)
    if con_dll:
        (carpeta / "Ace.Communication.dll").write_bytes(b"")
    return bin_ace


def test_carpetas_bin_ace_ordena_por_version_numerica(tmp_path):
    _ace_falso(tmp_path, "4.7")
    _ace_falso(tmp_path, "4.10")
    _ace_falso(tmp_path, "4.8")
    rutas = carpetas_bin_ace([str(tmp_path)])
    assert [os.path.basename(os.path.dirname(r)) for r in rutas] == ["ACE 4.10", "ACE 4.8", "ACE 4.7"]


def test_resolver_ace_usa_la_version_mas_nueva_con_dll(tmp_path, monkeypatch):
    _ace_falso(tmp_path, "4.7")
    _ace_falso(tmp_path, "4.8", con_dll=False)
    monkeypatch.delenv("ACE_BIN", raising=False)
    monkeypatch.setattr(emulador, "carpetas_bin_ace", lambda: carpetas_bin_ace([str(tmp_path)]))
    bin_ace, dll = resolver_ace()
    assert bin_ace.endswith(os.path.join("ACE 4.7", "bin"))
    assert dll.endswith(os.path.join("Modules", "Ace", "Ace.Communication.dll"))
    assert os.path.exists(dll)


def test_resolver_ace_respeta_ace_bin(tmp_path, monkeypatch):
    forzada = tmp_path / "otra ruta" / "bin"
    monkeypatch.setenv("ACE_BIN", str(forzada))
    bin_ace, dll = resolver_ace()
    assert bin_ace == str(forzada)
    assert dll == str(forzada / "Modules" / "Ace" / "Ace.Communication.dll")

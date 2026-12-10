"""El simulador de V+ y su evaluador de expresiones."""

from pathlib import Path

import pytest

from vplus_idle.backends import Simulador
from vplus_idle.backends.simulador.expresiones import evaluar

EJEMPLO = Path(__file__).resolve().parent.parent / "ejemplos" / "ejemplo.v2"


@pytest.mark.parametrize("expr, esperado", [
    ("3*2+1", 7),
    ("2^3", 8),
    ("SQRT(16)", 4.0),
    ("x > 1 AND x < 5", True),
    ("x <> 3", False),
    ("NOT x = 3", False),
])
def test_evaluar(expr, esperado):
    assert evaluar(expr, {"X": 3}) == esperado


def test_evaluar_variable_no_definida():
    with pytest.raises(NameError):
        evaluar("y + 1", {})


def test_mover_requiere_potencia():
    sim = Simulador()
    r = sim.ejecutar("DO MOVE TRANS(100,450,200,0,180,0)")
    assert not r.ok and "ENABLE POWER" in r.texto


def test_mover_actualiza_la_pose():
    sim = Simulador()
    sim.ejecutar("ENABLE POWER")
    r = sim.ejecutar("DO MOVE TRANS(100,450,200,0,180,0)")
    assert r.ok and r.tipo == "movimiento"
    assert sim.pose[:3] == [100.0, 450.0, 200.0]


def test_programa_de_ejemplo():
    import re

    sim = Simulador()
    contenido = EJEMPLO.read_text(encoding="latin-1")
    for bloque in re.findall(r"^\.PROGRAM.*?^\.END[^\S\n]*$", contenido, flags=re.M | re.S | re.I):
        assert sim.ejecutar(bloque).ok
    sim.ejecutar("ENABLE POWER")
    r = sim.ejecutar("EXECUTE pick")
    assert r.ok
    assert "Piezas movidas: 3" in r.texto
    assert sim.pinza_abierta  # dejar() termina con OPENI


def test_if_not_en_un_programa():
    sim = Simulador()
    sim.ejecutar('.PROGRAM t()\n    listo = 0\n    IF NOT listo THEN\n        PRINT "ok"\n    END\n.END')
    r = sim.ejecutar("EXECUTE t")
    assert r.ok and "ok" in r.texto


def test_ciclo_infinito_se_corta():
    sim = Simulador()
    sim.ejecutar(".PROGRAM loop()\n    WHILE 1 = 1 DO\n        x = 1\n    END\n.END")
    r = sim.ejecutar("EXECUTE loop")
    assert not r.ok and "10000 pasos" in r.texto


def test_while_con_cuerpo_vacio_se_corta():
    sim = Simulador()
    sim.ejecutar(".PROGRAM loop()\n    WHILE 1 = 1 DO\n    END\n.END")
    assert not sim.ejecutar("EXECUTE loop").ok


def test_comando_desconocido():
    r = Simulador().ejecutar("FOO")
    assert not r.ok and r.tipo == "error"


def test_programas_del_simulador():
    sim = Simulador()
    assert sim.modulos() == {}
    assert sim.guardar_programa([".PROGRAM saludo()", "    PRINT \"hola\"", "", "    x = 1", ".END"]) == []
    assert sim.modulos() == {"simulador": ["saludo"]}
    assert sim.leer_programa("saludo") == [".PROGRAM saludo()", '    PRINT "hola"', "", "    x = 1", ".END"]
    assert sim.leer_programa("otro") is None
    assert "hola" in sim.ejecutar("EXECUTE saludo").texto


def test_guardar_programa_sin_end_falla():
    with pytest.raises(SyntaxError):
        Simulador().guardar_programa([".PROGRAM x()", "    x = 1"])

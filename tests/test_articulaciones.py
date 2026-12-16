"""La regla de las articulaciones (consola/articulaciones.py): la misma en el panel,
el jog y la ficha."""

from omron_ace.identidad import Articulacion
from vplus_idle.consola import articulaciones as a

HOMBRO = Articulacion("J1", False, "Hombro (giro de la base)", -135.0, 135.0, "hombro")
VERTICAL = Articulacion("J3", True, "Eje vertical (crece hacia abajo)", 0.0, 180.0)
SIN_LIMITES = Articulacion("J4", False, "Muñeca: giro")


def test_valor_alinea_la_unidad_en_dos_columnas():
    assert a.valor(-44.414, "°") == "-44.41 ° "
    assert a.valor(92.5, "mm") == "92.50 mm"
    assert len(a.valor(1, "°")) == len(a.valor(1, "mm"))


def test_limite_con_signo():
    assert [a.limite(x, "°") for x in (-135, 135, 0)] == ["-135°", "+135°", "0°"]
    assert a.limite(180.0, "mm") == "+180 mm" and a.limite(None, "°") == "—"


def test_fuera_de_los_limites():
    assert a.fuera(HOMBRO, 136) and a.fuera(HOMBRO, -140)
    assert not a.fuera(HOMBRO, 135) and not a.fuera(HOMBRO, None)
    assert not a.fuera(SIN_LIMITES, 9999) and not a.fuera(None, 9999)


def test_nombre_corto():
    assert a.corto(HOMBRO) == "hombro"
    assert a.corto(VERTICAL) == "eje vertical"        # sin corto: de la descripción
    assert a.corto(SIN_LIMITES) == "muñeca: giro" and a.corto(None) == ""


def test_regla_con_cero_y_aguja():
    antes, despues, fuera = a.regla(-75, -150, 150, 11)
    assert antes.startswith("├") and despues.endswith("┤") and not fuera
    assert "┼" in despues                               # -75 a la izquierda del cero
    assert len(antes) + 1 + len(despues) == 11
    assert a.regla(500, -150, 150, 11)[1] == "" and a.regla(500, -150, 150, 11)[2]   # al extremo
    assert "".join(a.trazo(0, 180, 7)) == "├─────┤"     # sin cero adentro: sin ┼

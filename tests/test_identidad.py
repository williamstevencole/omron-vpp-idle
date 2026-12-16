"""Qué robot es: la salida de ID y el tipo de cada articulación."""

from omron_ace.identidad import (articulaciones, con_limites_leidos, leer_id, limites_de_catalogo,
                                 tipo_de_robot)

from conftest import RobotFalso


def test_leer_id_del_emulador():
    i = leer_id(RobotFalso.TEXTO_ID)
    assert i.serie_controlador == "3000-0000000"
    assert i.controlador == "Product Emulator"
    assert i.codigo_robot == "5430-0 1000-0-0 6"
    assert i.robot == "i4 350L 180mm Robot."
    assert i.version.startswith("6.102C9")


def test_leer_id_vacio_o_raro():
    assert leer_id("").robot == ""
    assert leer_id("algo que no es ID").controlador == ""


def test_articulaciones_scara_y_6_ejes():
    scara = articulaciones("i4 350L 180mm Robot.", 4)
    assert [a.unidad for a in scara] == ["°", "°", "mm", "°"]
    assert tipo_de_robot("Viper s650", 6) == "6 ejes"
    assert all(a.unidad == "°" for a in articulaciones("Viper s650", 6))
    assert [a.nombre for a in articulaciones("raro", 5)] == ["J1", "J2", "J3", "J4", "J5"]


def test_limites_de_catalogo():
    i4 = articulaciones("i4 350L 180mm Robot.", 4)
    assert [(a.minimo, a.maximo) for a in i4] == [(-135, 135), (-135, 135), (0, 180), (-360, 360)]
    assert all(a.con_limites for a in i4)
    assert [a.corto for a in i4] == ["hombro", "codo", "vertical", "muñeca"]
    assert limites_de_catalogo("Viper s650")[1] == (-190.0, 45.0)
    assert limites_de_catalogo("eCobra 600") == []
    raro = articulaciones("raro", 5)
    assert all(a.minimo is None and a.maximo is None and not a.con_limites for a in raro)


def test_limites_explicitos_y_leidos():
    arts = articulaciones("", 2, [(-10.0, 10.0)])
    assert (arts[0].minimo, arts[0].maximo) == (-10.0, 10.0) and arts[1].minimo is None
    leidas = con_limites_leidos(articulaciones("i4 350L", 4), [(-140.0, None), None])
    assert (leidas[0].minimo, leidas[0].maximo) == (-140.0, 135.0)
    assert (leidas[1].minimo, leidas[1].maximo) == (-135.0, 135.0)


def test_joint_limits_por_biseccion():
    """AceRobot.joint_limits contra un INRANGE falso (si hay pythonnet y la DLL de ACE)."""
    import pytest
    try:
        from omron_ace.robot import AceRobot
    except Exception:  # noqa: BLE001 - sin ACE en esta PC
        pytest.skip("sin pythonnet o sin la DLL de ACE")

    limites = [(-135.0, 135.0), (-142.5, 142.5), (0.0, 180.0), (None, None)]

    class Falso(AceRobot):
        def __init__(self):
            pass

        def joints(self):
            return (10.0, 20.0, 50.0, 0.0)

        def eval(self, expr):
            valores = [float(v) for v in expr[len("inrange(#ppoint("):-2].split(",")]
            bits = 0
            for i, (v, (mn, mx)) in enumerate(zip(valores, limites)):
                if mn is not None and not mn <= v <= mx:
                    bits |= 1 << i
            return float(bits)

    assert Falso().joint_limits() == [(-135.0, 135.0), (-142.5, 142.5), (0.0, 180.0), (None, None)]


def test_limites_de_catalogo_i4h_con_la_carrera_del_nombre():
    from omron_ace.identidad import limites_de_catalogo
    assert limites_de_catalogo("i4 850H 410mm Robot.") == [(-152.0, 152.0), (-140.0, 140.0), (0.0, 410.0),
                                                           (-360.0, 360.0)]
    assert limites_de_catalogo("i4-650H 210mm")[2] == (0.0, 210.0)
    assert limites_de_catalogo("i4 750H")[2] == (None, None)     # sin carrera en el nombre: J3 sin límites

"""Qué robot es: la salida de ID y el tipo de cada articulación."""

from omron_ace.identidad import articulaciones, leer_id, tipo_de_robot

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

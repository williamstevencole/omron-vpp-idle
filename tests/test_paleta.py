"""Una sola paleta: los colores viven en vplus_idle/paleta.py y nada más los repite."""

import re
from pathlib import Path

import vplus_idle
from vplus_idle import paleta
from vplus_idle.mascota import ANIMOS, Cubo

_HEX = re.compile(r"#[0-9a-fA-F]{6}\b")


def test_ningun_color_suelto_fuera_de_la_paleta():
    raiz = Path(vplus_idle.__file__).parent
    sueltos = [f"{p.relative_to(raiz)}: {m}" for p in raiz.rglob("*.py") if p.name != "paleta.py"
               for m in _HEX.findall(p.read_text(encoding="utf-8"))]
    assert sueltos == []


def test_los_ojos_de_cubo_tienen_el_color_de_la_franja():
    for nombre, animo in ANIMOS.items():
        assert animo.color == paleta.tono(nombre).color
    assert paleta.tono("feliz") == paleta.TONOS["listo"]
    assert paleta.tono("raro") == paleta.TONOS["normal"]


def test_la_luz_de_cubo_y_el_punto_del_panel_son_del_mismo_color():
    cubo = Cubo()
    for clave, ficha in (("sim", "Simulador"), ("emulador", "Emulador de ACE"), ("real", "ROBOT REAL")):
        cubo.conexion = clave
        assert cubo.led == paleta.color_conexion(ficha) == paleta.CONEXION[clave]
    assert paleta.color_conexion("otra cosa") == paleta.SECUNDARIO

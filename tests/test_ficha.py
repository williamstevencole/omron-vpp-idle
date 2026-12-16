"""Ficha del robot: /robot, al conectar y el panel lateral."""

from rich.console import Console

from vplus_idle.consola import IDLE
from vplus_idle.consola.comandos import COMANDOS, ejecutar_comando
from vplus_idle.consola.lateral import panel_lateral

from conftest import RobotFalso

import pytest


@pytest.fixture
def idle():
    i = IDLE(interactivo=False)
    i.consola = Console(record=True, width=120, force_terminal=False)
    yield i
    i.cerrar_backend()


def salida(idle):
    return idle.consola.export_text(clear=False)


def test_robot_registrado():
    assert "/robot" in COMANDOS


def test_robot_en_el_simulador(idle):
    ejecutar_comando(idle, "/robot")
    texto = salida(idle)
    assert "Robot simulado" in texto and "Simulador" in texto
    assert "J6" in texto and "Sin cinemática" in texto


def test_al_conectar_muestra_la_ficha(idle, robot_falso):
    ejecutar_comando(idle, "/conectar 1020")
    texto = salida(idle)
    assert "i4 350L 180mm Robot." in texto and "SCARA" in texto
    assert "Product Emulator" in texto
    assert "92.500 mm" in texto and "-44.400 °" in texto
    assert "Eje vertical" in texto


def test_robot_con_ace(idle, robot_falso):
    ejecutar_comando(idle, "/conectar 1020")
    idle.consola.export_text(clear=True)
    ejecutar_comando(idle, "/info")
    assert "Articulaciones" in salida(idle)


def test_ficha_si_falla_id(robot_falso, monkeypatch):
    def falla(self):
        raise RuntimeError("sin ID")
    monkeypatch.setattr(RobotFalso, "ident", falla)
    from vplus_idle.backends import BackendAce
    b = BackendAce("127.0.0.1", 1020)
    try:
        f = b.ficha()
        assert f.modelo == "?" and len(f.juntas) == 4
    finally:
        b.cerrar()


def _texto(fragmentos):
    return "".join(t for _, t in fragmentos)


def test_robot_muestra_los_limites(idle, robot_falso):
    ejecutar_comando(idle, "/conectar 1020")
    idle.backend.limites_leidos.wait(2)
    idle.consola.export_text(clear=True)
    ejecutar_comando(idle, "/robot")
    texto = salida(idle)
    assert "Mínimo" in texto and "Máximo" in texto
    assert "-135°" in texto and "+180 mm" in texto
    assert "de catálogo" in texto


def test_limites_leidos_del_controlador(robot_falso, monkeypatch):
    monkeypatch.setattr(RobotFalso, "joint_limits",
                        lambda self: [(-100.0, 100.0), (None, 120.0), (0.0, 170.0), None], raising=False)
    from vplus_idle.backends import BackendAce
    b = BackendAce("127.0.0.1", 1020)
    try:
        assert b.limites_leidos.wait(2)
        arts = b.ficha().articulaciones
        assert (arts[0].minimo, arts[0].maximo) == (-100.0, 100.0)
        assert (arts[1].minimo, arts[1].maximo) == (-135.0, 120.0)     # el mínimo, del catálogo
        assert (arts[3].minimo, arts[3].maximo) == (-360.0, 360.0)
        assert "controlador" in b.ficha().origen_limites
    finally:
        b.cerrar()


def test_si_falla_la_lectura_quedan_los_de_catalogo(robot_falso, monkeypatch):
    def falla(self):
        raise RuntimeError("sin INRANGE")
    monkeypatch.setattr(RobotFalso, "joint_limits", falla, raising=False)
    from vplus_idle.backends import BackendAce
    b = BackendAce("127.0.0.1", 1020)
    try:
        assert b.limites_leidos.wait(2)
        assert b.ficha().articulaciones[2].maximo == 180.0
        assert "catálogo" in b.ficha().origen_limites
    finally:
        b.cerrar()


def _texto(fragmentos):
    return "".join(t for _, t in fragmentos)


def _lineas(fragmentos):
    return _texto(fragmentos).split("\n")


def test_panel_lateral_con_ace(idle, robot_falso):
    ejecutar_comando(idle, "/conectar 1020")
    idle.backend.limites_leidos.wait(2)
    texto = _texto(panel_lateral(idle, 40))
    assert "i4 350L 180mm" in texto and "Robot." not in texto and "SCARA de 4 ejes" in texto
    assert "Product Emulator, eV+ 6.102C9" in texto
    assert "● Emulador de ACE" in texto and "127.0.0.1:1020" in texto
    assert "Estado" in texto and "50 %" in texto and "█" in texto
    assert "J1 hombro" in texto and "-44.40 °" in texto
    assert "J3 vertical" in texto and "92.50 mm" in texto
    assert "-135°" in texto and "+135°" in texto and "+180 mm" in texto
    assert "├" in texto and "┃" in texto and "┤" in texto
    assert "Efector" in texto and "/robot muestra la ficha completa" in texto
    assert "Robot real" not in texto


def test_panel_lateral_se_adapta_al_ancho(idle, robot_falso):
    ejecutar_comando(idle, "/conectar 1020")
    for ancho in (34, 45, 70):
        lineas = _lineas(panel_lateral(idle, ancho))
        assert {len(l) for l in lineas if l} == {ancho}
        reglas = [l for l in lineas if "├" in l or "┤" in l]
        assert len(reglas) == 4 and all(len(r.strip()) == ancho - 6 for r in reglas)


def test_panel_lateral_aguja_y_cero(idle, robot_falso):
    ejecutar_comando(idle, "/conectar 1020")
    lineas = _lineas(panel_lateral(idle, 34))
    j1 = next(i for i, l in enumerate(lineas) if "J1 hombro" in l)
    regla, limites = lineas[j1 + 1].strip(), lineas[j1 + 2]
    # -44.4 en [-135, 135]: la aguja antes del cero ┼, que está al medio
    assert regla.index("┃") < regla.index("┼") == (len(regla) - 1) // 2 + (len(regla) - 1) % 2
    assert limites.strip().startswith("-135°") and limites.rstrip().endswith("+135°")
    j3 = next(i for i, l in enumerate(lineas) if "J3 vertical" in l)
    assert "┼" not in lineas[j3 + 1]                     # J3 va de 0 a 180: sin cero adentro


def test_regla_fuera_de_rango():
    from vplus_idle.consola.articulaciones import regla
    antes, despues, fuera = regla(200, -180, 180, 11)
    assert fuera and antes == "├────┼────" and despues == ""
    antes, despues, fuera = regla(0, 0, 100, 11)
    assert not fuera and antes == "" and despues.endswith("┤") and "┼" not in despues


def test_panel_lateral_sin_limites_no_dibuja_regla(idle, robot_falso, monkeypatch):
    import omron_ace.identidad as identidad
    monkeypatch.setattr(identidad, "LIMITES_DE_CATALOGO", [])
    ejecutar_comando(idle, "/conectar 1020")
    idle.backend.limites_leidos.wait(2)
    texto = _texto(panel_lateral(idle, 34))
    assert "J1 hombro" in texto and "├" not in texto and "┃" not in texto


def test_panel_lateral_robot_real(idle, robot_falso):
    from vplus_idle.backends import BackendAce
    idle.backend = BackendAce("192.168.0.10", 0, real=True)
    lineas = _lineas(panel_lateral(idle, 50))
    assert lineas[0].startswith("  Robot real   velocidad limitada al 10 %")
    assert "● Robot real" in _texto(panel_lateral(idle, 50))
    assert "Robot real" in _lineas(panel_lateral(idle, 34))[0]


def test_panel_lateral_del_simulador(idle):
    texto = _texto(panel_lateral(idle, 34))
    assert "Robot simulado" in texto and "● Simulador" in texto and "local, sin ACE" in texto
    assert "(sin cinemática)" in texto and "Efector" in texto
    assert texto.count("-180°") == 6 and texto.count("+180°") == 6


def test_panel_lateral_colores_de_la_conexion(idle):
    estilos = {t: e for e, t in panel_lateral(idle, 34)}
    assert "#5f9ee0" in estilos["●"]
    assert "bg:#17191c" in estilos["Articulaciones"] and "bg:#1c1f23" in estilos["│ "]


def test_simulador_no_pasa_de_180():
    from vplus_idle.backends.simulador import Simulador
    sim = Simulador(potencia=True)
    sim.mover_articulacion(1, 500)
    assert sim.juntas[0] == 180.0
    sim.mover_articulacion(1, -1000)
    assert sim.juntas[0] == -180.0

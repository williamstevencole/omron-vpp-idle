"""BackendAce: la conexión que llega tarde se cierra sola, y la salud del enlace
(estado_enlace) que usan el panel lateral y la franja para no mostrar datos viejos."""

import sys
import threading
import time
from types import SimpleNamespace

import pytest

from vplus_idle.backends.base import EstadoEnlace
from vplus_idle.backends.simulador import Simulador
from vplus_idle.consola import banda
from vplus_idle.consola.lateral import panel_lateral
from vplus_idle.mascota import Cubo

from conftest import RobotFalso


def _texto(fragmentos):
    return "".join(t for _, t in fragmentos)


def _esperar(condicion, segundos=3.0):
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        if condicion():
            return True
        time.sleep(0.01)
    return condicion()


# -- conexión abandonada ---------------------------------------------------------
def _conexion_lenta(monkeypatch, cierre_falla=False):
    """AceRobot que no responde hasta que la prueba suelte 'seguir'."""
    seguir = threading.Event()
    creados = []

    class RobotLento(RobotFalso):
        def close(self):
            self.cerrado = True
            if cierre_falla:
                raise RuntimeError("la DLL se quejó al cerrar")

    def fabrica(*args, **kwargs):
        seguir.wait(5)
        r = RobotLento(*args, **kwargs)
        creados.append(r)
        return r

    monkeypatch.setattr(sys.modules["omron_ace.robot"], "AceRobot", fabrica)
    return seguir, creados


def test_conexion_que_llega_tarde_se_cierra(robot_falso, monkeypatch):
    from vplus_idle.backends import BackendAce

    seguir, creados = _conexion_lenta(monkeypatch)
    with pytest.raises(ConnectionError, match="no respondió"):
        BackendAce("127.0.0.1", 1020, timeout=0.05)
    seguir.set()                    # el controlador por fin responde
    assert _esperar(lambda: creados and creados[0].cerrado)


def test_conexion_tardia_que_falla_al_cerrar_no_revienta(robot_falso, monkeypatch):
    from vplus_idle.backends import BackendAce

    from vplus_idle.backends.ace import conexion

    registrados = []
    monkeypatch.setattr(conexion, "_log", SimpleNamespace(
        warning=lambda msj, *a: registrados.append(msj % a),
        exception=lambda msj, *a: registrados.append(msj % a)))
    seguir, creados = _conexion_lenta(monkeypatch, cierre_falla=True)
    with pytest.raises(ConnectionError):
        BackendAce("127.0.0.1", 1020, timeout=0.05)
    seguir.set()
    assert _esperar(lambda: creados and creados[0].cerrado)
    assert _esperar(lambda: any("No pude cerrar la conexión abandonada" in m for m in registrados))


def test_conexion_a_tiempo_no_se_cierra(backend_ace, robot_falso):
    assert not robot_falso[0].cerrado
    assert backend_ace.robot is robot_falso[0]


# -- salud del enlace ------------------------------------------------------------
def test_estado_enlace_vencido():
    assert not EstadoEnlace().vencido
    assert not EstadoEnlace(hace=1.5).vencido
    assert EstadoEnlace(hace=2.5).vencido
    assert EstadoEnlace(hace=None).vencido
    assert EstadoEnlace(error="Connection lost", hace=0.1).vencido


def test_simulador_siempre_sano():
    assert not Simulador().estado_enlace.vencido


def test_ace_sano_al_conectar(backend_ace):
    e = backend_ace.estado_enlace
    assert not e.vencido and e.error == ""
    assert backend_ace.ultima_lectura is not None


def test_ace_lectura_que_falla(backend_ace, robot_falso):
    def caido():
        raise ConnectionError("Connection lost\nrastro de .NET")

    robot_falso[0].where = caido
    backend_ace.refrescar()
    e = backend_ace.estado_enlace
    assert e.vencido and e.error == "Connection lost"
    assert "Connection lost" in backend_ace.ultimo_error

    del robot_falso[0].where         # vuelve el enlace
    backend_ace.refrescar()
    assert not backend_ace.estado_enlace.vencido


def test_ace_hilo_marca_la_lectura_mala(backend_ace, robot_falso):
    def caido():
        raise ConnectionError("Connection lost")

    robot_falso[0].joints = caido
    assert _esperar(lambda: backend_ace.estado_enlace.error == "Connection lost")


def test_ace_sin_lecturas_recientes(backend_ace, monkeypatch):
    backend_ace._parar.set()         # el hilo deja de leer
    backend_ace._ultima_lectura = time.monotonic() - 7
    e = backend_ace.estado_enlace
    assert e.vencido and e.error == "" and e.hace >= 7


# -- panel lateral y franja ----------------------------------------------------------
class _Enlace:
    """Envuelve un Simulador para que diga que su enlace está caído."""

    def __init__(self, enlace):
        self._sim = Simulador()
        self.estado_enlace = enlace

    def __getattr__(self, nombre):
        return getattr(self._sim, nombre)


def _idle(enlace=None):
    backend = _Enlace(enlace) if enlace is not None else Simulador()
    return SimpleNamespace(cubo=Cubo(), backend=backend, ultimo_error=None)


def test_panel_lateral_al_dia_no_avisa():
    texto = _texto(panel_lateral(_idle(), 40))
    assert "Sin datos" not in texto


def test_panel_lateral_con_datos_viejos():
    fragmentos = panel_lateral(_idle(EstadoEnlace(error="Connection lost", hace=5.2)), 40)
    texto = _texto(fragmentos)
    assert "Sin datos hace 5 s" in texto
    assert "Connection lost" in texto
    # los valores siguen (la última posición conocida), pero atenuados
    estilos = {t.strip(): e for e, t in fragmentos}
    assert "#6c6f69" in estilos["400.00"]          # Y del efector
    assert "#f2b300" in next(e for e, t in fragmentos if "Sin datos" in t)


def test_panel_lateral_sin_ninguna_lectura():
    texto = _texto(panel_lateral(_idle(EstadoEnlace(hace=None)), 40))
    assert "Sin datos del controlador" in texto


def test_banda_listo_con_datos_viejos():
    idle = _idle(EstadoEnlace(error="Connection lost", hace=3.0))
    idle.cubo.poner("listo")
    e = banda.estado(idle, comando="WHERE")
    assert e.viejo and e.linea3 == "Sin datos hace 3 s: Connection lost"
    assert "X 0.00" in e.linea2                    # la última posición, atenuada al dibujar
    fragmentos = banda.dibujar(idle, e, 120, "grande")
    assert any(est == banda.TENUE and "X 0.00" in t for est, t in fragmentos)
    assert any(est == banda.AVISO and "Sin datos" in t for est, t in fragmentos)


def test_banda_en_reposo_con_datos_viejos():
    e = banda.estado(_idle(EstadoEnlace(hace=4.0)))
    assert e.viejo and e.linea3 == "Sin datos hace 4 s"
    assert "Sin datos hace 4 s" in _texto(banda.dibujar(_idle(EstadoEnlace(hace=4.0)), e, 120, "compacta"))


def test_banda_al_dia_no_avisa():
    e = banda.estado(_idle())
    assert not e.viejo and "Sin datos" not in e.linea3

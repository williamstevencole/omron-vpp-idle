"""El contrato Backend: los dos backends lo cumplen y la consola no pregunta de qué clase son."""

import re
from pathlib import Path

import pytest

from vplus_idle.backends import Backend, BackendBase, Capacidad, Simulador, fabrica


def test_el_simulador_cumple_el_contrato():
    assert isinstance(Simulador(), Backend)


def test_ace_cumple_el_contrato(backend_ace):
    assert isinstance(backend_ace, Backend)


def test_la_base_lanza_sin_la_capacidad():
    class Minimo(BackendBase):
        def ejecutar(self, linea):
            ...

        def estado_corto(self):
            return ""

        def ficha(self):
            ...

    b = Minimo()
    assert isinstance(b, Backend) and not b.capacidades and not b.real
    with pytest.raises(NotImplementedError, match="detener"):
        b.detener()


def test_capacidades(backend_ace):
    sim = Simulador()
    assert Capacidad.EXPORTAR in sim.capacidades and Capacidad.CONTROLADOR not in sim.capacidades
    assert {Capacidad.CONTROLADOR, Capacidad.FONDO, Capacidad.PANICO} <= backend_ace.capacidades
    assert Capacidad.EXPORTAR not in backend_ace.capacidades


def test_la_fabrica_arma_el_simulador():
    assert isinstance(fabrica.simulador(), Simulador)
    assert fabrica.es_ip("192.168.0.10") and not fabrica.es_ip("192.168.0")


def test_la_consola_no_conoce_las_clases_de_backend():
    consola = Path(__file__).parents[1] / "src" / "vplus_idle" / "consola"
    for archivo in consola.glob("*.py"):
        codigo = archivo.read_text(encoding="utf-8")
        assert not re.search(r"(import .*|isinstance\(.*)\b(BackendAce|Simulador)\b", codigo), archivo.name

"""Posiciones guardadas, jog, salida en vivo y programas en segundo plano."""

import pytest
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput
from rich.console import Console

from omron_ace.posiciones import es_nombre_valido, leer_listl
from vplus_idle.backends import Simulador
from vplus_idle.consola import IDLE
from vplus_idle.consola.comandos import AYUDA_COMANDOS, ejecutar_comando
from vplus_idle.consola.jog import Jog


@pytest.fixture
def idle():
    i = IDLE(interactivo=False)
    i.consola = Console(record=True, width=160, force_terminal=False)
    yield i
    i.cerrar_backend()


@pytest.fixture
def con_ace(idle, robot_falso):
    ejecutar_comando(idle, "/conectar 1020")
    return robot_falso[0]


def salida(idle):
    return idle.consola.export_text(clear=False)


def test_comandos_en_la_ayuda():
    for c in ("/puntos", "/aqui", "/punto", "/ir", "/subir", "/jog", "/correr"):
        assert c in AYUDA_COMANDOS


# ---------------------------------------------------------------------------
# LISTL
# ---------------------------------------------------------------------------
def test_leer_listl_una_linea_por_posicion():
    texto = ("pick       196.595  -190.892   151.470     0.000   180.000   -36.806\n"
             "place      210.023   176.011   151.470     0.000   180.000  -120.928\n")
    pos = leer_listl(texto)
    assert [p.nombre for p in pos] == ["pick", "place"]
    assert pos[0].valores == (196.595, -190.892, 151.47, 0.0, 180.0, -36.806)
    assert not pos[0].precision


def test_leer_listl_nombre_largo_y_precision_y_ruido():
    texto = ("  X/JT1   Y/JT2   Z/JT3   y/JT4   p   r\n"
             "una.posicion.larga\n"
             "   1.0  2.0  3.0  0  180  0\n"
             "#casa     -44.4   88.8   92.5   44.4\n"
             "*Undefined*\n")
    pos = leer_listl(texto)
    assert [p.nombre for p in pos] == ["una.posicion.larga", "#casa"]
    assert pos[1].precision and len(pos[1].valores) == 4


def test_nombres_validos():
    assert es_nombre_valido("pick") and es_nombre_valido("p1.a")
    assert not es_nombre_valido("1p") and not es_nombre_valido("con espacio") and not es_nombre_valido("")


# ---------------------------------------------------------------------------
# /puntos, /aqui, /punto, /ir, /subir
# ---------------------------------------------------------------------------
def test_puntos_marca_si_son_alcanzables(idle, con_ace):
    ejecutar_comando(idle, "/puntos")
    texto = salida(idle)
    assert "pick" in texto and "196.595" in texto and "✓" in texto
    assert "lejos" in texto and "✗ demasiado lejos" in texto


def test_puntos_en_el_simulador(idle):
    ejecutar_comando(idle, "/puntos")
    assert "No hay posiciones guardadas" in salida(idle)
    idle.backend.ejecutar("HERE casa")
    ejecutar_comando(idle, "/puntos")
    assert "casa" in salida(idle) and "?" in salida(idle)   # sin cinemática, no sabe


def test_aqui_guarda_la_posicion_actual(idle, con_ace):
    ejecutar_comando(idle, "/aqui casa")
    assert "do here casa" in con_ace.enviados and "casa guardada" in salida(idle)


def test_aqui_rechaza_nombres_invalidos(idle, con_ace):
    ejecutar_comando(idle, "/aqui 1casa")
    assert "Uso: /aqui" in salida(idle) and "do here 1casa" not in con_ace.enviados


def test_punto_define_sin_moverse_y_avisa_si_no_alcanza(idle, con_ace):
    ejecutar_comando(idle, "/punto mesa 300 0 150")
    assert con_ace.posiciones["mesa"] == [300.0, 0.0, 150.0, 0.0, 180.0, 180.0]
    assert "mesa definida" in salida(idle)
    ejecutar_comando(idle, "/punto fuera 800 0 150")
    assert "NO es alcanzable" in salida(idle)
    assert not any(e.startswith("do move") for e in con_ace.enviados)


def test_ir_se_acerca_y_baja_recto(idle, con_ace):
    ejecutar_comando(idle, "/ir pick")
    assert con_ace.enviados[-2:] == ["do APPRO pick, 50", "do MOVES pick"]
    ejecutar_comando(idle, "/ir pick 20")
    assert "do APPRO pick, 20" in con_ace.enviados
    ejecutar_comando(idle, "/ir pick 0")                # sin aproximación: directo
    assert con_ace.enviados[-1] == "do MOVES pick" and con_ace.enviados[-2] != "do APPRO pick, 0"


def test_ir_no_se_mueve_si_no_alcanza(idle, con_ace):
    antes = list(con_ace.enviados)
    ejecutar_comando(idle, "/ir lejos")
    assert "no es alcanzable" in salida(idle) and con_ace.enviados == antes


def test_subir(idle, con_ace):
    ejecutar_comando(idle, "/subir")
    ejecutar_comando(idle, "/subir 15")
    assert con_ace.enviados[-2:] == ["do DEPARTS 50", "do DEPARTS 15"]


def test_ir_en_el_simulador(idle):
    for linea in ("ENABLE POWER", "SET mesa = TRANS(100,450,200,0,180,0)"):
        idle.backend.ejecutar(linea)
    ejecutar_comando(idle, "/ir mesa")
    assert idle.backend.pose[:3] == [100.0, 450.0, 200.0]


# ---------------------------------------------------------------------------
# Jog
# ---------------------------------------------------------------------------
DERECHA, IZQUIERDA, ARRIBA, ABAJO = "\x1b[C", "\x1b[D", "\x1b[A", "\x1b[B"


def jog(backend, teclas, real=False):
    with create_pipe_input() as entrada:
        entrada.send_text(teclas)
        j = Jog(backend, real=real, en_hilo=False, input=entrada, output=DummyOutput())
        return j.correr(), j


def test_jog_mueve_en_pasos():
    sim = Simulador(potencia=True)
    x, y, z = sim.pose[:3]
    n, j = jog(sim, DERECHA + "2" + ARRIBA + ARRIBA + "3" + "s" + "q")
    assert n == 4
    assert sim.pose[:3] == [x + 1, y + 20, z - 50]
    assert j.mensaje == ("ok", "Z -50 mm")


def test_jog_giro_en_grados():
    sim = Simulador(potencia=True)
    roll = sim.pose[5]
    jog(sim, "2..,q")
    assert sim.pose[5] == roll + 5


def test_jog_muestra_el_error_sin_salir():
    sim = Simulador()                       # sin potencia
    n, j = jog(sim, DERECHA + "q")
    assert n == 0 and j.mensaje[0] == "error" and "Potencia" in j.mensaje[1]


def test_jog_real_no_ofrece_50_mm():
    sim = Simulador(potencia=True)
    x = sim.pose[0]
    jog(sim, "3" + DERECHA + "q", real=True)   # "3" no existe: sigue en 1 mm
    assert sim.pose[0] == x + 1


def test_jog_con_ace_mueve_recto(backend_ace, robot_falso):
    jog(backend_ace, "2" + IZQUIERDA + "q")
    assert robot_falso[0].enviados[-1].startswith("do moves trans(")


def test_jog_dibuja_posicion_y_paso():
    sim = Simulador(potencia=True)
    texto = "".join(t for _, t in Jog(sim, titulo="SIM", output=DummyOutput())._dibujar())
    assert "JOG cartesiano" in texto and "1 mm / 1°" in texto and "PgUp/PgDn" in texto


# ---------------------------------------------------------------------------
# Salida en vivo y /correr
# ---------------------------------------------------------------------------
def test_type_de_un_programa_aparece_en_vivo(idle, con_ace):
    con_ace.salida(0, "Pieza 3 de 10\r\n")
    assert "▏Pieza 3 de 10" in salida(idle)


def test_correr_deja_la_consola_libre(idle, con_ace):
    ejecutar_comando(idle, "/correr pick")
    b = idle.backend
    assert "execute pick" in con_ace.enviados and b.en_fondo == "pick"
    assert "segundo plano" in salida(idle)
    # Mientras corre: los comandos de monitor funcionan, los que mueven no
    assert b.ejecutar("WHERE").ok
    r = b.ejecutar("MOVE p1")
    assert not r.ok and "pick está corriendo" in r.texto
    # Termina: el hilo de la barra lo nota, recupera el robot y avisa
    con_ace.corriendo = False
    b._fin_de_fondo()
    assert b.en_fondo is None and con_ace.enviados[-1] == "take_robot"
    assert "Programa pick terminado" in salida(idle)


def test_correr_con_error(idle, con_ace):
    ejecutar_comando(idle, "/correr pick")
    con_ace.error = -610
    idle.backend._fin_de_fondo()
    assert "pick terminó con error -610" in salida(idle)


def test_correr_programa_que_no_existe(idle, con_ace):
    ejecutar_comando(idle, "/correr no_existe")
    assert "Undefined program" in salida(idle) and idle.backend.en_fondo is None


def test_correr_en_el_simulador_ejecuta_directo(idle):
    idle.backend.ejecutar('.PROGRAM hola()\n    TYPE "hola"\n.END')
    ejecutar_comando(idle, "/correr hola")
    assert "Programa HOLA terminado" in salida(idle)

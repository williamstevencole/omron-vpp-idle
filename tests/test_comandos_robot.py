"""Posiciones guardadas, jog, salida en vivo y programas en segundo plano."""

import pytest
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput
from rich.console import Console

from omron_ace.errores import VPlusError
from omron_ace.posiciones import es_nombre_valido, leer_listl
from vplus_idle.backends import BackendBase, Capacidad, Simulador
from vplus_idle.consola import IDLE
from vplus_idle.consola.comandos import ejecutar_comando, entradas
from vplus_idle.consola.jog import Jog
from vplus_idle.consola.jog.vista import dibujar
from vplus_idle.vistas import EstadoBanda

from conftest import esperar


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
    en_la_ayuda = {e.nombre for e in entradas()}
    for c in ("/puntos", "/aqui", "/punto", "/ir", "/jog", "/correr"):
        assert c in en_la_ayuda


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
# /puntos, /aqui, /punto, /ir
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


TAB = "\t"


# -- modo pasos (M) ----------------------------------------------------------
def test_jog_articular_es_el_modo_por_defecto_y_elige_con_el_numero():
    sim = Simulador(potencia=True)
    j2, j3 = sim.juntas[1], sim.juntas[2]
    n, j = jog(sim, "m" + "2" + DERECHA + DERECHA + "3" + "+" + IZQUIERDA + "q")
    assert n == 3
    assert sim.juntas[1] == j2 + 2 and sim.juntas[2] == j3 - 5
    assert j.mensaje == ("ok", "J3 -5")


def test_jog_articular_flechas_verticales_cambian_de_articulacion():
    sim = Simulador(potencia=True)
    j = Jog(sim, en_hilo=False, output=DummyOutput())
    j.elegir_junta(6)
    j.elegir_junta(7)                       # no existe: se queda en J6
    assert j.junta == 6
    _, j = jog(sim, ABAJO + ABAJO + ARRIBA + "q")
    assert j.junta == 2


def test_jog_mundo_en_pasos_con_tab():
    sim = Simulador(potencia=True)
    x, y, z = sim.pose[:3]
    n, j = jog(sim, TAB + "m" + DERECHA + "+" + ARRIBA + ARRIBA + "+" + "\x1b[6~" + "q")
    assert n == 4
    assert sim.pose[:3] == [x + 1, y + 20, z - 50]
    assert j.mensaje == ("ok", "Z -50 mm")


def test_jog_mundo_giro_en_grados():
    sim = Simulador(potencia=True)
    roll = sim.pose[5]
    jog(sim, TAB + "m+..,q")
    assert sim.pose[5] == roll + 5


def test_jog_pasos_muestra_el_error_sin_salir():
    sim = Simulador()                       # sin potencia
    n, j = jog(sim, "m" + DERECHA + "q")
    assert n == 0 and j.mensaje[0] == "error" and "Potencia" in j.mensaje[1]


def test_jog_pasos_real_no_ofrece_el_paso_grande():
    sim = Simulador(potencia=True)
    j1 = sim.juntas[0]
    jog(sim, "m+++" + DERECHA + "q", real=True)   # sube hasta 5°, no hasta 15°
    assert sim.juntas[0] == j1 + 5


def test_jog_pasos_con_ace_usa_drive(backend_ace, robot_falso):
    jog(backend_ace, "m4" + IZQUIERDA + "q")
    assert "do drive 4, -1, 100" in robot_falso[0].enviados


# -- modo continuo (por defecto) ---------------------------------------------
class JogFalso(BackendBase):
    """Registra las llamadas del jog continuo, como las haría el controlador."""

    capacidades = frozenset({Capacidad.JOG_CONTINUO, Capacidad.JOG_MUNDO})

    def __init__(self, falla=None):
        self.llamadas, self.falla, self.pose = [], falla, (0.0,) * 6

    def jog_mover(self, eje, signo, velocidad):
        if self.falla:
            raise self.falla
        self.llamadas.append(("mover", eje, signo, velocidad))
        return self.pose

    def jog_detener(self):
        self.llamadas.append(("detener",))

    def jog_terminar(self):
        self.llamadas.append(("terminar",))

    def mover_relativo(self, **delta):
        self.llamadas.append(("paso", delta))
        return self.pose


def panel(backend, real=False):
    return Jog(backend, real=real, en_hilo=False, output=DummyOutput())


def test_jog_continuo_se_mueve_mientras_la_tecla_sigue_apretada():
    b = JogFalso()
    j = panel(b)
    j.pulsar("dx", 1, ahora=0.0)
    for t in (0.05, 0.3, 0.5):              # antes de la primera repetición del teclado
        j.tick(ahora=t)
    for t in (0.55, 0.6, 0.65):             # repeticiones automáticas
        j.pulsar("dx", 1, ahora=t)
        j.tick(ahora=t + 0.01)
    assert b.llamadas == [("mover", "dx", 1, 10)] * 6 and j.moviendo
    j.tick(ahora=0.9)                       # no llegó otra repetición: se soltó
    assert b.llamadas[-1] == ("detener",) and not j.moviendo and j.movimientos == 1


def test_jog_continuo_cambia_de_direccion_y_velocidad():
    b = JogFalso()
    j = panel(b)
    j.cambiar_nivel(1)
    j.pulsar("dy", 1, ahora=0.0)
    j.tick(ahora=0.01)
    j.pulsar("dy", -1, ahora=0.02)          # otra flecha: cambia de dirección enseguida
    j.tick(ahora=0.03)
    assert b.llamadas == [("mover", "dy", 1, 20), ("mover", "dy", -1, 20)]


def test_jog_continuo_espacio_para_y_al_salir_se_termina():
    b = JogFalso()
    j = panel(b)
    j.pulsar("dz", 1, ahora=0.0)
    j.tick(ahora=0.01)
    j.soltar()                              # Espacio
    j.tick(ahora=0.02)
    assert b.llamadas[-1] == ("detener",)
    j.terminar()
    assert b.llamadas[-1] == ("terminar",)


def test_jog_continuo_no_disponible_pasa_a_pasos():
    b = JogFalso(falla=RuntimeError("Jog: not supported"))
    j = panel(b)
    j.pulsar("dx", 1, ahora=0.0)
    j.tick(ahora=0.01)
    assert not j.continuo and "Sigo en modo pasos" in j.mensaje[1]
    assert j.aviso == "Jog continuo no disponible: Jog: not supported"
    j.pulsar("dx", 1)                       # ahora es un paso de 1 mm
    assert b.llamadas == [("terminar",), ("paso", {"dx": 1})]   # devolvió el robot y siguió en pasos
    j.mensaje = ("ok", "J1 -5")             # el aviso no se borra al mover
    assert ("class:jog-error", j.aviso) in dibujar(j)
    b.falla = None
    j.continuo_posible and setattr(j, "continuo", True)
    j.aviso, j._usado = "", False           # lo que hace M: reintentar
    j.pulsar("dx", 1, ahora=1.0)
    j.tick(ahora=1.01)
    assert b.llamadas[-1][0] == "mover"


def test_jog_pasar_a_pasos_devuelve_el_robot_antes_del_primer_paso():
    b = JogFalso()
    j = panel(b)
    j.pulsar("dx", 1, ahora=0.0)
    j.tick(ahora=0.01)                      # continuo: idle.jog tiene el robot
    j.continuo = False                      # M
    j.pulsar("dx", 1)                       # un paso: antes hay que terminar idle.jog
    assert b.llamadas == [("mover", "dx", 1, 10), ("detener",), ("terminar",), ("paso", {"dx": 1})]
    j.terminar()                            # al salir no lo termina dos veces
    assert b.llamadas.count(("terminar",)) == 1


def test_jog_salir_despues_de_cambiar_de_modo_termina_el_continuo():
    b = JogFalso()
    j = panel(b)
    j.pulsar("dx", 1, ahora=0.0)
    j.tick(ahora=0.01)
    j.continuo = False                      # M, sin mover en pasos
    j.continuo = True                       # M otra vez
    j.terminar()                            # Esc
    assert b.llamadas[-1] == ("terminar",)


def test_jog_continuo_error_de_potencia_no_cambia_de_modo():
    j = panel(Simulador())                  # sin potencia: ValueError
    j.pulsar("dx", 1, ahora=0.0)
    j.tick(ahora=0.01)
    assert j.continuo and j.mensaje[0] == "error" and "Potencia" in j.mensaje[1]


def test_jog_continuo_real_ofrece_todas_las_velocidades_del_monitor():
    j = panel(JogFalso(), real=True)
    assert j.niveles == [10, 20, 35, 50, 75, 100]


def test_jog_continuo_en_el_simulador_avanza_con_el_tiempo():
    sim = Simulador(potencia=True)
    x = sim.pose[0]
    sim.jog_mover("dx", 1, 20)
    sim._jog_t -= 0.1                       # pasaron 0,1 s
    sim.jog_mover("dx", 1, 20)
    assert sim.pose[0] == pytest.approx(x + 20 * 2.5 * 0.1, abs=0.5)


class _JogQueSueltaAlLeer(Jog):
    """Simula soltar() en el hilo de las teclas justo después de que tick() lee la
    tecla: la primera lectura la devuelve y la borra."""

    soltar_al_leer = False

    @property
    def tecla(self):
        valor = self._tecla
        if self.soltar_al_leer and valor is not None:
            self.soltar_al_leer = False
            self._tecla = None
        return valor

    @tecla.setter
    def tecla(self, valor):
        self._tecla = valor


def test_jog_continuo_soltar_entre_lecturas_no_rompe_tick():
    b = JogFalso()
    j = _JogQueSueltaAlLeer(b, en_hilo=False, output=DummyOutput())
    j.pulsar("dx", 1, ahora=0.0)
    j.soltar_al_leer = True
    j.tick(ahora=0.01)                      # antes: TypeError al desempaquetar None
    assert b.llamadas == [("mover", "dx", 1, 10)]
    j.tick(ahora=0.02)                      # ya se soltó: se detiene
    assert b.llamadas[-1] == ("detener",) and not j.moviendo


def test_jog_tick_no_borra_una_tecla_apretada_mientras_se_detenia():
    b = JogFalso()
    j = panel(b)
    j.pulsar("dx", 1, ahora=0.0)
    j.tick(ahora=0.01)
    detener = b.jog_detener

    def detener_y_apretar_otra():
        detener()
        j.pulsar("dy", 1, ahora=1.0)        # llega otra tecla mientras se detiene

    b.jog_detener = detener_y_apretar_otra
    j.tick(ahora=0.9)                       # la primera expiró
    assert j.tecla == ("dy", 1)


def test_jog_bucle_sobrevive_a_un_error_inesperado():
    b = JogFalso()
    j = Jog(b)
    j.al_terminar = lambda r: None
    j.pulsar("dx", 1)
    j._en_jog = j.moviendo = True           # el robot se estaba moviendo
    tick = j.tick
    fallos = []

    def tick_que_falla(ahora=None):
        if not fallos:
            fallos.append(1)
            raise RuntimeError("algo raro")
        tick(ahora)

    j.tick = tick_que_falla
    j.al_abrir()
    assert esperar(lambda: "algo raro" in j.aviso)  # lo último que hace _fallo_inesperado
    assert j._hilo.is_alive()               # el hilo sigue
    assert not j.moviendo and j.tecla is None and ("detener",) in b.llamadas
    assert j.mensaje == ("error", "algo raro") and "algo raro" in j.aviso
    assert j.banda().linea2 != "Moviendo…"
    j.pulsar("dy", 1)                       # y el jog vuelve a responder
    assert esperar(lambda: ("mover", "dy", 1, 10) in b.llamadas)
    j.al_cerrar()


def test_jog_al_cerrar_desde_otro_hilo():
    import threading
    b = JogFalso()
    j = Jog(b)
    j.al_terminar = lambda r: None
    j.al_abrir()
    j.pulsar("dx", 1)
    assert esperar(lambda: b.llamadas)      # el hilo ya está moviendo
    cierre = threading.Thread(target=j.al_cerrar)
    cierre.start()
    cierre.join(timeout=2)
    assert not cierre.is_alive() and j._hilo is None and b.llamadas[-1] == ("terminar",)


def test_jog_continuo_con_ace_usa_el_programa_idle_jog(backend_ace, robot_falso):
    r = robot_falso[0]
    backend_ace.jog_mover("j2", -1, 20)
    backend_ace.jog_mover("j2", -1, 20)
    backend_ace.jog_mover("dz", 1, 25)         # otro eje: cambia lo que mueve
    backend_ace.jog_detener()
    assert r.jogs == [("open",), ("move", 2, -4.0, 20), ("keep",),
                      ("move", 13, 15.0, 25), ("halt",)]
    assert backend_ace.juntas == (-44.4, 88.8, 92.5, 44.4)
    backend_ace.jog_terminar()                  # termina idle.jog y toma el robot
    assert r.jogs[-1] == ("close",) and r.enviados[-1] == "take_robot sin kill"


def test_jog_continuo_con_ace_error_durante_el_movimiento(backend_ace, robot_falso):
    r = robot_falso[0]
    r.jog_cae = "-1003 Joint 3 limit"
    backend_ace.jog_mover("j3", 1, 25)
    with pytest.raises(VPlusError, match="limit"):
        backend_ace.jog_mover("j3", 1, 25)


def test_jog_panel_devuelve_el_robot_si_el_continuo_falla(backend_ace, robot_falso):
    r = robot_falso[0]
    r.jog_error = "*Robot power off*"
    j = panel(backend_ace)
    j.pulsar("dx", 1, ahora=0.0)
    j.tick(ahora=0.01)
    assert not j.continuo and "Robot power off" in j.aviso


def test_programa_idle_jog_es_valido():
    from omron_ace import jog as programa
    from omron_ace.programas import nombre_del_programa
    assert nombre_del_programa(programa.LINEAS) == programa.PROGRAMA
    assert programa.LINEAS[-1] == ".END"
    assert sum(l.strip().startswith(("WHILE", "IF", "CASE")) for l in programa.LINEAS) == \
        sum(l.strip() == "END" for l in programa.LINEAS)


def _texto(j):
    return "".join(t for _, t in dibujar(j))


def test_jog_dibuja_articulaciones_y_resalta_la_elegida():
    j = panel(Simulador(potencia=True))
    texto = _texto(j)
    assert "Tab  Articular  Mundo" in texto and "M  Continuo  Pasos" in texto
    assert "+/- Velocidad  10  20  35  50  75  100  %" in texto
    assert ("class:jog-nivel-elegido", " 10 ") in dibujar(j)
    assert ("class:jog-opcion-elegida", " Articular ") in dibujar(j)
    assert "J6" in texto and "1-6 articulación" in texto and "Tab mundo" in texto
    assert "Esc volver a la consola" in texto and "Espacio para en seco" in texto
    assert "ACE" not in texto and "vel:" not in texto     # el estado lo muestra el panel lateral
    j.elegir_junta(3)
    dibujo = dibujar(j)
    assert ("class:jog-fila class:jog-numero-elegido", " 3 ") in dibujo
    assert ("class:jog-fila class:jog-caja-elegida", "┌───┐") in dibujo
    assert ("class:jog-fila class:jog-acento", "▎") in dibujo
    assert ("class:jog-fila class:jog-estado", "◀ ←  ▶ →") in dibujo
    assert ("class:jog-numero", " 1 ") in dibujo and ("class:jog-caja", "┌───┐") in dibujo
    assert _texto(j).count("◀ ←  ▶ →") == 1                        # flechas solo en la elegida


def _Art(nombre, descripcion, minimo=None, maximo=None, lineal=False):
    """Una omron_ace.identidad.Articulacion, sin nombre corto (sale de la descripción)."""
    from omron_ace.identidad import Articulacion
    return Articulacion(nombre, lineal, descripcion, minimo, maximo)


def _con_limites():
    sim = Simulador(potencia=True)
    sim.juntas = [0.0, -75.0, 90.0, 0.0]
    sim.articulaciones = [_Art("J1", "Hombro (giro de la base)", -140, 140), _Art("J2", "Codo", -150, 150),
                          _Art("J3", "Eje vertical", 0, 180, lineal=True), _Art("J4", "Muñeca")]
    return sim


def test_jog_dibuja_la_regla_con_los_limites_y_la_aguja():
    j = panel(_con_limites())
    filas = _texto(j).splitlines()
    i1 = next(i for i, f in enumerate(filas) if " J1 " in f)
    j1 = filas[i1]
    assert "0.00 °" in j1 and "-140° ├" in j1 and "┤ +140°" in j1
    assert "hombro" in filas[i1 + 1] and "└───┘" in filas[i1 + 1]    # debajo del nombre, atenuado
    assert j1.split("├")[1].split("┤")[0].count("┃") == 1           # la aguja en el centro (┼ tapado)
    j2 = next(f for f in filas if " J2 " in f)
    regla = j2.split("├")[1].split("┤")[0]
    assert regla.index("┃") < regla.index("┼")                       # -75 está a la izquierda del cero
    assert "90.00 mm" in next(f for f in filas if " J3 " in f)
    i4 = next(i for i, f in enumerate(filas) if " J4 " in f)
    assert "├" not in filas[i4] and "muñeca" in filas[i4 + 1]        # sin límites: sin regla
    assert all(len(f) <= 79 for f in filas)                          # cabe en 80 columnas
    assert len({f.index("├") for f in filas if "├" in f}) == 1       # reglas alineadas


def test_jog_marca_en_rojo_lo_que_esta_fuera_de_los_limites():
    sim = _con_limites()
    sim.juntas[0] = 150.0                     # J1 va de -140 a 140
    frag = dibujar(panel(sim))
    fuera = [t for e, t in frag if "jog-fuera" in e]
    assert "150.00 ° " in fuera and "┃" in fuera
    assert not any("jog-fuera" in e and "-75" in t for e, t in frag)   # J2 está dentro


def test_jog_la_regla_crece_con_el_ancho_de_la_terminal():
    from prompt_toolkit.data_structures import Size

    class Ancha(DummyOutput):
        def get_size(self):
            return Size(rows=40, columns=140)

    angosta = next(f for f in _texto(panel(_con_limites())).splitlines() if " J1 " in f)
    ancha = next(f for f in _texto(Jog(_con_limites(), en_hilo=False, output=Ancha())).splitlines()
                 if " J1 " in f)
    assert len(ancha) > len(angosta) and len(ancha) <= 139


def test_jog_mientras_se_mueve_dice_que_y_con_que_tecla():
    j = panel(Simulador(potencia=True))
    j.elegir_junta(4)
    j.moviendo, j.tecla = True, ("j4", 1)
    assert ("class:jog-moviendo", "▶ J4 +  moviendo mientras mantengas →") in dibujar(j)
    assert j.banda() == EstadoBanda("trabajando", "Jog articular, continuo", "Moviendo J4 en +",
                                    "Suelta la tecla para parar.")
    j.articular, j.tecla = False, ("dz", -1)
    assert "▼ Z −  moviendo mientras mantengas PgDn" in _texto(j)


def test_jog_en_pasos_muestra_los_tamanos_de_paso_y_las_teclas_de_mundo():
    j = panel(Simulador(potencia=True))
    j.continuo = False
    assert "+/- Paso  1  5  15  °" in _texto(j) and "+ - paso" in _texto(j)
    j.articular = False
    texto = _texto(j)
    assert "+/- Paso  1  10  50  mm" in texto and "PgUp PgDn" in texto and "Tab articular" in texto
    assert "400.00 mm" in texto


def test_jog_tramos_crecen_con_la_velocidad_hasta_un_tope():
    from vplus_idle.backends.ace import BackendAce
    assert BackendAce.paso_jog("j1", 10) == 2 and BackendAce.paso_jog("j1", 100) == 8
    assert BackendAce.paso_jog("dx", 10) == 6 and BackendAce.paso_jog("dz", 100) == 30


def test_jog_continuo_muestra_la_velocidad_real(backend_ace):
    backend_ace.velocidad = 10                # monitor del robot real
    j = panel(backend_ace)
    j.cambiar_nivel(1)
    assert j.nivel == "velocidad 20 % del monitor (≈2 % real)"


def test_jog_con_robot_de_4_articulaciones(backend_ace):
    backend_ace.leer_juntas()
    j = panel(backend_ace)
    assert j.n_juntas == 4
    texto = "".join(t for _, t in dibujar(j))
    assert "1-4 articulación" in texto and "J5" not in texto


def _area(j, ancho=100, alto=32):
    """El jog dibujado por su control en un área de ancho x alto, como texto."""
    c = j.contenedor().content.create_content(ancho, alto)
    return ["".join(t for _, t in c.get_line(i)) for i in range(c.line_count)]


def test_jog_toma_el_ancho_del_area_y_no_el_de_la_terminal():
    j = panel(_con_limites())               # la terminal (DummyOutput) tiene 80 columnas
    j.elegir_junta(4)
    lineas = _area(j, 100, 32)
    assert len(lineas) == 32 and all(len(l) <= 100 for l in lineas)
    j1 = next(l for l in lineas if " J1 " in l)
    assert len(j1.rstrip()) > 80                                      # usa las 100 del área
    assert all(len(l) <= 60 for l in _area(j, 60, 32))
    # Fila alta: la cajita del número en tres líneas, el nombre y debajo la descripción
    i = lineas.index(j1)
    assert "┌───┐" in lineas[i - 1] and "│ 1 │" in j1 and "└───┘  hombro" in lineas[i + 1]
    assert lineas[i + 2].strip() == ""                                # separación entre filas
    assert "▎ │ 4 │" in next(l for l in lineas if " J4 " in l)          # barra ámbar en la elegida
    # Selectores arriba; estado, explicación, separador y teclas pegados abajo
    assert lineas[1].strip().startswith("Tab  Articular  Mundo")
    assert lineas[-1].strip().endswith("Esc volver a la consola")
    i_sep = next(i for i, l in enumerate(lineas) if l.strip().startswith("────"))
    assert "Espacio para en seco" in lineas[i_sep - 2] and i_sep >= len(lineas) - 4


def test_jog_con_poco_alto_achica_las_filas():
    j = panel(_con_limites())
    lineas = _area(j, 100, 18)
    j1 = next(i for i, l in enumerate(lineas) if " J1 " in l)
    assert "┌───┐" not in "".join(lineas) and "hombro" in lineas[j1 + 1]
    assert any("Esc" in l for l in lineas)


def _evento():
    class Evento:
        app = None
    return Evento()


def _tecla(vista, *teclas):
    """Ejecuta lo que hace la vista con esas teclas, como lo haría la pantalla."""
    vista.teclas().get_bindings_for_keys(teclas)[-1].handler(_evento())


def test_jog_como_vista_del_area():
    from prompt_toolkit.key_binding import KeyBindings
    from prompt_toolkit.layout import Window

    sim = Simulador(potencia=True)
    j = Jog(sim, en_hilo=False)             # sin input/output: no abre una aplicación
    assert isinstance(j.contenedor(), Window) and j.foco() is j.contenedor()
    assert isinstance(j.teclas(), KeyBindings) and j.estilo() is not None
    resultados = []
    j.al_terminar = resultados.append
    j.al_abrir()
    j2 = sim.juntas[1]
    for teclas in (("m",), ("2",), ("right",), ("right",)):
        _tecla(j, *teclas)
    assert sim.juntas[1] == j2 + 2 and j.banda().animo == "normal"
    _tecla(j, "escape")
    assert resultados == [2] and j.app is None
    j.al_cerrar()


def test_jog_continuo_como_vista_para_el_hilo_al_cerrar():
    b = JogFalso()
    j = Jog(b)                              # con hilo, como en la consola
    j.al_terminar = lambda r: None
    j.al_abrir()
    assert j._hilo is not None and j._hilo.is_alive()
    j.pulsar("dx", 1)
    assert esperar(lambda: b.llamadas)
    j.al_cerrar()
    assert j._hilo is None and b.llamadas[0][0] == "mover" and b.llamadas[-1] == ("terminar",)


class _IdleFalso:
    """Lo que usa /jog de la consola. Sin pantalla, en_area corre la aplicación propia."""

    def __init__(self, backend, teclas=None, con_pantalla=False):
        self.backend, self.teclas, self.con_pantalla = backend, teclas, con_pantalla
        self.interactivo, self.vistas = True, []
        self.consola = Console(record=True, width=160, force_terminal=False)
        self.cubo = type("Cubo", (), {"poner": lambda self, animo: None})()

    def mostrar_error(self, texto):
        self.consola.print(texto)

    def en_area(self, vista):
        self.vistas.append(vista)
        vista.en_hilo = False
        if not self.con_pantalla:
            with create_pipe_input() as entrada:
                entrada.send_text(self.teclas)
                vista._input, vista._output = entrada, DummyOutput()
                return vista.correr()
        resultado = []
        vista.al_terminar = resultado.append
        vista.al_abrir()
        try:
            _tecla(vista, "m")
            _tecla(vista, "right")
            _tecla(vista, "q")
        finally:
            vista.al_cerrar()
        return resultado[0]


def test_comando_jog_usa_el_area_de_la_pantalla():
    sim = Simulador(potencia=True)
    j1 = sim.juntas[0]
    idle = _IdleFalso(sim, con_pantalla=True)
    ejecutar_comando(idle, "/jog")
    assert len(idle.vistas) == 1 and sim.juntas[0] == j1 + 1
    assert "Jog terminado: 1 movimiento(s)" in idle.consola.export_text()


def test_comando_jog_sin_pantalla_abre_su_aplicacion():
    sim = Simulador(potencia=True)
    j1 = sim.juntas[0]
    idle = _IdleFalso(sim, teclas="m" + DERECHA + DERECHA + "q")
    ejecutar_comando(idle, "/jog")
    assert sim.juntas[0] == j1 + 2 and idle.vistas[0].app is not None
    assert "Jog terminado: 2 movimiento(s)" in idle.consola.export_text()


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

"""Posiciones guardadas, jog, salida en vivo y programas en segundo plano."""

import pytest
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput
from rich.console import Console

from omron_ace.errores import VPlusError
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
    for c in ("/puntos", "/aqui", "/punto", "/ir", "/jog", "/correr"):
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
    n, j = jog(sim, "m" + "2" + ARRIBA + ARRIBA + "3" + "+" + ABAJO + "q")
    assert n == 3
    assert sim.juntas[1] == j2 + 2 and sim.juntas[2] == j3 - 5
    assert j.mensaje == ("ok", "J3 -5")


def test_jog_articular_flechas_laterales_cambian_de_articulacion():
    sim = Simulador(potencia=True)
    j = Jog(sim, en_hilo=False, output=DummyOutput())
    j.elegir_junta(6)
    j.elegir_junta(7)                       # no existe: se queda en J6
    assert j.junta == 6
    _, j = jog(sim, DERECHA + DERECHA + IZQUIERDA + "q")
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
    n, j = jog(sim, "m" + ARRIBA + "q")
    assert n == 0 and j.mensaje[0] == "error" and "Potencia" in j.mensaje[1]


def test_jog_pasos_real_no_ofrece_el_paso_grande():
    sim = Simulador(potencia=True)
    j1 = sim.juntas[0]
    jog(sim, "m+++" + ARRIBA + "q", real=True)   # sube hasta 5°, no hasta 15°
    assert sim.juntas[0] == j1 + 5


def test_jog_pasos_con_ace_usa_drive(backend_ace, robot_falso):
    jog(backend_ace, "m4" + ABAJO + "q")
    assert "do drive 4, -1, 100" in robot_falso[0].enviados


# -- modo continuo (por defecto) ---------------------------------------------
class JogFalso:
    """Registra las llamadas del jog continuo, como las haría el controlador."""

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
    assert ("class:error", "  " + j.aviso) in j._dibujar()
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
    return "".join(t for _, t in j._dibujar())


def test_jog_dibuja_articulaciones_y_resalta_la_elegida():
    j = panel(Simulador(potencia=True))
    texto = _texto(j)
    assert "Tab  Articular  Mundo" in texto and "M  Continuo  Pasos" in texto
    assert "+/- Velocidad  10  20  35  50  75  100  %" in texto
    assert ("class:nivel-elegido", " 10 ") in j._dibujar()
    assert ("class:opcion-elegida", " Articular ") in j._dibujar()
    assert "J6" in texto and "1-6 articulación" in texto and "Tab mundo" in texto
    assert "Esc volver a la consola" in texto and "Espacio para en seco" in texto
    j.elegir_junta(3)
    assert ("class:fila class:elegida", "J3 ") in j._dibujar()
    assert ("class:fila class:caja-elegida", " 3 ") in j._dibujar()
    assert "▲ ↑  ▼ ↓" in _texto(j)


class _Art:
    """Como omron_ace.identidad.Articulacion, con límites."""

    def __init__(self, nombre, descripcion, minimo=None, maximo=None, lineal=False):
        self.nombre, self.descripcion, self.lineal = nombre, descripcion, lineal
        self.minimo, self.maximo = minimo, maximo
        self.unidad = "mm" if lineal else "°"


def _con_limites():
    sim = Simulador(potencia=True)
    sim.juntas = [0.0, -75.0, 90.0, 0.0]
    sim.articulaciones = [_Art("J1", "Hombro (giro de la base)", -140, 140), _Art("J2", "Codo", -150, 150),
                          _Art("J3", "Eje vertical", 0, 180, lineal=True), _Art("J4", "Muñeca")]
    return sim


def test_jog_dibuja_la_regla_con_los_limites_y_la_aguja():
    j = panel(_con_limites())
    filas = _texto(j).splitlines()
    j1 = next(f for f in filas if " J1 " in f)
    assert "hombro" in j1 and "0.00°" in j1 and "-140° ├" in j1 and "┤ +140°" in j1
    assert j1.split("├")[1].split("┤")[0].count("┃") == 1           # la aguja en el centro (┼ tapado)
    j2 = next(f for f in filas if " J2 " in f)
    regla = j2.split("├")[1].split("┤")[0]
    assert regla.index("┃") < regla.index("┼")                       # -75 está a la izquierda del cero
    assert "90.00 mm" in next(f for f in filas if " J3 " in f)
    j4 = next(f for f in filas if " J4 " in f)
    assert "├" not in j4 and "muñeca" in j4                          # sin límites: sin regla
    assert all(len(f) <= 79 for f in filas)                          # cabe en 80 columnas
    assert len({f.index("├") for f in filas if "├" in f}) == 1       # reglas alineadas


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
    assert ("class:moviendo", "  ▲ J4 +  moviendo mientras mantengas ↑") in j._dibujar()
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
    texto = "".join(t for _, t in j._dibujar())
    assert "1-4 articulación" in texto and "J5" not in texto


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

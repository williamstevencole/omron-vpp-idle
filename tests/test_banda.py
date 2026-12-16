"""La franja de arriba de la pantalla: qué dice y cómo se dibuja en cada tamaño."""

from types import SimpleNamespace

import pytest

from vplus_idle.backends import Simulador
from vplus_idle.consola import banda
from vplus_idle.mascota import Cubo
from vplus_idle.vistas import EstadoBanda


@pytest.fixture
def idle():
    return SimpleNamespace(cubo=Cubo(), backend=Simulador(), ultimo_error=None)


def _texto(fragmentos):
    return "".join(t for _, t in fragmentos)


def _estilos_de(fragmentos, texto):
    return [e for e, t in fragmentos if texto in t]


def test_en_reposo_espera_un_comando(idle):
    e = banda.estado(idle)
    assert e.animo == "normal"
    assert e.titular == "Esperando un comando"
    assert e.linea3 == "Escribe V+, o / para ver los comandos."


def test_un_movimiento_que_corre(idle):
    idle.cubo.poner("trabajando")
    e = banda.estado(idle, ocupado="MOVE TRANS(250,0,150,0,180,180)", comando="MOVE TRANS(250,0,150,0,180,180)",
                     segundos=1.2)
    assert e.animo == "trabajando"
    assert e.titular == "Moviendo el robot"
    assert "MOVE TRANS(250,0,150,0,180,180)" in e.linea2
    assert e.linea3.startswith("1.2 s.") and "Ctrl+C" in e.linea3


def test_otra_cosa_que_corre_y_con_espera(idle):
    idle.cubo.poner("trabajando")
    assert banda.estado(idle, ocupado="SPEED 30", comando="SPEED 30").titular == "Ejecutando"
    # idle.con_espera pone a Cubo pensando y cambia lo que dice Pantalla.ocupado
    idle.cubo.poner("pensando")
    e = banda.estado(idle, ocupado="Leyendo las posiciones...", comando="/puntos")
    assert (e.animo, e.titular, e.linea2) == ("pensando", "Leyendo las posiciones", "/puntos")


def test_esperando_al_usuario(idle):
    e = banda.estado(idle, ocupado="/conectar", comando="/conectar", esperando="¿A qué te quieres conectar?")
    assert e.animo == "pensando"
    assert e.titular == "Esperando tu respuesta"
    assert e.linea2 == "¿A qué te quieres conectar?"


def test_error_con_el_ultimo_mensaje(idle):
    idle.cubo.poner("error")
    idle.ultimo_error = "-1002 Position out of range Jt 4\nmás detalle"
    e = banda.estado(idle, comando="DO MOVE p9")
    assert e.animo == "error"
    assert "DO MOVE p9" in e.titular
    assert e.linea2 == "-1002 Position out of range Jt 4"


def test_listo_muestra_la_posicion(idle):
    idle.cubo.poner("listo")
    e = banda.estado(idle, comando="DO MOVE p2")
    assert e.animo == "listo"
    assert e.linea2.startswith("X ") and "Z " in e.linea2


def test_animo_viejo_sin_nada_corriendo_es_reposo(idle):
    idle.cubo.poner("trabajando")   # quedó así, pero ya no corre nada
    assert banda.estado(idle).animo == "normal"


@pytest.mark.parametrize("filas,ancho,esperado", [
    (40, 100, "grande"), (28, 100, "cara"), (20, 100, "compacta"), (40, 30, "compacta"),
])
def test_tamano(filas, ancho, esperado):
    assert banda.tamano(filas, ancho) == esperado


@pytest.mark.parametrize("modo,filas_cubo", [("grande", 9), ("cara", 4)])
def test_dibujo_con_cubo_textos_y_torre(idle, modo, filas_cubo):
    idle.cubo.poner("error")
    idle.ultimo_error = "-1002 Position out of range Jt 4"
    e = banda.estado(idle, comando="MOVE pick")
    frag = banda.dibujar(idle, e, 96, modo)
    texto = _texto(frag)
    lineas = texto.split("\n")
    # una fila de aire arriba, el dibujo, y la última vacía (aire abajo)
    assert len(lineas) == filas_cubo + 2 == banda.ALTO[modo] - 1
    assert all(len(l) <= 96 for l in lineas)
    assert "▐█" in texto                               # Cubo
    assert "Falló MOVE pick" in texto and "-1002" in texto
    for nombre in banda.LUCES:                          # la torre, con los cuatro nombres
        assert nombre in texto
    # la luz del ánimo encendida, las demás apagadas
    assert f"bold {banda.TONOS['error'].color}" in _estilos_de(frag, "error")
    assert banda.TONOS["listo"].apagado in [e for e, t in frag if "█" in t]
    assert banda.TONOS["error"].color in [e for e, t in frag if "█" in t]


def test_sin_lugar_para_la_torre(idle):
    texto = _texto(banda.dibujar(idle, banda.estado(idle), 60, "grande"))
    assert "trabajando" not in texto and "Esperando un comando" in texto


def test_compacta_es_una_linea(idle):
    e = banda.estado(idle)
    frag = banda.dibujar(idle, e, 64, "compacta")
    texto = _texto(frag)
    assert "\n" not in texto and len(texto) <= 64
    assert "Esperando un comando" in texto and texto.count("■") == 4


def test_fondo_y_linea_segun_el_animo(idle):
    idle.cubo.poner("error")
    e = banda.estado(idle)
    assert banda.fondo(e) == "bg:#2a1f20"
    assert "#43282a" in banda.estilo_linea(e)


def test_torre_en_una_sola_columna(idle):
    frag = banda.dibujar(idle, banda.estado(idle), 120, "grande")
    filas = _texto(frag).split("\n")
    x = filas[0].index("▄▄▄▄")
    torre = [f[x:x + 4] for f in filas]
    # tapa, cuatro luces de 2 filas pegadas (sin huecos), base y poste
    assert torre[0] == "▄▄▄▄" and torre[1:9] == ["████"] * 8 and torre[9] == "▀▜▛▀" and torre[10] == " ▐▌ "


def test_ojos_del_color_del_animo(idle):
    idle.cubo.poner("trabajando")
    e = banda.estado(idle, ocupado="MOVE p1", comando="MOVE p1")
    frag = banda.dibujar(idle, e, 120, "grande")
    # los ojos (en negrita sobre la pantalla de Cubo, abiertos o parpadeando) en ámbar
    ojos = [s for s, t in frag if s.startswith("bold") and "bg:#141821" in s and t.strip()]
    assert ojos and all(banda.TONOS["trabajando"].color in s for s in ojos)


def test_barra_de_progreso_y_estado_de_una_vista(idle):
    e = banda.de_vista(EstadoBanda("trabajando", "Moviendo", "MOVE p1", progreso=0.5, detalle="Z 191.2 → 150.0"))
    texto = _texto(banda.dibujar(idle, e, 120, "grande"))
    assert "━━━━" in texto and "Z 191.2 → 150.0" in texto
    assert banda.de_vista(EstadoBanda("raro", "x")).animo == "normal"
    assert banda.de_vista(EstadoBanda("feliz", "x")).animo == "listo"

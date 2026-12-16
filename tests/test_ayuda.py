"""/ayuda agrupada por tema y el menú que sale al escribir /."""

from prompt_toolkit.document import Document
from rich.console import Console

from vplus_idle.consola import IDLE
from vplus_idle.consola.comandos import COMANDOS, GRUPOS, ejecutar_comando, entradas, panel_ayuda
from vplus_idle.consola.completado import CompletadorVPlus


def texto(ancho):
    c = Console(record=True, width=ancho, force_terminal=False)
    c.print(panel_ayuda(ancho))
    return c.export_text()


def opciones(escrito):
    idle = IDLE(interactivo=False)
    try:
        return list(CompletadorVPlus(idle).get_completions(Document(escrito), None))
    finally:
        idle.cerrar_backend()


def test_cada_comando_tiene_grupo_conocido_y_descripcion_corta():
    for nombre, c in COMANDOS.items():
        assert c.grupo in GRUPOS, nombre
        assert len(c.descripcion) <= 32, nombre
        assert "/" + nombre[1:] not in c.descripcion, nombre   # el uso va en args, no en la descripción


def test_ayuda_en_dos_columnas_si_cabe():
    lineas = texto(120).splitlines()
    conexion = next(l for l in lineas if "Conexión" in l)
    assert "Movimiento" in conexion                     # los dos grupos en la misma fila
    assert any("/ir nombre [mm]" in l and "ir a una posición guardada" in l for l in lineas)
    assert "Todo lo que no empieza con / es V+ y va al robot:  WHERE   MOVE pick   EXECUTE programa" in texto(120)


def test_ayuda_en_una_columna_si_es_angosta():
    lineas = texto(60).splitlines()
    assert not any("Conexión" in l and "Movimiento" in l for l in lineas)
    titulos = [l.strip() for l in lineas if l.strip() in GRUPOS]
    assert titulos == list(GRUPOS)


def test_ayuda_sin_variantes_ni_tabla():
    t = texto(120)
    assert "/conectar real" not in t and "/salir" in t
    assert "│" not in t and "┃" not in t


def test_ayuda_desde_la_consola():
    idle = IDLE(interactivo=False)
    idle.consola = Console(record=True, width=120, force_terminal=False)
    try:
        ejecutar_comando(idle, "/help")
        assert "Programas" in idle.consola.export_text()
    finally:
        idle.cerrar_backend()


def test_menu_con_argumentos_y_descripcion():
    ir = next(o for o in opciones("/i") if o.text == "/ir")
    assert ir.start_position == -2
    assert ir.display == [("class:completion-cmd", "/ir"), ("class:completion-args", " nombre [mm]")]
    assert ir.display_meta == [("class:completion-desc", "ir a una posición guardada")]
    jog = next(o for o in opciones("/j") if o.text == "/jog")
    assert jog.display == [("class:completion-cmd", "/jog")]     # sin argumentos, sin parte gris


def test_menu_completo_al_escribir_la_barra():
    nombres = [o.text for o in opciones("/")]
    assert nombres == sorted(nombres)
    assert set(nombres) == {e.nombre for e in entradas() if " " not in e.nombre}
    assert "/salir" in nombres
    assert opciones("x /i") == []                       # solo al principio de la línea

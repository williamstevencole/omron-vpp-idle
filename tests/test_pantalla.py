"""La pantalla completa, manejada con teclas por una tubería (sin terminal real)."""

import threading
import time

import pytest
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput

from vplus_idle.consola import IDLE


@pytest.fixture
def pantalla():
    """(idle, escribir): escribir(texto) manda teclas y espera a que la consola se desocupe."""
    with create_pipe_input() as entrada:
        idle = IDLE(interactivo=True, input=entrada, output=DummyOutput())
        p = idle.pantalla

        def escribir(texto, esperar=True):
            entrada.send_text(texto)
            time.sleep(0.15)
            t0 = time.time()
            while esperar and p.ocupado is not None and time.time() - t0 < 5:
                time.sleep(0.05)

        hilo = threading.Thread(target=idle.correr, daemon=True)
        hilo.start()
        t0 = time.time()
        while not p.app.is_running and time.time() - t0 < 5:
            time.sleep(0.05)
        yield idle, escribir
        if hilo.is_alive():
            entrada.send_text("\x04")   # Ctrl+D
            hilo.join(5)
        assert not hilo.is_alive()


def test_linea_v_y_salida(pantalla):
    idle, escribir = pantalla
    escribir("SPEED 30\r")
    texto = idle.pantalla.texto()
    # como un chat: la línea con ❯ y el resultado debajo con ⎿
    assert "❯ SPEED 30\n  ⎿ Velocidad del monitor: 30%" in texto


def test_programa_de_varias_lineas(pantalla):
    idle, escribir = pantalla
    escribir(".PROGRAM saludo()\r", esperar=False)
    escribir('TYPE "hola desde el programa"\r', esperar=False)
    escribir(".END\r")
    escribir("EXECUTE saludo\r")
    assert "hola desde el programa" in idle.pantalla.texto()


def test_selector_dentro_de_la_pantalla(pantalla):
    idle, escribir = pantalla
    escribir("/conectar\r", esperar=False)
    assert idle.pantalla._selector is not None
    escribir("\x03")   # Ctrl+C cancela el selector
    assert "Conexión cancelada" in idle.pantalla.texto()


def test_el_selector_de_la_pantalla_tiene_las_mismas_teclas(pantalla):
    from vplus_idle.consola.selector import Opcion
    idle, escribir = pantalla
    caja = {}
    hilo = threading.Thread(target=lambda: caja.setdefault("r", idle.pantalla.elegir(
        "¿Cuál?", [Opcion("a", "Uno"), Opcion("b", "Dos"), Opcion("c", "Tres")])), daemon=True)
    hilo.start()
    time.sleep(0.2)
    escribir("jjk", esperar=False)           # j baja, k sube, como en el selector solo
    assert idle.pantalla._selector[0].indice == 1 and idle.pantalla.entrada.text == ""
    escribir("9", esperar=False)             # no hay novena opción: no pasa nada
    assert idle.pantalla._selector is not None
    escribir("3", esperar=False)
    hilo.join(3)
    assert caja["r"] == "c"


def test_robot_y_salir(pantalla):
    idle, escribir = pantalla
    escribir("/robot\r")
    assert "Robot simulado" in idle.pantalla.texto()
    escribir("/salir\r")
    time.sleep(0.3)
    assert not idle.pantalla.app.is_running


def test_ancho_del_panel_lateral():
    from vplus_idle.consola.pantalla import ancho_lateral
    assert ancho_lateral(80) == 0          # angosta: sin panel
    assert ancho_lateral(100) == 34        # nunca menos de 34
    assert ancho_lateral(200) == 60        # 30 %


def test_franja_arriba(pantalla):
    idle, escribir = pantalla
    p = idle.pantalla
    # DummyOutput: 80 columnas y 40 filas, sin panel lateral
    assert p.ancho_izquierda() == 80 and p._tamano_banda() == "grande"
    franja = "".join(t for _, t in p._banda())
    assert "Esperando un comando" in franja and "pensando" in franja
    escribir("SPEED 30\r")
    assert p.comando == "SPEED 30"


# -- ancho de la salida ------------------------------------------------------------
@pytest.fixture
def pantalla_de(request):
    """Como 'pantalla', pero con una terminal cuyo tamaño se puede cambiar: tam = [filas, columnas]."""
    import io

    from prompt_toolkit.data_structures import Size
    from prompt_toolkit.output.vt100 import Vt100_Output

    tam = [40, 200]
    with create_pipe_input() as entrada:
        salida = Vt100_Output(io.StringIO(), lambda: Size(*tam), term="xterm-256color")
        salida.enable_cpr = False
        idle = IDLE(interactivo=True, input=entrada, output=salida)
        p = idle.pantalla
        hilo = threading.Thread(target=idle.correr, daemon=True)
        hilo.start()
        t0 = time.time()
        while not p.app.is_running and time.time() - t0 < 5:
            time.sleep(0.05)
        time.sleep(0.2)
        yield idle, entrada, tam
        if p._vista:
            p._vista[0].al_terminar(None)
        entrada.send_text("\x04")
        hilo.join(2)
        if hilo.is_alive() and p.app.loop:
            # Ctrl+D no sale si la prueba dejó texto en la entrada
            p.app.loop.call_soon_threadsafe(p.app.exit)
            hilo.join(5)
        assert not hilo.is_alive()


def _redibujar(p):
    p.app.invalidate()
    time.sleep(0.3)


def test_la_salida_usa_todo_el_ancho_y_se_acomoda(pantalla_de):
    from vplus_idle.consola.pantalla import MARGEN_DER, MARGEN_IZQ, ancho_lateral
    from rich.text import Text

    idle, _, tam = pantalla_de
    p = idle.pantalla
    _redibujar(p)
    # 200 columnas: panel de 60, separador, y la salida entre los márgenes
    esperado = 200 - ancho_lateral(200) - 1 - MARGEN_IZQ - MARGEN_DER
    assert p.ancho_salida() == esperado == idle.consola.width
    idle.consola.print(Text("palabra " * 40))           # 320 columnas de texto
    largas = [l for l in p.texto().splitlines() if l.startswith("palabra")]
    assert len(largas) == 3 and max(map(len, largas)) > esperado - 10

    tam[1] = 120                                         # la terminal se achica
    _redibujar(p)
    assert p.ancho_salida() == 120 - ancho_lateral(120) - 1 - MARGEN_IZQ - MARGEN_DER
    largas = [l for l in p.texto().splitlines() if l.startswith("palabra")]
    assert len(largas) > 3 and max(map(len, largas)) <= p.ancho_salida()

    tam[1] = 200                                         # y vuelve a crecer
    _redibujar(p)
    assert len([l for l in p.texto().splitlines() if l.startswith("palabra")]) == 3


def test_lo_de_un_comando_va_con_sangria(pantalla_de):
    idle, entrada, _ = pantalla_de
    entrada.send_text("HERE p1\r")
    time.sleep(0.5)
    entrada.send_text("/puntos\r")
    time.sleep(0.6)
    texto = idle.pantalla.texto()
    assert "\n\n❯ /puntos\n  ⎿ " in texto
    # la tabla no se aplasta: cabe entera en el ancho
    assert "Posiciones guardadas" in texto and "…" not in texto


# -- una vista en el área izquierda (jog, editor) -----------------------------------
class VistaFalsa:
    """Lo mínimo del contrato de en_area: un texto y la tecla 'q' que la cierra."""

    def __init__(self):
        from prompt_toolkit.key_binding import KeyBindings
        from prompt_toolkit.layout import Window
        from prompt_toolkit.layout.controls import FormattedTextControl

        self.al_terminar = None
        self.eventos = []
        self.ventana = Window(FormattedTextControl("VISTA FALSA", focusable=True))
        self.kb = KeyBindings()

        @self.kb.add("q")
        def _salir(event):
            self.al_terminar("hecho")

        @self.kb.add("x")
        def _tecla(event):
            self.eventos.append("x")

    def contenedor(self):
        return self.ventana

    def teclas(self):
        return self.kb

    def foco(self):
        return self.ventana

    def estilo(self):
        return None

    def banda(self):
        from vplus_idle.vistas import EstadoBanda
        return EstadoBanda("trabajando", "Jog articular", "Moviendo J4 en +", "Suelta la tecla para parar.")

    def al_abrir(self):
        self.eventos.append("abrir")

    def al_cerrar(self):
        self.eventos.append("cerrar")

    def correr(self):
        return "sola"


def _pantalla_en_texto(p):
    pantalla = p.app.renderer._last_screen
    filas, columnas = p._alto(), p._columnas()
    return "\n".join("".join(pantalla.data_buffer[y][x].char for x in range(columnas)) for y in range(filas))


def test_una_vista_en_el_area_izquierda(pantalla_de):
    idle, entrada, _ = pantalla_de
    p = idle.pantalla
    vista, caja = VistaFalsa(), {}
    hilo = threading.Thread(target=lambda: caja.setdefault("r", idle.en_area(vista)), daemon=True)
    hilo.start()
    time.sleep(0.3)
    assert vista.eventos == ["abrir"] and callable(vista.al_terminar)
    _redibujar(p)
    visto = _pantalla_en_texto(p)
    assert "VISTA FALSA" in visto
    assert "Jog articular" in visto and "Moviendo J4 en +" in visto   # la franja, de la vista
    assert "Articulaciones" in visto or "Robot" in visto              # el panel sigue ahí
    assert "Tab completa" not in visto                                 # sin prompt ni atajos

    entrada.send_text("x")          # las teclas van a la vista, no al prompt
    time.sleep(0.2)
    assert vista.eventos[-1] == "x" and p.entrada.text == ""

    entrada.send_text("q")          # la vista se cierra con su resultado
    hilo.join(3)
    assert caja["r"] == "hecho" and vista.eventos[-1] == "cerrar"
    _redibujar(p)
    assert "VISTA FALSA" not in _pantalla_en_texto(p) and "Tab completa" in _pantalla_en_texto(p)
    entrada.send_text("SPEED 20\r")  # el prompt vuelve a tener el foco
    time.sleep(0.5)
    assert "❯ SPEED 20" in p.texto()


def test_ctrl_c_cierra_una_vista_que_no_lo_atiende(pantalla_de):
    idle, entrada, _ = pantalla_de
    vista, caja = VistaFalsa(), {}
    hilo = threading.Thread(target=lambda: caja.setdefault("r", idle.en_area(vista)), daemon=True)
    hilo.start()
    time.sleep(0.3)
    entrada.send_text("\x03")
    hilo.join(3)
    assert not hilo.is_alive() and caja["r"] is None and idle.pantalla._vista is None


def test_en_area_sin_pantalla_corre_la_vista():
    idle = IDLE(interactivo=False)

    class Sola:
        def correr(self):
            return 42

    assert idle.en_area(Sola()) == 42


class VistaLenta(VistaFalsa):
    """Su al_cerrar tarda (como el jog parando sus hilos y al robot)."""

    def __init__(self, pantalla):
        super().__init__()
        self.p = pantalla
        self.cierre = {}

    def al_cerrar(self):
        self.cierre["hilo"] = threading.current_thread()
        self.cierre["vista_fuera"] = self.p._vista is None
        time.sleep(0.5)
        self.cierre["fin"] = time.time()
        super().al_cerrar()


def test_al_cerrar_corre_fuera_del_bucle_y_no_congela(pantalla_de):
    idle, entrada, _ = pantalla_de
    p = idle.pantalla
    vista, caja = VistaLenta(p), {}

    def abrir():
        caja["r"] = idle.en_area(vista)
        caja["vuelta"] = time.time()

    hilo = threading.Thread(target=abrir, daemon=True)
    hilo.start()
    time.sleep(0.3)
    entrada.send_text("q")
    time.sleep(0.2)                 # al_cerrar está durmiendo: la pantalla sigue viva
    entrada.send_text("SPEED")
    time.sleep(0.15)
    assert hilo.is_alive() and p.entrada.text == "SPEED"
    hilo.join(3)
    assert caja["r"] == "hecho" and vista.eventos[-1] == "cerrar"
    assert vista.cierre["hilo"] is hilo                 # en el hilo que esperaba la vista
    assert vista.cierre["vista_fuera"]                  # primero se quita, después al_cerrar
    assert caja["vuelta"] >= vista.cierre["fin"]        # y en_area vuelve al final


def test_ctrl_c_en_el_editor_sale_como_ctrl_q(pantalla_de):
    from vplus_idle.editor import Editor

    idle, entrada, _ = pantalla_de
    p = idle.pantalla
    editor, caja = Editor("pick", [".PROGRAM pick()", ".END"], lambda l: []), {}
    hilo = threading.Thread(target=lambda: caja.setdefault("r", idle.en_area(editor)), daemon=True)
    hilo.start()
    time.sleep(0.3)
    entrada.send_text("x")
    time.sleep(0.1)
    entrada.send_text("\x03")      # con cambios: pregunta, no cierra
    time.sleep(0.2)
    assert hilo.is_alive() and p._vista is not None
    assert editor.banda().titular == "¿Salir sin guardar?"
    entrada.send_text("\x03")      # el segundo sale sin guardar, con resultado
    hilo.join(3)
    r = caja["r"]
    assert r is not None and not r.guardado and r.lineas[0] == "x.PROGRAM pick()"


def test_ctrl_s_en_la_pantalla_guarda_sin_congelarla(pantalla_de):
    from vplus_idle.editor import Editor

    idle, entrada, _ = pantalla_de
    p = idle.pantalla
    guardados = []

    def lento(lineas):
        time.sleep(0.5)
        guardados.append(lineas)
        return []

    editor, caja = Editor("pick", [".PROGRAM pick()", ".END"], lento), {}
    hilo = threading.Thread(target=lambda: caja.setdefault("r", idle.en_area(editor)), daemon=True)
    hilo.start()
    time.sleep(0.3)
    entrada.send_text("x\x13")
    time.sleep(0.15)
    assert editor.guardando and editor.mensaje == "Guardando…"
    entrada.send_text("y")          # se puede seguir escribiendo mientras se guarda
    time.sleep(0.15)
    assert editor.texto.text.startswith("xy")
    time.sleep(0.5)
    assert not editor.guardando and guardados == [["x.PROGRAM pick()", ".END"]]
    assert editor.modificado         # la "y" llegó después de lo que se guardó
    entrada.send_text("\x11\x11")
    hilo.join(3)
    assert caja["r"].guardado

"""Cómo se ve el jog (area.py tiene el estado y mueve el robot; los estilos jog-* están
en estilos.py).

    Tab  Articular  Mundo     M  Continuo  Pasos     +/- Velocidad  10  20 …  %

    ▎ ┌───┐
    ▎ │ 1 │  J1          -44.41°   -140° ├────┃───┤ +140°   ◀ ←  ▶ →
    ▎ └───┘  hombro
      …
    Detenido.
    Suelta la tecla y el robot se detiene. Espacio para en seco.
    ──────────────────────────────────────────────────────────────
    1-6 articulación   ↑ ↓ otra articulación   ← → mover   …   Esc volver a la consola

dibujar(jog, ancho, alto) arma los fragmentos con el ancho y el alto del área que le
da la pantalla (Lienzo); las filas de las articulaciones o de los ejes, en filas.py.
"""

from prompt_toolkit.application.current import get_app_or_none
from prompt_toolkit.formatted_text import to_formatted_text
from prompt_toolkit.formatted_text.utils import split_lines
from prompt_toolkit.layout.controls import UIContent, UIControl

from .filas import filas_articular, filas_mundo, largo
from .teclas import flecha, nombre_eje


class Lienzo(UIControl):
    """Dibuja el jog con el ancho y el alto del área que le da la pantalla (no los de
    toda la terminal: el área es ~70 % del ancho)."""

    def __init__(self, jog):
        self.jog = jog

    def _lineas(self, ancho, alto):
        return list(split_lines(to_formatted_text(dibujar(self.jog, ancho, alto))))

    def preferred_height(self, width, max_available_height, wrap_lines, get_line_prefix):
        return len(self._lineas(width, None))

    def create_content(self, width, height):
        app = get_app_or_none()
        if app is not None and app.is_running:
            self.jog.app_visible = app         # para invalidar desde los hilos del jog
        lineas = self._lineas(width, height)
        return UIContent(get_line=lambda i: lineas[i], line_count=len(lineas), show_cursor=False)

    def is_focusable(self):
        return True


def dibujar(jog, ancho=None, alto=None):
    """Fragmentos del área: selectores arriba, una fila por articulación (o eje) y,
    pegados abajo, el estado, su explicación y el pie de teclas. Con `alto` las filas
    se achican si no caben y el estado baja hasta el fondo."""
    ancho = ancho or jog.ancho_terminal()
    margen = 3 if ancho >= 90 else 2
    w = max(30, ancho - 2 * margen)
    arriba = [[]] + _selectores(jog, w) + [[]]
    abajo = _estado(jog, w) + [[], [("class:jog-separador", "─" * w)]] + _pie(jog, w)
    libre = None if alto is None else alto - len(arriba) - len(abajo) - 1
    filas = filas_articular(jog, w, libre) if jog.articular else filas_mundo(jog, w, libre)
    lineas = arriba + filas
    hueco = 1 if alto is None else max(1, alto - len(lineas) - len(abajo))
    lineas += [[]] * hueco + abajo
    p = []
    for i, linea in enumerate(lineas):
        if i:
            p.append(("", "\n"))
        if linea:
            p += [("", " " * margen)] + linea
    return p


def _selectores(jog, w):
    """Tab [Articular|Mundo]   M [Continuo|Pasos]   +/- Velocidad 10 20 [35] … %."""
    def selector(tecla, opciones, elegida):
        r = [("class:jog-selector", f"{tecla} ")]
        for o in opciones:
            r.append(("class:jog-opcion-elegida" if o == elegida else "class:jog-chip", f" {o} "))
        return r

    grupos = []
    if jog.dos_sistemas():
        grupos.append(selector("Tab", ("Articular", "Mundo"), "Articular" if jog.articular else "Mundo"))
    else:
        grupos.append([("class:jog-opcion-elegida", " Articular " if jog.articular else " Mundo ")])
    if jog.continuo_posible:
        grupos.append(selector("M", ("Continuo", "Pasos"), "Continuo" if jog.continuo else "Pasos"))
    else:
        grupos.append([("class:jog-opcion-elegida", " Pasos ")])

    nivel = [("class:jog-selector", "+/- "),
             ("class:jog-opcion", "Velocidad " if jog.continuo else "Paso ")]
    for v in jog.niveles:
        nivel.append(("class:jog-nivel-elegido" if v == jog.valor_nivel else "class:jog-opcion", f" {v} "))
    if jog.continuo:
        nivel.append(("class:jog-opcion", " %"))
        monitor = jog.backend.velocidad
        if isinstance(monitor, (int, float)) and monitor > 0:
            nivel.append(("class:jog-opcion", f"   ≈ {jog.valor_nivel * monitor / 100:g} % real"))
    elif jog.articular:
        nivel.append(("class:jog-opcion", " °"))
    else:
        nivel.append(("class:jog-opcion", f" mm  (giro {jog.giro_del_paso}°)"))
    grupos.append(nivel)

    # En una línea si cabe; si no, lo que sobra baja a la siguiente
    lineas, actual = [], []
    for g in grupos:
        if actual and largo(actual) + 4 + largo(g) > w:
            lineas.append(actual)
            actual = []
        actual = actual + ([("", "    ")] if actual else []) + g
    return lineas + [actual]


def _estado(jog, w):
    """La línea de estado (ámbar mientras se mueve), el aviso y la explicación."""
    apretada = jog.tecla
    if jog.moviendo:
        if jog.continuo and apretada:
            eje, signo = apretada
            tecla = ("→" if signo > 0 else "←") if eje.startswith("j") else flecha(eje, signo)
            simbolo = ("▶" if signo > 0 else "◀") if eje.startswith("j") else ("▲" if signo > 0 else "▼")
            texto = (f"{simbolo} {nombre_eje(eje)} {'+' if signo > 0 else '−'}"
                     f"  moviendo mientras mantengas {tecla}")
        else:
            texto = "moviendo…"
        p = [[("class:jog-moviendo", texto[:w])]]
    else:
        estilo = f"class:jog-{jog.mensaje[0]}" if jog.mensaje[0] else "class:jog-texto"
        p = [[(estilo, jog.mensaje[1][:w])]]
    if jog.aviso:
        p.append([("class:jog-error", jog.aviso[:w])])
    if jog.continuo:
        p.append([("class:jog-ayuda", "Suelta la tecla y el robot se detiene. Espacio para en seco."[:w])])
    else:
        p.append([("class:jog-ayuda", "Cada pulsación es un paso corto. Espacio lo detiene."[:w])])
    return p


def _pie(jog, w):
    if jog.articular:
        ayuda = [(f"1-{jog.n_juntas}", "articulación"), ("↑ ↓", "otra articulación"), ("← →", "mover")]
    else:
        ayuda = [("← →", "X"), ("↑ ↓", "Y"), ("PgUp PgDn", "Z"), (", .", "giro")]
    ayuda += [("+ -", "velocidad" if jog.continuo else "paso"), ("Espacio", "parar")]
    if jog.continuo_posible:
        ayuda.append(("M", "pasos" if jog.continuo else "continuo"))
    if jog.dos_sistemas():
        ayuda.append(("Tab", "mundo" if jog.articular else "articular"))
    ayuda.append(("Esc", "volver a la consola"))
    lineas, actual = [], []
    for tecla, que in ayuda:
        par = [("class:jog-tecla", tecla), ("class:jog-ayuda-pie", f" {que}")]
        if actual and largo(actual) + 3 + largo(par) > w:
            lineas.append(actual)
            actual = []
        actual = actual + ([("", "   ")] if actual else []) + par
    return lineas + [actual]

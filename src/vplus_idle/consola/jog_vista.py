"""Cómo se ve y qué teclas tiene el jog (jog.py tiene el estado y mueve el robot).

    Tab  Articular  Mundo     M  Continuo  Pasos     +/- Velocidad  10  20 …  %

    ▎ ┌───┐
    ▎ │ 1 │  J1          -44.41°   -140° ├────┃───┤ +140°   ▲ ↑  ▼ ↓
    ▎ └───┘  hombro
      …
    Detenido.
    Suelta la tecla y el robot se detiene. Espacio para en seco.
    ──────────────────────────────────────────────────────────────
    1-6 articulación   ↑ ↓ mover   ← → otra articulación   …   Esc volver a la consola

dibujar(jog, ancho, alto) arma los fragmentos con el ancho y el alto del área que le
da la pantalla (Lienzo); teclas(jog) traduce cada tecla a un método del Jog.
"""

from prompt_toolkit.application.current import get_app_or_none
from prompt_toolkit.formatted_text import to_formatted_text
from prompt_toolkit.formatted_text.utils import split_lines
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout.controls import UIContent, UIControl
from prompt_toolkit.styles import Style

from ..paleta import AVISO, BORDE, ERROR, FONDO, FONDO_ELEGIDA, LINEA, OK, REGLA, SECUNDARIO, TENUE, TEXTO
from . import articulaciones

# Las clases llevan el prefijo jog- para no pisar las de la pantalla, que suma este
# estilo al suyo mientras el jog está abierto.
ESTILO_JOG = Style.from_dict({
    "jog-area": f"bg:{FONDO} {TEXTO}",       # el fondo de toda el área
    "jog-texto": TEXTO,
    "jog-eje": SECUNDARIO,                       # descripción de la articulación
    "jog-valor": f"bold {TEXTO}",
    "jog-nombre": f"bold {TEXTO}",
    "jog-tecla": f"bold {TEXTO}",             # pie: la tecla
    "jog-ayuda": SECUNDARIO,                     # la explicación bajo el estado
    "jog-ayuda-pie": TENUE,                   # pie: qué hace la tecla
    "jog-selector": TENUE,                    # la tecla de cada selector (Tab, M, +/-)
    "jog-opcion": SECUNDARIO,
    "jog-chip": f"bg:{FONDO_ELEGIDA} {SECUNDARIO}",
    "jog-opcion-elegida": f"bg:{TEXTO} {FONDO} bold",
    "jog-nivel-elegido": f"bg:{AVISO} {FONDO} bold",
    "jog-caja": BORDE,                        # el borde de la cajita del número
    "jog-caja-elegida": AVISO,
    "jog-numero": f"{SECUNDARIO} bold",
    "jog-numero-elegido": f"{AVISO} bold",
    "jog-caja-llena": f"bg:{BORDE} {SECUNDARIO} bold",       # cajita en una línea (poco alto)
    "jog-caja-llena-elegida": f"bg:{AVISO} {FONDO} bold",
    "jog-fila": f"bg:{FONDO_ELEGIDA}",                     # fondo de la fila elegida
    "jog-acento": f"{AVISO} bold",                         # la barra a la izquierda de la elegida
    "jog-valor-elegido": f"{AVISO} bold",
    "jog-regla": REGLA,
    "jog-limite": TENUE,
    "jog-aguja": f"{TEXTO} bold",
    "jog-aguja-elegida": f"{AVISO} bold",
    "jog-fuera": f"{ERROR} bold",                          # valor y aguja fuera de los límites
    "jog-estado": f"{AVISO} bold",                         # ▲ ↑  ▼ ↓
    "jog-separador": LINEA,
    "jog-ok": OK,
    "jog-error": f"{ERROR} bold",
    "jog-moviendo": f"{AVISO} bold",
})

# Mundo: tecla -> (eje, signo)
TECLAS_MUNDO = {
    "right": ("dx", 1), "left": ("dx", -1),
    "up": ("dy", 1), "down": ("dy", -1),
    "pageup": ("dz", 1), "pagedown": ("dz", -1),
    ".": ("droll", 1), ",": ("droll", -1),
}
NOMBRE_EJE = {"dx": "X", "dy": "Y", "dz": "Z", "droll": "giro"}

ACENTO = "▎"          # la barra ámbar a la izquierda de la fila elegida
FLECHAS = "▲ ↑  ▼ ↓"


def nombre_eje(eje):
    return f"J{eje[1:]}" if eje.startswith("j") else NOMBRE_EJE[eje]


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


# -- teclas ---------------------------------------------------------------------
def teclas(jog):
    kb = KeyBindings()

    for tecla, (eje, signo) in TECLAS_MUNDO.items():
        @kb.add(tecla)
        def _tecla(event, tecla=tecla, eje=eje, signo=signo):
            if not jog.articular:
                jog.pulsar(eje, signo)
            elif tecla in ("up", "pageup"):
                jog.pulsar(f"j{jog.junta}", 1)
            elif tecla in ("down", "pagedown"):
                jog.pulsar(f"j{jog.junta}", -1)
            elif tecla in ("right", "left"):
                jog.elegir_junta(jog.junta + (1 if tecla == "right" else -1))

    for n in range(1, 10):
        @kb.add(str(n))
        def _numero(event, n=n):
            if jog.articular:
                jog.elegir_junta(n)

    @kb.add("+")
    @kb.add("=")
    def _mas(event):
        jog.cambiar_nivel(1)

    @kb.add("-")
    def _menos(event):
        jog.cambiar_nivel(-1)

    @kb.add(" ")
    def _parar(event):
        jog.soltar()

    @kb.add("m")
    def _modo(event):
        jog.cambiar_modo()

    @kb.add("tab")
    def _sistema(event):
        jog.cambiar_sistema()

    @kb.add("escape", eager=True)
    @kb.add("q")
    @kb.add("c-c")
    @kb.add("c-d")
    def _salir(event):
        jog.salir()

    return kb


# -- dibujo ---------------------------------------------------------------------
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
    filas = _filas_articular(jog, w, libre) if jog.articular else _filas_mundo(jog, w, libre)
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
        if actual and _largo(actual) + 4 + _largo(g) > w:
            lineas.append(actual)
            actual = []
        actual = actual + ([("", "    ")] if actual else []) + g
    return lineas + [actual]


def _filas_articular(jog, w, libre=None):
    """Una fila alta por articulación:

        ▎ ┌───┐
        ▎ │ 1 │  J1          -44.41°   -140° ├────┃───┤ +140°   ▲ ↑  ▼ ↓
        ▎ └───┘  hombro

    con una línea en blanco entre filas. Si no hay alto, sin separación y, si
    tampoco alcanza, en dos líneas con el número sobre fondo."""
    juntas = jog.backend.juntas or ()
    arts = list(jog.backend.articulaciones or ())   # omron_ace.identidad.Articulacion de cada junta
    n = jog.n_juntas
    if libre is None or libre >= 4 * n - 1:
        alto_fila, sep = 3, 1
    elif libre >= 3 * n:
        alto_fila, sep = 3, 0
    else:
        alto_fila, sep = 2, 0
    nombres = [arts[i].nombre if i < len(arts) else f"J{i + 1}" for i in range(n)]
    descs = [articulaciones.corto(a) for a in arts]
    col_nombre = min(12, max([len(x) for x in nombres + descs] + [4]))
    valores = [articulaciones.valor(juntas[i], articulaciones.unidad(arts[i] if i < len(arts) else None))
               if i < len(juntas) else "?" for i in range(n)]
    col_valor = max([len(v) for v in valores] + [9])
    caja = 5 if alto_fila == 3 else 3
    fijo = 2 + caja + 2 + col_nombre + 2 + col_valor + 3 + 3 + len(FLECHAS) + 1
    regla = min(w - fijo, 80)
    # Las etiquetas de los límites con el mismo ancho, para que las reglas queden alineadas
    lims = [(articulaciones.limite(a.minimo, a.unidad), articulaciones.limite(a.maximo, a.unidad))
            for a in arts if articulaciones.con_limites(a)]
    anchos = (max((len(m) for m, _ in lims), default=0), max((len(m) for _, m in lims), default=0))

    p = []
    for i in range(1, n + 1):
        a = arts[i - 1] if i <= len(arts) else None
        es = i == jog.junta
        f = "class:jog-fila " if es else ""
        acento = [(f + "class:jog-acento", ACENTO if es else " "), (f, " ")]
        borde = f + ("class:jog-caja-elegida" if es else "class:jog-caja")
        numero = f + ("class:jog-numero-elegido" if es else "class:jog-numero")
        v = juntas[i - 1] if i <= len(juntas) else None
        fuera = articulaciones.fuera(a, v)
        estilo_valor = "class:jog-fuera" if fuera else "class:jog-valor-elegido" if es else "class:jog-valor"
        centro = [(f, "  "), (f + "class:jog-nombre", nombres[i - 1][:col_nombre].ljust(col_nombre)),
                  (f, "  "),
                  (f + estilo_valor, valores[i - 1].rjust(col_valor)),
                  (f, "   ")]
        centro += _regla(a, v, max(0, regla), f, es, anchos)
        centro += [(f, "   "), (f + "class:jog-estado", FLECHAS if es else "")]
        desc = [(f, "  "), (f + "class:jog-eje", articulaciones.corto(a)[:col_nombre])]
        if alto_fila == 3:
            lineas = [acento + [(borde, "┌───┐")],
                      acento + [(borde, "│"), (numero, f" {i} "), (borde, "│")] + centro,
                      acento + [(borde, "└───┘")] + desc]
        else:
            llena = f + ("class:jog-caja-llena-elegida" if es else "class:jog-caja-llena")
            lineas = [acento + [(llena, f" {i} ")] + centro,
                      acento + [(f, " " * caja)] + desc]
        p += [_rellenar(linea, w, f) for linea in lineas]
        if sep and i < n:
            p.append([])
    return p


def _filas_mundo(jog, w, libre=None):
    pose = jog.backend.pose or ()
    if not pose:
        return [[("class:jog-eje", "(posición desconocida)")]]
    teclas_eje = {"X": "← →", "Y": "↑ ↓", "Z": "PgUp PgDn", "roll": ", ."}
    ejes = {"X": "dx", "Y": "dy", "Z": "dz", "roll": "droll"}
    tecla = jog.tecla
    moviendo = tecla[0] if jog.moviendo and tecla else None
    sep = libre is None or libre >= 2 * len(pose) - 1
    p = []
    for k, (e, v) in enumerate(zip(("X", "Y", "Z", "yaw", "pitch", "roll"), pose)):
        es = moviendo is not None and ejes.get(e) == moviendo
        f = "class:jog-fila " if es else ""
        unidad = "mm" if e in ("X", "Y", "Z") else "°"
        fila = [(f + "class:jog-acento", ACENTO if es else " "), (f, "  "),
                (f + "class:jog-nombre", f"{e:<6}"),
                (f + ("class:jog-valor-elegido" if es else "class:jog-valor"),
                 f"{articulaciones.valor(v, unidad):>12}"),
                (f, "   ")]
        if e in teclas_eje:
            fila += [(f + ("class:jog-estado" if es else "class:jog-tecla"), teclas_eje[e]),
                     (f + "class:jog-eje", "  giro" if e == "roll" else "")]
        if k and sep:
            p.append([])
        p.append(_rellenar(fila, w, f))
    return p


def _estado(jog, w):
    """La línea de estado (ámbar mientras se mueve), el aviso y la explicación."""
    apretada = jog.tecla
    if jog.moviendo:
        if jog.continuo and apretada:
            eje, signo = apretada
            tecla = ("↑" if signo > 0 else "↓") if eje.startswith("j") else _flecha(eje, signo)
            texto = (f"{'▲' if signo > 0 else '▼'} {nombre_eje(eje)} {'+' if signo > 0 else '−'}"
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
        ayuda = [(f"1-{jog.n_juntas}", "articulación"), ("↑ ↓", "mover"), ("← →", "otra articulación")]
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
        if actual and _largo(actual) + 3 + _largo(par) > w:
            lineas.append(actual)
            actual = []
        actual = actual + ([("", "   ")] if actual else []) + par
    return lineas + [actual]


def _largo(fragmentos) -> int:
    return sum(len(t) for _, t in fragmentos)


def _rellenar(fila, ancho, estilo):
    """Completa la fila hasta el ancho (con el fondo de la elegida) o la recorta."""
    falta = ancho - _largo(fila)
    if falta >= 0:
        return fila + ([(estilo, " " * falta)] if estilo else [])
    r = []
    for s, t in fila:
        if ancho <= 0:
            break
        r.append((s, t[:ancho]))
        ancho -= len(t)
    return r


def _regla(art, valor, ancho, estilo, elegida, anchos=(0, 0)) -> list:
    """-140° ├────┼──┃────┤ +140°, con la aguja en el valor (en rojo si está fuera de los
    límites); ocupa `ancho` columnas (en blanco si no hay límites o no cabe).
    anchos: de las etiquetas mínima y máxima."""
    mn = mx = ""
    if articulaciones.con_limites(art):
        mn = articulaciones.limite(art.minimo, art.unidad).rjust(anchos[0])
        mx = articulaciones.limite(art.maximo, art.unidad).ljust(anchos[1])
    barra = ancho - len(mn) - len(mx) - 2
    if not mn or barra < 7:
        return [(estilo, " " * max(0, ancho))]
    p = [(estilo + "class:jog-limite", mn + " ")]
    if valor is None:
        p.append((estilo + "class:jog-regla", "".join(articulaciones.trazo(art.minimo, art.maximo, barra))))
    else:
        antes, despues, fuera = articulaciones.regla(valor, art.minimo, art.maximo, barra)
        aguja = "class:jog-fuera" if fuera else "class:jog-aguja-elegida" if elegida else "class:jog-aguja"
        p += [(estilo + "class:jog-regla", antes), (estilo + aguja, articulaciones.AGUJA),
              (estilo + "class:jog-regla", despues)]
    return p + [(estilo + "class:jog-limite", " " + mx)]


def _flecha(eje, signo) -> str:
    for tecla, (e, s) in TECLAS_MUNDO.items():
        if (e, s) == (eje, signo):
            return {"right": "→", "left": "←", "up": "↑", "down": "↓",
                    "pageup": "PgUp", "pagedown": "PgDn"}.get(tecla, tecla)
    return ""

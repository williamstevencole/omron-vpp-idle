"""Franja superior de la pantalla: Cubo, qué está pasando y la torre de luces.

    ┌──────────────────────────────────────────────────────────────┐
    │         ● ?                                       ▄▄▄▄       │
    │         ┃               Moviendo el robot         ████ error │
    │  ▗▄▄▄▄▄▄█▄▄▄▄▄▄▖                                  ████       │
    │  ...  Cubo  ...         ⠹ MOVE TRANS(...)         ████ trabajando
    │                         1.2 s.  Ctrl+C lo detiene. ████      │
    │                         ━━━━━━━━━━━━━━━━  Z 191.2  ...  ▀▜▛▀ │
    └──────────────────────────────────────────────────────────────┘

El fondo de la franja y su línea inferior toman el tono del ánimo; los ojos de Cubo,
el titular y la luz encendida, su color. La torre es una sola columna: tapa, las
cuatro luces pegadas y el poste.

No se desplaza con la salida. Se redibuja varias veces por segundo, así que solo
lee lo que ya está en memoria: el ánimo de Cubo, lo que corre en la pantalla, el
último error y la ficha en caché del backend.

Si el backend avisa que sus datos están viejos (estado_enlace.vencido), la posición
se atenúa y la pista dice "Sin datos hace N s" con el error corto.

Hay tres tamaños, según el alto de la terminal: grande (Cubo entero), cara (solo la
pantalla de Cubo) y compacta (una línea).
"""

import io
import time
from dataclasses import dataclass

from prompt_toolkit.formatted_text import HTML, to_formatted_text
from prompt_toolkit.utils import get_cwidth
from rich.console import Console

from .lateral import aviso_sin_datos, enlace_vencido

GIRO = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"

FONDO_SALIDA = "#1c1f23"
TEXTO = "#e3e1d6"
GRIS = "#9a9c94"
TENUE = "#6c6f69"
POSTE = "#3a3d42"
AVISO = "#f2b300"        # datos viejos: el ámbar de la luz "trabajando"


@dataclass(frozen=True)
class Tono:
    color: str      # titular y luz encendida
    banda: str      # fondo de la franja
    apagado: str    # luz apagada y línea inferior


TONOS = {
    "error":      Tono("#ef6a5e", "#2a1f20", "#43282a"),
    "trabajando": Tono("#f2b300", "#26241c", "#433a1c"),
    "listo":      Tono("#6cc070", "#1d2620", "#243828"),
    "pensando":   Tono("#8fb8e8", "#1d222a", "#263142"),
    "normal":     Tono("#e3e1d6", "#202327", "#2c3036"),
    "durmiendo":  Tono("#7f93b8", "#1b1e23", "#2c3036"),
}
LUCES = ("error", "trabajando", "listo", "pensando")   # de arriba hacia abajo

# Alto total de la franja (con la línea inferior) en cada tamaño
ALTO = {"grande": 12, "cara": 7, "compacta": 2}
ALTO_PARA_GRANDE = 34     # filas de la terminal
ALTO_PARA_CARA = 24

_MOVIMIENTO = {"MOVE", "MOVES", "MOVET", "APPRO", "APPROS", "DEPART", "DEPARTS", "DRIVE",
               "READY", "HOME", "/IR", "/JOG"}
_ANCHO_CUBO = 19          # brazos (2) + cuerpo (15) + brazos (2)
_ANCHO_TORRE = 4 + 1 + len("trabajando")
_MARGEN = 2


@dataclass(frozen=True)
class Estado:
    animo: str      # una clave de TONOS
    titular: str
    linea2: str     # qué se está haciendo
    linea3: str     # una pista
    progreso: float = None   # 0..1: barra ━━━ debajo (un movimiento con datos)
    detalle: str = ""        # al lado de la barra, p. ej. "Z 191.2 → 150.0"
    viejo: bool = False      # sin datos al día del controlador: linea2 atenuada, linea3 en ámbar


def de_vista(datos):
    """Estado a partir del dict que devuelve vista.banda() (jog, editor)."""
    animo = datos.get("animo", "normal")
    return Estado(animo if animo in TONOS else "normal", datos.get("titular", "") or "",
                  datos.get("linea2", "") or "", datos.get("linea3", "") or "",
                  datos.get("progreso"), datos.get("detalle", "") or "")


def tamano(filas, ancho):
    """'grande', 'cara' o 'compacta' según las filas de la terminal y el ancho disponible."""
    if ancho < _MARGEN * 2 + _ANCHO_CUBO + 4 + 16:
        return "compacta"
    if filas >= ALTO_PARA_GRANDE:
        return "grande"
    if filas >= ALTO_PARA_CARA:
        return "cara"
    return "compacta"


# -- qué decir -----------------------------------------------------------------
def _es_movimiento(texto):
    palabras = texto.upper().split()
    if palabras[:1] == ["DO"]:
        palabras = palabras[1:]
    return bool(palabras) and palabras[0].split("(")[0] in _MOVIMIENTO


def _pose(idle):
    b = idle.backend
    f = b.ficha() if hasattr(b, "ficha") else None
    if not f or not getattr(f, "pose", None) or len(f.pose) < 3:
        return ""
    x, y, z = f.pose[:3]
    return f"X {x:.2f}   Y {y:.2f}   Z {z:.2f}"


def estado(idle, ocupado=None, comando=None, segundos=0.0, esperando=None):
    """Lo que dice la franja.

    ocupado:   lo que corre en el hilo de trabajo (Pantalla.ocupado), o None.
    comando:   la última línea que escribió el usuario.
    segundos:  desde cuándo corre.
    esperando: el texto de la pregunta o del selector si el hilo espera al usuario.
    """
    animo = idle.cubo.animo
    giro = GIRO[int(segundos * 8) % len(GIRO)]
    if ocupado is not None:
        if esperando is not None:
            return Estado("pensando", "Esperando tu respuesta", esperando.strip() or comando or "",
                          "Enter responde.  Ctrl+C cancela.")
        if animo == "pensando":
            titular = ocupado.rstrip(". ") or "Pensando"
            return Estado("pensando", titular, comando or "",
                          f"{segundos:.1f} s.  Esperando al controlador.")
        if not ocupado:
            return Estado("pensando", "Preparando", "", "Un momento.")
        titular = "Moviendo el robot" if _es_movimiento(ocupado) else "Ejecutando"
        return Estado("trabajando", titular, f"{giro} {ocupado}", f"{segundos:.1f} s.  Ctrl+C lo detiene.")

    if animo == "error":
        error = (getattr(idle, "ultimo_error", None) or "").strip().splitlines()
        titular = f"Falló {comando}" if comando else "Algo salió mal"
        return Estado("error", titular, error[0] if error else "",
                      "Revisa el mensaje y vuelve a intentar.")
    if animo == "durmiendo":
        return Estado("durmiendo", "Hasta luego", "", "")
    sin_datos = _sin_datos(idle)
    if animo in ("listo", "feliz"):
        titular = f"Hecho: {comando}" if comando else "Listo"
        if sin_datos:
            return Estado("listo", titular, _pose(idle), sin_datos, viejo=True)
        return Estado("listo", titular, _pose(idle), "Listo para el siguiente comando.")
    if sin_datos:
        return Estado("normal", "Esperando un comando", "", sin_datos, viejo=True)
    return Estado("normal", "Esperando un comando", "", "Escribe V+, o / para ver los comandos.")


def _sin_datos(idle):
    """'Sin datos hace 5 s: Connection lost' si el backend tiene datos viejos; "" si no."""
    enlace = enlace_vencido(getattr(idle, "backend", None))
    if enlace is None:
        return ""
    return aviso_sin_datos(enlace) + (f": {enlace.error}" if enlace.error else "")


# -- cómo dibujarlo ----------------------------------------------------------------
def _cortar(texto, ancho):
    if ancho <= 0:
        return ""
    if get_cwidth(texto) <= ancho:
        return texto + " " * (ancho - get_cwidth(texto))
    salida = ""
    for c in texto:
        if get_cwidth(salida + c) > ancho - 1:
            break
        salida += c
    return salida + "…" + " " * (ancho - 1 - get_cwidth(salida))


_RICH = Console(file=io.StringIO(), width=200, color_system="truecolor", force_terminal=True)


def _estilo_pt(estilo):
    """Style de rich -> texto de estilo de prompt_toolkit."""
    if estilo is None:
        return ""
    partes = []
    if estilo.bold:
        partes.append("bold")
    if estilo.color is not None and not estilo.color.is_default:
        partes.append(estilo.color.get_truecolor().hex)
    if estilo.bgcolor is not None and not estilo.bgcolor.is_default:
        partes.append("bg:" + estilo.bgcolor.get_truecolor().hex)
    return " ".join(partes)


def _filas_de_rich(texto):
    """Un Text de rich (el dibujo de Cubo) -> una lista de fragmentos por fila."""
    filas = []
    for linea in texto.split("\n"):
        filas.append([(_estilo_pt(s.style), s.text) for s in _RICH.render(linea) if s.text != "\n"])
    return filas


def _cubo(idle, animo, cara):
    """Cubo en el ánimo de la franja, con los ojos del color del ánimo."""
    parpadeo = int(time.time() * 2) % 8 == 0 and animo != "error"
    dibujo = idle.cubo.dibujo(cara=cara, ojos="cerrado" if parpadeo else None,
                              animo=animo, color=TONOS[animo].color)
    filas = _filas_de_rich(dibujo)
    return [f + [("", " " * (_ANCHO_CUBO - sum(get_cwidth(t) for _, t in f)))] for f in filas]


def _luz(nombre, animo):
    """(color de la luz, estilo del nombre): encendida si es la del ánimo."""
    t = TONOS[nombre]
    encendida = nombre == animo
    return (t.color if encendida else t.apagado), (f"bold {t.color}" if encendida else TENUE)


def _torre(animo, alto):
    """La torre de luces en 'alto' filas, como una sola columna: la tapa, las cuatro
    luces pegadas (2 filas cada una si cabe, si no 1), la base y el poste hasta abajo."""
    por_luz = 2 if alto >= 2 + 2 * len(LUCES) else 1
    vacio = " " * (_ANCHO_TORRE - 4)
    filas = [[(POSTE, "▄▄▄▄"), ("", vacio)]]
    for nombre in LUCES:
        foco, estilo = _luz(nombre, animo)
        filas.append([(foco, "████"), ("", " "), (estilo, nombre.ljust(_ANCHO_TORRE - 5))])
        filas += [[(foco, "████"), ("", vacio)]] * (por_luz - 1)
    filas.append([(POSTE, "▀▜▛▀"), ("", vacio)])
    while len(filas) < alto:
        filas.append([(POSTE, " ▐▌ "), ("", vacio)])
    return filas[:alto]


def _barra(e, ancho):
    """La barra ━━━ de un movimiento y el detalle a su lado."""
    detalle = f"  {e.detalle}" if e.detalle else ""
    largo = max(4, min(24, ancho - get_cwidth(detalle)))
    lleno = round(max(0.0, min(1.0, e.progreso)) * largo)
    return [(TONOS[e.animo].color, "━" * lleno), (POSTE, "━" * (largo - lleno)),
            (GRIS, _cortar(detalle, ancho - largo))]


def _textos(e, ancho, alto):
    """Titular, línea en blanco, qué se hace y la pista, centrados en 'alto' filas."""
    tono = TONOS[e.animo]
    bloque = [
        [(f"bold {tono.color}", _cortar(e.titular, ancho))],
        [("", " " * ancho)],
        [(TENUE if e.viejo else TEXTO, _cortar(e.linea2, ancho))],
        [(AVISO if e.viejo else GRIS, _cortar(e.linea3, ancho))],
    ]
    if e.progreso is not None:
        bloque.append(_barra(e, ancho))
    if len(bloque) > alto:
        del bloque[1]     # sin la fila de aire
    arriba = max(0, (alto - len(bloque)) // 2)
    vacia = [("", " " * ancho)]
    filas = [vacia] * arriba + bloque
    return (filas + [vacia] * alto)[:alto]


def dibujar(idle, e, ancho, modo):
    """Fragmentos (estilo, texto) de la franja, sin la línea inferior. El fondo lo pone
    la ventana (fondo(e)); aquí solo van los colores de las letras."""
    if modo == "compacta":
        return _compacta(idle, e, ancho)

    filas = ALTO[modo] - 1          # sin la línea inferior
    cubo = _cubo(idle, e.animo, cara=(modo == "cara"))
    alto = len(cubo)
    con_torre = ancho - _MARGEN * 2 - _ANCHO_CUBO - 4 - 3 - _ANCHO_TORRE >= 20
    ancho_texto = ancho - _MARGEN * 2 - _ANCHO_CUBO - 4 - ((3 + _ANCHO_TORRE) if con_torre else 0)
    textos = _textos(e, ancho_texto, alto)
    torre = _torre(e.animo, filas) if con_torre else []

    margen = [("", " " * _MARGEN)]
    sin_cubo = [("", " " * _ANCHO_CUBO)]
    sin_texto = [("", " " * ancho_texto)]
    partes = []
    for i in range(filas):
        j = i - 1                   # una fila de aire arriba de Cubo
        dentro = 0 <= j < alto
        partes += margen + (cubo[j] if dentro else sin_cubo) + [("", "    ")] + (textos[j] if dentro else sin_texto)
        if con_torre:               # la torre ocupa todo el alto, de la tapa al poste
            partes += [("", "   ")] + torre[i]
        if i < filas - 1:
            partes.append(("", "\n"))
    return partes


def _compacta(idle, e, ancho):
    """Una sola línea: la carita, el titular, qué se hace y, a la derecha, las cuatro luces."""
    tono = TONOS[e.animo]
    cara = list(to_formatted_text(HTML(idle.cubo.mini(parpadeo=int(time.time() * 2) % 8 == 0))))
    luces = []
    for nombre in LUCES:
        foco, _ = _luz(nombre, e.animo)
        luces += [("", " "), (foco, "■")]
    ancho_cara = sum(get_cwidth(t) for _, t in cara)
    libre = ancho - 1 - ancho_cara - 2 - 2 * len(LUCES) - 1   # lo que queda para los textos
    titular = _cortar(e.titular, min(get_cwidth(e.titular), max(0, libre)))
    resto = max(0, libre - get_cwidth(titular))
    detalle = e.linea3 if e.viejo else (e.linea2.strip() or e.linea3)
    detalle = ("   " + _cortar(detalle, resto - 3)) if resto > 6 and detalle else " " * resto
    return ([("", " ")] + cara + [("", "  "), (f"bold {tono.color}", titular), (AVISO if e.viejo else GRIS, detalle)]
            + luces + [("", " ")])


def fondo(e):
    return f"bg:{TONOS[e.animo].banda}"


def estilo_linea(e):
    """La línea inferior de la franja."""
    return f"bg:{FONDO_SALIDA} {TONOS[e.animo].apagado}"

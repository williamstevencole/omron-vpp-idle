"""Panel lateral de la pantalla completa: el robot en vivo.

Se redibuja varias veces por segundo, así que solo usa valores en caché del backend
(ficha()), nunca consulta al controlador. El hilo de BackendAce actualiza la posición
y las articulaciones cada medio segundo.
"""

import time

from prompt_toolkit.formatted_text import HTML, to_formatted_text

from .. import __version__

ANCHO_LATERAL = 34

_TITULO = "bold #e0e0e0"
_ETIQUETA = "#6c7086"
_VALOR = "#e0e0e0"
_ACENTO = "bold #5fd7ff"


def _cortar(texto, ancho=ANCHO_LATERAL - 3):
    return texto if len(texto) <= ancho else texto[:ancho - 1] + "…"


def _seccion(partes, titulo):
    partes += [("", "\n"), (_TITULO, f" {titulo}\n")]


def _fila(partes, etiqueta, valor, estilo=_VALOR, ancho_etiqueta=8):
    partes += [(_ETIQUETA, f" {etiqueta:<{ancho_etiqueta}}"), (estilo, f"{valor}\n")]


def panel_lateral(idle, columnas=None) -> list:
    """Fragmentos (estilo, texto) de prompt_toolkit."""
    b = idle.backend
    cubo = to_formatted_text(HTML(idle.cubo.mini(parpadeo=int(time.time() * 2) % 8 == 0)))
    partes = [("", " ")] + list(cubo) + [(_ACENTO, "  V+ IDLE"), (_ETIQUETA, f" {__version__}\n")]

    f = b.ficha() if hasattr(b, "ficha") else None
    if f is None:
        _seccion(partes, "Conexión")
        partes.append((_VALOR, " " + _cortar(b.estado_corto()) + "\n"))
        return partes + _pie()

    real = f.conexion == "ROBOT REAL"
    _seccion(partes, "Robot")
    partes.append((_ACENTO, " " + _cortar(f.modelo.rstrip(".")) + "\n"))
    if f.tipo:
        partes.append((_ETIQUETA, f" {f.tipo} · {len(f.juntas)} articulaciones\n"))

    _seccion(partes, "Conexión")
    partes.append(("bold #ff5f5f" if real else "bold #87d787", f" {f.conexion}\n"))
    if f.direccion and f.direccion != "local":
        partes.append((_ETIQUETA, f" {f.direccion}\n"))
    _fila(partes, "estado", _cortar(f.estado, 22))
    _fila(partes, "velocidad", f"{f.velocidad:g} %" if f.velocidad is not None else "?", ancho_etiqueta=10)
    fondo = getattr(b, "en_fondo", None)
    if fondo:
        _fila(partes, "corriendo", _cortar(fondo, 20), "bold #ffd75f", ancho_etiqueta=10)

    if f.juntas:
        _seccion(partes, "Articulaciones")
        arts = f.articulaciones
        for i, v in enumerate(f.juntas):
            unidad = arts[i].unidad if i < len(arts) else ""
            partes += [(_ACENTO, f" J{i + 1}"), (_VALOR, f" {v:10.2f} {unidad}\n")]
        if f.nota:
            partes.append((_ETIQUETA + " italic", " (sin cinemática)\n"))

    if f.pose:
        _seccion(partes, "Efector")
        etiquetas = ("X", "Y", "Z", "yaw", "pitch", "roll")
        for i in range(0, len(f.pose), 2):   # dos por línea: X Y, Z yaw, pitch roll
            for e, v in zip(etiquetas[i:i + 2], f.pose[i:i + 2]):
                partes += [(_ETIQUETA, f" {e:<5}"), (_VALOR, f"{v:9.2f}")]
            partes.append(("", "\n"))

    if f.direccion != "local" and (f.controlador not in ("", "?") or f.version):
        _seccion(partes, "Controlador")
        partes.append((_ETIQUETA, " " + _cortar(f.controlador) + "\n"))
        if f.version:
            partes.append((_ETIQUETA, " eV+ " + _cortar(f.version.split(" (")[0], 26) + "\n"))
    return partes + _pie()


def _pie():
    return [("", "\n"), (_ETIQUETA + " italic",
             " /robot ficha · /ayuda\n Tab completa · PgUp/PgDn scroll\n Ctrl+D salir\n")]

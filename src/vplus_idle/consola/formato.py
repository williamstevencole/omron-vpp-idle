"""Cómo se ve en la salida lo escrito y lo que responde V+.

Solo arma Text de rich (sin imprimir): el eco de la línea como en un chat,
el resultado con los números en ámbar y la pinza de OPEN / CLOSE.
"""

import re

from rich.text import Text

from ..paleta import ACENTO, NUMERO, OK, TENUE

PINZA = {"OPEN": "abierta", "OPENI": "abierta", "CLOSE": "cerrada", "CLOSEI": "cerrada"}

_NUMERO = re.compile(r"(?<![\w.])[-+]?\d+(?:\.\d+)?(?![\w])")
_ENVIADO_COMO = re.compile(r"^\(enviado como (DO) .*\)$")


def con_numeros(texto, estilo="", color_numeros=NUMERO):
    """Text de rich con los números en ámbar."""
    t = Text(texto, style=estilo)
    t.highlight_regex(_NUMERO, color_numeros)
    return t


def eco_de_linea(linea):
    """La línea escrita como en el chat: "❯ /comando" en negrita, o la instrucción V+
    en azul y sus argumentos con los números en ámbar."""
    t = Text("❯ ", style=TENUE)
    if linea.startswith("/") or linea.startswith("."):
        t.append(linea, style="bold")
        return t
    palabra, _, resto = linea.partition(" ")
    t.append(palabra.split("(")[0], style=f"bold {ACENTO}")
    t.append_text(con_numeros(palabra[len(palabra.split("(")[0]):] + (" " + resto if resto else "")))
    return t


def resultado_chat(resultado):
    """El resultado para el chat de la pantalla: un movimiento en verde, los números
    en ámbar y "(enviado como DO ...)" atenuado al final de la línea de antes."""
    color = OK if resultado.tipo == "movimiento" else ""
    salida = Text()
    for linea in resultado.texto.splitlines():
        if _ENVIADO_COMO.match(linea.strip()):
            salida.append("   · con DO", style=TENUE)
            continue
        if salida:
            salida.append("\n")
        salida.append_text(con_numeros(linea, color))
    return salida


def pinza_de_linea(linea):
    """'abierta' / 'cerrada' si la línea es OPEN(I) / CLOSE(I), con o sin DO."""
    palabras = linea.upper().split()
    if palabras[:1] == ["DO"]:
        palabras = palabras[1:]
    return PINZA.get(palabras[0]) if palabras else None

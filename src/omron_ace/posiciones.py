"""Posiciones guardadas en el controlador (variables de ubicación de V+), sin dependencias.

En V+ hay dos tipos:
- transformación (pick): X, Y, Z en mm y yaw, pitch, roll en grados.
- punto de precisión (#pick): un valor por articulación.

LISTL las muestra con el nombre y sus valores, una por línea.
"""

import re
from dataclasses import dataclass

_NUMERO = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
_NOMBRE = re.compile(r"^#?[A-Za-z][\w.]*(\[[^\]]*\])?$")


@dataclass
class Posicion:
    nombre: str
    valores: tuple          # 6 valores (transformación) o uno por articulación (precisión)

    @property
    def precision(self) -> bool:
        return self.nombre.startswith("#")


def es_nombre_valido(nombre: str) -> bool:
    """Nombre de variable de V+: empieza con letra; letras, números, punto y guion bajo."""
    return bool(re.fullmatch(r"[A-Za-z][\w.]{0,14}", nombre or ""))


def leer_listl(texto: str) -> list:
    """Las posiciones de la salida de LISTL.

    Acepta el nombre y sus valores en la misma línea o, si el nombre es largo,
    los valores en la línea siguiente. Las líneas que no son posiciones
    (encabezados, avisos) se ignoran."""
    posiciones = []
    pendiente = None
    for linea in (texto or "").splitlines():
        piezas = linea.split()
        if not piezas:
            continue
        numeros = [p for p in piezas if re.fullmatch(_NUMERO, p)]
        if _NOMBRE.match(piezas[0]) and not re.fullmatch(_NUMERO, piezas[0]):
            valores = piezas[1:]
            if valores and len(numeros) == len(valores):
                posiciones.append(Posicion(piezas[0], tuple(float(v) for v in valores)))
                pendiente = None
            elif not valores:
                pendiente = piezas[0]          # el nombre solo: los valores vienen abajo
            else:
                pendiente = None
        elif pendiente and len(numeros) == len(piezas):
            posiciones.append(Posicion(pendiente, tuple(float(v) for v in piezas)))
            pendiente = None
    return posiciones

"""Qué robot es: lee la salida del comando ID y deduce el tipo de cada articulación.

Salida de ID en el emulador de ACE 4.8 (docs/09-robot-i4-350L.md):

    Controller:  3000-0000000
                 Product Emulator
    Robot 1:     5430-0 1000-0-0 6
                 i4 350L 180mm Robot.
                 6.102C9 (Build Date: Nov  5 2025)

Un controlador real puede traer más líneas (otros robots, opciones): lo que no se
reconoce se ignora y el texto completo queda en IdRobot.texto.
"""

import re
from dataclasses import dataclass, field

_ENCABEZADO = re.compile(r"^(Controller|Robot\s+(\d+))\s*:\s*(.*)$", re.I)


@dataclass
class IdRobot:
    controlador: str = ""          # "Product Emulator"
    serie_controlador: str = ""    # "3000-0000000"
    robot: str = ""                # "i4 350L 180mm Robot."
    codigo_robot: str = ""         # "5430-0 1000-0-0 6"
    version: str = ""              # "6.102C9 (Build Date: Nov  5 2025)"
    texto: str = ""
    extra: list = field(default_factory=list)  # otras líneas del bloque del robot


def leer_id(texto: str, robot: int = 1) -> IdRobot:
    """Interpreta la salida de ID. Lo que falte queda en ""."""
    ident = IdRobot(texto=(texto or "").strip())
    bloques: dict = {}
    actual = None
    for linea in ident.texto.splitlines():
        m = _ENCABEZADO.match(linea.strip())
        if m:
            actual = "controlador" if m.group(2) is None else int(m.group(2))
            bloques[actual] = [m.group(3).strip()]
        elif actual is not None and linea.strip():
            bloques[actual].append(linea.strip())

    ctrl = bloques.get("controlador", [])
    if ctrl:
        ident.serie_controlador = ctrl[0]
        ident.controlador = " ".join(ctrl[1:])
    rob = bloques.get(robot, [])
    if rob:
        ident.codigo_robot = rob[0]
        resto = rob[1:]
        # La versión del software es la línea que empieza con un número (6.102C9 ...)
        version = next((l for l in resto if re.match(r"^\d+\.\d+", l)), "")
        ident.version = version
        resto = [l for l in resto if l != version]
        if resto:
            ident.robot = resto[0]
            ident.extra = resto[1:]
    return ident


@dataclass(frozen=True)
class Articulacion:
    nombre: str        # "J1"
    lineal: bool       # True: mm; False: grados
    descripcion: str   # "Hombro (giro de la base)"

    @property
    def unidad(self):
        return "mm" if self.lineal else "°"


# SCARA (i4, eCobra, Cobra...): J3 es el eje vertical, en mm.
_SCARA = [
    ("Hombro (giro de la base)", False),
    ("Codo", False),
    ("Eje vertical (crece hacia abajo)", True),
    ("Muñeca (giro de la herramienta)", False),
]
# Brazo de 6 ejes (Viper): todas rotacionales.
_SEIS_EJES = [
    ("Base", False), ("Hombro", False), ("Codo", False),
    ("Muñeca: giro", False), ("Muñeca: flexión", False), ("Muñeca: brida", False),
]
_ES_SCARA = re.compile(r"\b(i4|i4L|e?cobra|scara|cobra)\b", re.I)


def tipo_de_robot(modelo: str, n_juntas: int) -> str:
    """'SCARA', '6 ejes' o '' si no se reconoce."""
    if _ES_SCARA.search(modelo or "") or n_juntas == 4:
        return "SCARA"
    if re.search(r"viper", modelo or "", re.I) or n_juntas == 6:
        return "6 ejes"
    return ""


def articulaciones(modelo: str, n_juntas: int) -> list:
    """Nombre, tipo y unidad de cada articulación según el modelo. Si no se conoce,
    todas rotacionales (grados) sin descripción."""
    tipo = tipo_de_robot(modelo, n_juntas)
    tabla = _SCARA if tipo == "SCARA" else _SEIS_EJES if tipo == "6 ejes" else []
    resultado = []
    for i in range(n_juntas):
        desc, lineal = tabla[i] if i < len(tabla) else ("", False)
        resultado.append(Articulacion(f"J{i + 1}", lineal, desc))
    return resultado

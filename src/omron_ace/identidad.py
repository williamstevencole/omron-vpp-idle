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
from dataclasses import dataclass, field, replace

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
    minimo: float | None = None   # límite de software, en la unidad de la articulación
    maximo: float | None = None   # None: no se sabe
    corto: str = ""    # "hombro": para el panel lateral

    @property
    def unidad(self):
        return "mm" if self.lineal else "°"

    @property
    def con_limites(self):
        return self.minimo is not None and self.maximo is not None and self.minimo < self.maximo


# SCARA (i4, eCobra, Cobra...): J3 es el eje vertical, en mm.
_SCARA = [
    ("Hombro (giro de la base)", False, "hombro"),
    ("Codo", False, "codo"),
    ("Eje vertical (crece hacia abajo)", True, "vertical"),
    ("Muñeca (giro de la herramienta)", False, "muñeca"),
]
# Brazo de 6 ejes (Viper): todas rotacionales.
_SEIS_EJES = [
    ("Base", False, "base"), ("Hombro", False, "hombro"), ("Codo", False, "codo"),
    ("Muñeca: giro", False, "giro"), ("Muñeca: flexión", False, "flexión"), ("Muñeca: brida", False, "brida"),
]
_ES_SCARA = re.compile(r"\b(i4|i4L|e?cobra|scara|cobra)\b", re.I)

# Límites de catálogo por modelo: (expresión del modelo en ID, [(mínimo, máximo) por articulación]).
# Solo se usan si no se pudieron leer del controlador (BackendAce los busca con INRANGE).
# - i4-350L: hoja de datos de Omron i4L (J1 y J2 ±135°; una revisión más nueva dice ±136°,
#   así que es aproximado), J3 de 0 a 180 mm medido en el emulador (docs/09), J4 ±360°.
# - Viper 650/850: hoja de datos de Omron Viper 650 (J1 ±170°, J2 -190°/+45°, J3 -29°/+256°,
#   J4 ±190°, J5 ±120°, J6 ±360°). No verificado en el robot.
# - i4-650H/750H/850H: hoja de datos de Omron i4H (J1 ±152°, J2 ±140°, J4 ±360°); J3 va de
#   0 a la carrera del modelo, que dice su nombre en ID ("i4 850H 410mm" -> 410 mm).
#   None en la tabla: se completa con la carrera (_con_carrera).
LIMITES_DE_CATALOGO = [
    (re.compile(r"\bi4[\s-]*350\s*L\b", re.I),
     [(-135.0, 135.0), (-135.0, 135.0), (0.0, 180.0), (-360.0, 360.0)]),
    (re.compile(r"\bi4[\s-]*(650|750|850)\s*H\b", re.I),
     [(-152.0, 152.0), (-140.0, 140.0), None, (-360.0, 360.0)]),
    (re.compile(r"\bviper[\s-]*s?\s*(650|850)\b", re.I),
     [(-170.0, 170.0), (-190.0, 45.0), (-29.0, 256.0), (-190.0, 190.0), (-120.0, 120.0), (-360.0, 360.0)]),
]


def limites_de_catalogo(modelo: str) -> list:
    """[(mínimo, máximo)] del modelo según su hoja de datos, o [] si no está en la tabla."""
    for patron, limites in LIMITES_DE_CATALOGO:
        if patron.search(modelo or ""):
            return _con_carrera(limites, modelo)
    return []


def _con_carrera(limites, modelo):
    """Reemplaza un None de la tabla por (0, carrera) con la carrera del nombre del modelo
    ("410mm"); si el nombre no la dice, (None, None): ese eje queda sin límites."""
    m = re.search(r"(\d+)\s*mm\b", modelo or "", re.I)
    carrera = (0.0, float(m.group(1))) if m else (None, None)
    return [carrera if par is None else par for par in limites]


def tipo_de_robot(modelo: str, n_juntas: int) -> str:
    """'SCARA', '6 ejes' o '' si no se reconoce."""
    if _ES_SCARA.search(modelo or "") or n_juntas == 4:
        return "SCARA"
    if re.search(r"viper", modelo or "", re.I) or n_juntas == 6:
        return "6 ejes"
    return ""


def articulaciones(modelo: str, n_juntas: int, limites=None) -> list:
    """Nombre, tipo, unidad y límites de cada articulación según el modelo. Si no se
    conoce, todas rotacionales (grados) sin descripción. limites: [(mínimo, máximo)]
    que reemplaza a la tabla de catálogo (None en un extremo: no se sabe)."""
    tipo = tipo_de_robot(modelo, n_juntas)
    tabla = _SCARA if tipo == "SCARA" else _SEIS_EJES if tipo == "6 ejes" else []
    if limites is None:
        limites = limites_de_catalogo(modelo)
    resultado = []
    for i in range(n_juntas):
        desc, lineal, corto = tabla[i] if i < len(tabla) else ("", False, "")
        minimo, maximo = limites[i] if i < len(limites) else (None, None)
        resultado.append(Articulacion(f"J{i + 1}", lineal, desc, minimo, maximo, corto))
    return resultado


def con_limites_leidos(arts: list, limites: list) -> list:
    """Las articulaciones con los límites leídos del controlador. Un extremo que no se
    pudo leer (None) conserva el de catálogo."""
    resultado = []
    for i, a in enumerate(arts):
        minimo, maximo = limites[i] if i < len(limites) and limites[i] else (None, None)
        resultado.append(replace(a, minimo=a.minimo if minimo is None else minimo,
                                 maximo=a.maximo if maximo is None else maximo))
    return resultado

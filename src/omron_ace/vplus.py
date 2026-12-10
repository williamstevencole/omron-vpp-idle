"""Constantes del lenguaje y del controlador V+ / eV+ (sin dependencias).

Fuentes: docs/07-referencia-vplus.md y los manuales de Omron.
"""

# Instrucciones de programa: en el monitor solo corren con DO.
INSTRUCCIONES_PROGRAMA = frozenset({
    "MOVE", "MOVES", "APPRO", "APPROS", "DEPART", "DEPARTS", "READY", "DRIVE",
    "OPEN", "OPENI", "CLOSE", "CLOSEI", "RELAX", "RELAXI", "DELAY", "SIGNAL",
    "BREAK", "ATTACH", "DETACH", "LEFTY", "RIGHTY", "ABOVE", "BELOW",
})

# Valores de STATE(1): estado del robot.
ESTADOS_ROBOT = {
    0: "reiniciando", 1: "error fatal", 2: "potencia apagada", 3: "inicializando",
    4: "listo (manual)", 5: "calibrando", 7: "control de programa",
    8: "sin calibrar", 10: "presione botón de potencia", 11: "presione botón de potencia",
}

# Bits 13+ del valor de INRANGE (los bits 1-12 son "la articulacion N limita").
INRANGE_BITS = {
    4096: "colision detectada",
    8192: "demasiado cerca de la base",
    16384: "demasiado lejos",
    32768: "limita un motor (no la articulacion)",
    65536: "orientacion fuera de rango (Quattro)",
    131072: "no hay solucion cinematica",
}


def motivos_inrange(codigo: int) -> list:
    """Traduce el valor de INRANGE a una lista de motivos; vacia = alcanzable."""
    motivos = [f"articulacion {i + 1} en su limite" for i in range(12) if codigo >> i & 1]
    motivos += [texto for bit, texto in INRANGE_BITS.items() if codigo & bit]
    return motivos

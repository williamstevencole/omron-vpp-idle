"""Cómo se muestra una articulación: su valor, sus límites, su nombre corto y la regla.

Una sola regla para el panel lateral (lateral.py), el jog (jog.py) y la ficha de
/robot (ficha.py), así los tres dicen lo mismo de la misma articulación:

    J1 hombro   -44.41 °    -135° ├──────┃──┼─────────┤ +135°

- valor(): dos decimales y la unidad en 2 columnas ("°" o "mm"), para que los números
  queden alineados aunque se mezclen articulaciones rotacionales y lineales.
- limite(): con signo ("-135°", "+180 mm", "0°").
- fuera(): el valor está fuera de [mínimo, máximo]; se pinta con paleta.ERROR.
- corto(): "hombro", el nombre corto de la articulación.
- regla(): la regla ├──┼──┤ y dónde va la aguja ┃.

`art` es un omron_ace.identidad.Articulacion (o None si no se sabe nada de ella).
"""

AGUJA = "┃"


def unidad(art, otra="°"):
    """'°' o 'mm'; 'otra' si no se sabe de qué articulación es."""
    return art.unidad if art is not None else otra


def valor(v, unidad):
    """-44.41 °  /  12.00 mm: la unidad ocupa siempre 2 columnas."""
    return f"{v:.2f} {unidad:<2}"


def limite(x, unidad):
    """-135° / +180 mm / 0°; '—' si no se sabe."""
    if x is None:
        return "—"
    texto = f"{'+' if x > 0 else ''}{x:g}"
    return texto + ("°" if unidad == "°" else f" {unidad}")


def con_limites(art):
    return art is not None and art.con_limites


def fuera(art, v):
    """El valor está fuera de los límites (False si no hay límites o no hay valor)."""
    return con_limites(art) and v is not None and not art.minimo <= v <= art.maximo


def corto(art):
    """'hombro': Articulacion.corto o, si no tiene, la descripción sin el paréntesis y
    con minúscula ('Hombro (giro de la base)' -> 'hombro')."""
    if art is None:
        return ""
    if art.corto:
        return art.corto
    d = (art.descripcion or "").split(" (")[0].strip()
    return d[:1].lower() + d[1:]


def trazo(minimo, maximo, ancho):
    """La regla ├────┼────┤ de 'ancho' columnas; el ┼ marca el cero si está dentro."""
    celdas = ["─"] * ancho
    celdas[0], celdas[-1] = "├", "┤"
    if minimo < 0 < maximo:
        celdas[round(-minimo / (maximo - minimo) * (ancho - 1))] = "┼"
    return celdas


def regla(v, minimo, maximo, ancho):
    """(antes, después) de la aguja en la regla de 'ancho' columnas, y si el valor está
    fuera de [minimo, maximo]. La aguja ┃ va entre 'antes' y 'después'; fuera de los
    límites queda en el extremo más cercano."""
    celdas = trazo(minimo, maximo, ancho)
    k = round((v - minimo) / (maximo - minimo) * (ancho - 1))
    k = min(ancho - 1, max(0, k))
    return "".join(celdas[:k]), "".join(celdas[k + 1:]), not minimo <= v <= maximo

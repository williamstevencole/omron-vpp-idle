"""Las filas del dibujo del jog (vista.py): una por articulación, con su regla entre
los límites, o una por eje de mundo."""

from .. import articulaciones

ACENTO = "▎"          # la barra ámbar a la izquierda de la fila elegida
FLECHAS = "◀ ←  ▶ →"


def filas_articular(jog, w, libre=None):
    """Una fila alta por articulación:

        ▎ ┌───┐
        ▎ │ 1 │  J1          -44.41°   -140° ├────┃───┤ +140°   ◀ ←  ▶ →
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


def filas_mundo(jog, w, libre=None):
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


def largo(fragmentos) -> int:
    return sum(len(t) for _, t in fragmentos)


def _rellenar(fila, ancho, estilo):
    """Completa la fila hasta el ancho (con el fondo de la elegida) o la recorta."""
    falta = ancho - largo(fila)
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

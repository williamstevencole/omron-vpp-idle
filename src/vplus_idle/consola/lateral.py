"""Panel lateral de la pantalla completa: el robot en vivo.

    ╭─────────────────────────────╮
    │ i4 350L 180mm               │   la placa: modelo, tipo, controlador
    │ SCARA de 4 ejes             │
    │ Product Emulator, eV+ 6.102 │
    ╰─────────────────────────────╯
    ● Emulador de ACE                el ● tiene el color de la conexión
      127.0.0.1:1020
    Estado     listo (manual)
    Velocidad  █████░░░░░ 50 %

    Articulaciones
    J1 hombro          -44.41 °
       ├────────┃───┼──────────┤    la aguja ┃ dentro de [mínimo, máximo]
       -135°               +135°

Se redibuja varias veces por segundo, así que solo usa valores en caché del backend
(ficha()), nunca consulta al controlador: los límites se leen una vez al conectar y la
posición la actualiza el hilo de BackendAce cada medio segundo.

Si el backend avisa que el enlace falló (estado_enlace.vencido: la última lectura falló
o hace más de ~2 s que no hay una buena), los valores se atenúan y aparece
"Sin datos hace N s" con el error corto: lo que se ve es la última posición conocida,
no la de ahora.
"""

ANCHO_LATERAL = 34          # el mínimo; la pantalla le da ~30 % del ancho
FONDO_LATERAL = "#17191c"

_FONDO = f"bg:{FONDO_LATERAL}"
_TEXTO = f"{_FONDO} #e3e1d6"
_NEGRITA = f"{_TEXTO} bold"
_SECUNDARIO = f"{_FONDO} #9a9c94"
_TENUE = f"{_FONDO} #6c6f69"
_REGLA = f"{_FONDO} #4a4e55"
_VACIO = f"{_FONDO} #3a3d42"
_PLACA = "bg:#1c1f23"
_BORDE_PLACA = f"{_PLACA} #2e3237"
_AVISO = f"{_FONDO} bold #f2b300"
_FUERA = f"{_FONDO} bold #ef6a5e"
_FRANJA_REAL = "bg:#8f1f19 #ffffff"

# Color del ● y nombre de cada conexión (FichaRobot.conexion)
CONEXIONES = {
    "Simulador": ("#5f9ee0", "Simulador"),
    "Emulador de ACE": ("#b48ae6", "Emulador de ACE"),
    "ROBOT REAL": ("#ef6a5e", "Robot real"),
}

_MARGEN = 2                  # columnas a la izquierda (y 1 a la derecha)
_SANGRIA_REGLA = 3           # la regla va debajo del valor, corrida 3 columnas
ETIQUETAS_POSE = ("X", "Y", "Z", "yaw", "pitch", "roll")


def _cortar(texto, ancho):
    texto = str(texto)
    if ancho <= 0:
        return ""
    return texto if len(texto) <= ancho else texto[:ancho - 1] + "…"


def _mas_corto(ancho, *opciones):
    """La primera opción que cabe en 'ancho' (la última, cortada, si ninguna cabe)."""
    return next((o for o in opciones if len(o) <= ancho), _cortar(opciones[-1], ancho))


class _Lineas:
    """Arma el panel línea por línea; cada línea se rellena hasta el ancho con el fondo."""

    def __init__(self, ancho):
        self.ancho = ancho
        self.partes = []
        self._usado = 0

    def agregar(self, estilo, texto):
        self.partes.append((estilo, texto))
        self._usado += len(texto)

    def fin(self, fondo=_FONDO):
        if self._usado < self.ancho:
            self.partes.append((fondo, " " * (self.ancho - self._usado)))
        self.partes.append((fondo, "\n"))
        self._usado = 0

    def linea(self, *trozos, fondo=_FONDO):
        """Una línea con margen: trozos (estilo, texto)."""
        self.agregar(fondo, " " * _MARGEN)
        for estilo, texto in trozos:
            self.agregar(estilo, texto)
        self.fin(fondo)

    def blanco(self):
        self.fin()


def _numero(valor, unidad):
    """-135° / +180 mm / 0°, como en la maqueta."""
    texto = f"{valor:g}"
    if valor > 0:
        texto = "+" + texto
    return texto + ("°" if unidad == "°" else f" {unidad}")


def regla(valor, minimo, maximo, ancho):
    """(antes, después) de la aguja en una regla ├──┼──┤ de 'ancho' columnas, y si el
    valor está fuera de [minimo, maximo]. La aguja ┃ va entre 'antes' y 'después'."""
    celdas = ["─"] * ancho
    celdas[0], celdas[-1] = "├", "┤"
    tramo = maximo - minimo
    if minimo < 0 < maximo:
        celdas[round(-minimo / tramo * (ancho - 1))] = "┼"
    k = round((valor - minimo) / tramo * (ancho - 1))
    k = min(ancho - 1, max(0, k))
    return "".join(celdas[:k]), "".join(celdas[k + 1:]), not minimo <= valor <= maximo


def _placa(l, f):
    """El recuadro con el modelo, el tipo y el controlador."""
    interior = l.ancho - _MARGEN - 1 - 2          # sin los │ de los lados
    texto = interior - 2                           # un espacio a cada lado
    modelo = f.modelo.rstrip(".")
    if modelo.endswith(" Robot"):
        modelo = modelo[:-len(" Robot")]
    n = len(f.juntas)
    tipo = (f"SCARA de {n} ejes" if f.tipo == "SCARA" else f"Brazo de {f.tipo}" if f.tipo
            else f"{n} articulaciones" if n else "")
    controlador = f.controlador.split(" · ")[0] if f.controlador not in ("", "?") else ""
    version = f.version.split(" (")[0]
    if version:
        controlador = f"{controlador}, eV+ {version}" if controlador else f"eV+ {version}"

    l.linea((_BORDE_PLACA, "╭" + "─" * interior + "╮"))
    for estilo, contenido in ((f"{_PLACA} #e3e1d6 bold", modelo), (f"{_PLACA} #9a9c94", tipo),
                              (f"{_PLACA} #6c6f69", controlador)):
        if contenido:
            l.linea((_BORDE_PLACA, "│ "), (estilo, _cortar(contenido, texto).ljust(texto)), (_BORDE_PLACA, " │"))
    l.linea((_BORDE_PLACA, "╰" + "─" * interior + "╯"))


def _barra(velocidad, ancho):
    llenas = round(max(0.0, min(100.0, velocidad)) / 100 * ancho)
    return "█" * llenas, "░" * (ancho - llenas)


def enlace_vencido(b):
    """El EstadoEnlace del backend si sus datos están viejos; None si están al día
    (o si el backend no sabe decirlo)."""
    try:
        enlace = getattr(b, "estado_enlace", None)
    except Exception:  # noqa: BLE001 - el panel nunca debe caerse por esto
        return None
    return enlace if enlace is not None and enlace.vencido else None


def aviso_sin_datos(enlace):
    """'Sin datos hace 5 s' / 'Sin datos del controlador'."""
    if enlace.hace is None:
        return "Sin datos del controlador"
    return f"Sin datos hace {enlace.hace:.0f} s"


def _sin_datos(l, enlace):
    util = l.ancho - _MARGEN - 1
    l.linea((_AVISO, "▲ "), (_AVISO, _cortar(aviso_sin_datos(enlace), util - 2)))
    if enlace.error:
        l.linea((_TENUE, "  " + _cortar(enlace.error, util - 2)))


def _conexion(l, f, b):
    color, nombre = CONEXIONES.get(f.conexion, ("#9a9c94", f.conexion))
    util = l.ancho - _MARGEN - 1
    l.linea((f"{_FONDO} {color}", "●"), (_TEXTO, " "), (_NEGRITA, _cortar(nombre, util - 2)))
    direccion = "local, sin ACE" if f.direccion == "local" else f.direccion
    if direccion:
        l.linea((_SECUNDARIO, "  " + _cortar(direccion, util - 2)))
    l.linea((_SECUNDARIO, "Estado     "), (_TEXTO, _cortar(f.estado, util - 11)))
    if f.velocidad is None:
        l.linea((_SECUNDARIO, "Velocidad  "), (_TEXTO, "?"))
    else:
        llenas, vacias = _barra(f.velocidad, max(5, min(20, util - 11 - 6)))
        l.linea((_SECUNDARIO, "Velocidad  "), (_TEXTO, llenas), (_VACIO, vacias), (_TEXTO, f" {f.velocidad:g} %"))
    fondo = getattr(b, "en_fondo", None)
    if fondo:
        l.linea((_SECUNDARIO, "Corriendo  "), (_AVISO, _cortar(fondo, util - 11)))


def _articulaciones(l, f, viejo=False):
    """viejo: los datos no están al día; los valores y la aguja van atenuados."""
    valor_ok = _TENUE if viejo else _TEXTO
    aguja_ok = _TENUE if viejo else _NEGRITA
    util = l.ancho - _MARGEN - 1
    ancho_regla = util - _SANGRIA_REGLA
    arts = f.articulaciones
    l.linea((_NEGRITA, "Articulaciones"))
    for i, v in enumerate(f.juntas):
        art = arts[i] if i < len(arts) else None
        unidad = art.unidad if art else ""
        nombre = art.nombre if art else f"J{i + 1}"
        corto = (art.corto if art else "") or ""
        valor = f"{v:.2f} {unidad:<2}"
        hueco = util - len(nombre) - 1 - len(valor)
        con_regla = art is not None and art.con_limites and ancho_regla >= 5
        antes = despues = ""
        fuera = False
        if con_regla:
            antes, despues, fuera = regla(v, art.minimo, art.maximo, ancho_regla)
        l.linea((_NEGRITA, nombre + " "), (_SECUNDARIO, _cortar(corto, hueco - 1).ljust(max(0, hueco))),
                (_FUERA if fuera and not viejo else valor_ok, valor))
        if con_regla:
            sangria = " " * _SANGRIA_REGLA
            l.linea((_REGLA, sangria + antes), (_FUERA if fuera and not viejo else aguja_ok, "┃"), (_REGLA, despues))
            mn, mx = _numero(art.minimo, unidad), _numero(art.maximo, unidad)
            l.linea((_TENUE, sangria + mn + " " * max(1, ancho_regla - len(mn) - len(mx)) + mx))
    if f.nota:
        l.linea((f"{_TENUE} italic", "(sin cinemática)"))


def _efector(l, f, viejo=False):
    """Dos valores por línea: X yaw, Y pitch, Z roll. viejo: atenuados."""
    valor = _TENUE if viejo else _TEXTO
    util = l.ancho - _MARGEN - 1
    mitad = util // 2
    l.linea((_NEGRITA, "Efector"))
    filas = (len(f.pose) + 1) // 2
    for i in range(filas):
        trozos = []
        for j in (i, i + filas):
            if j < len(f.pose):
                trozos += [(_SECUNDARIO, f"{ETIQUETAS_POSE[j]:<5}"), (valor, f"{f.pose[j]:>{mitad - 6}.2f} ")]
        l.linea(*trozos)


def panel_lateral(idle, columnas=None) -> list:
    """Fragmentos (estilo, texto) de prompt_toolkit para un panel de 'columnas' de ancho."""
    l = _Lineas(max(24, columnas or ANCHO_LATERAL))
    b = idle.backend
    f = b.ficha() if hasattr(b, "ficha") else None

    if f is not None and f.conexion == "ROBOT REAL":
        resto = _mas_corto(l.ancho - _MARGEN - 1 - len("Robot real"),
                           "   velocidad limitada al 10 %", "  velocidad máx. 10 %")
        l.linea((f"{_FRANJA_REAL} bold", "Robot real"), (_FRANJA_REAL, resto), fondo=_FRANJA_REAL)
    l.blanco()

    if f is None:
        l.linea((_NEGRITA, "Conexión"))
        l.linea((_TEXTO, _cortar(b.estado_corto(), l.ancho - _MARGEN - 1)))
        return l.partes

    _placa(l, f)
    l.blanco()
    _conexion(l, f, b)
    enlace = enlace_vencido(b)
    if enlace is not None:
        _sin_datos(l, enlace)
    if f.juntas:
        l.blanco()
        _articulaciones(l, f, viejo=enlace is not None)
    if f.pose:
        l.blanco()
        _efector(l, f, viejo=enlace is not None)
    l.blanco()
    l.linea((_TENUE, _mas_corto(l.ancho - _MARGEN - 1, "/robot muestra la ficha completa", "/robot: ficha completa")))
    return l.partes

"""Modo jog: mover el robot con el teclado viendo la posición en vivo.

Dos sistemas (Tab cambia):
- articular (por defecto): se elige una articulación con su número (1-6) y se
  mueve con ↑/↓. Es lo más simple en un brazo de 6 ejes (Viper): no hay que
  pensar en coordenadas ni se choca con los límites de la orientación.
- mundo: X, Y, Z y giro de la herramienta con las flechas y PgUp/PgDn.

Dos modos de movimiento (M cambia):
- continuo: mientras la tecla está apretada el robot se mueve; al soltarla para.
- pasos: cada pulsación es un movimiento corto y exacto (DRIVE en articular,
  MOVES en mundo).

+/- cambian la velocidad (continuo) o el tamaño del paso (pasos).

La terminal no avisa cuando se suelta una tecla: se nota porque dejan de llegar las
repeticiones automáticas del teclado. Por eso, en modo continuo, el robot sigue
mientras lleguen repeticiones y para poco después de la última.

Dónde se ve: Jog es una vista de la pantalla (idle.en_area): se dibuja en el área
izquierda, bajo la franja de Cubo, con el panel del robot a la derecha. La pantalla
pide contenedor(), teclas(), foco(), estilo() y banda(), le asigna al_terminar y
llama al_abrir()/al_cerrar(). Sin pantalla (pruebas, tubería) idle.en_area llama
correr(), que abre una aplicación propia con el mismo contenedor.
"""

import logging
import threading
import time

from prompt_toolkit.application import Application
from prompt_toolkit.application.current import get_app_or_none
from prompt_toolkit.formatted_text import to_formatted_text
from prompt_toolkit.formatted_text.utils import split_lines
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import Layout, Window
from prompt_toolkit.layout.controls import UIContent, UIControl
from prompt_toolkit.styles import Style

_log = logging.getLogger("vplus_idle.jog")

# Colores de la maqueta (docs de diseño): texto claro, apagado, tenue y ámbar para lo
# que se está moviendo o se eligió.
_TEXTO, _APAGADO, _TENUE, _REGLA = "#e3e1d6", "#9a9c94", "#6c6f69", "#4a4e55"
_AMBAR, _FONDO_ELEGIDA, _OSCURO, _BORDE = "#f2b300", "#262a2f", "#1c1f23", "#3a3f46"

# Las clases llevan el prefijo jog- para no pisar las de la pantalla, que suma este
# estilo al suyo mientras el jog está abierto.
ESTILO_JOG = Style.from_dict({
    "jog-area": f"bg:{_OSCURO} {_TEXTO}",       # el fondo de toda el área
    "jog-texto": _TEXTO,
    "jog-eje": _APAGADO,                       # descripción de la articulación
    "jog-valor": f"bold {_TEXTO}",
    "jog-nombre": f"bold {_TEXTO}",
    "jog-tecla": f"bold {_TEXTO}",             # pie: la tecla
    "jog-ayuda": _APAGADO,                     # la explicación bajo el estado
    "jog-ayuda-pie": _TENUE,                   # pie: qué hace la tecla
    "jog-selector": _TENUE,                    # la tecla de cada selector (Tab, M, +/-)
    "jog-opcion": _APAGADO,
    "jog-chip": f"bg:{_FONDO_ELEGIDA} {_APAGADO}",
    "jog-opcion-elegida": f"bg:{_TEXTO} {_OSCURO} bold",
    "jog-nivel-elegido": f"bg:{_AMBAR} {_OSCURO} bold",
    "jog-caja": _BORDE,                        # el borde de la cajita del número
    "jog-caja-elegida": _AMBAR,
    "jog-numero": f"{_APAGADO} bold",
    "jog-numero-elegido": f"{_AMBAR} bold",
    "jog-caja-llena": f"bg:{_BORDE} {_APAGADO} bold",       # cajita en una línea (poco alto)
    "jog-caja-llena-elegida": f"bg:{_AMBAR} {_OSCURO} bold",
    "jog-fila": f"bg:{_FONDO_ELEGIDA}",                     # fondo de la fila elegida
    "jog-acento": f"{_AMBAR} bold",                         # la barra a la izquierda de la elegida
    "jog-valor-elegido": f"{_AMBAR} bold",
    "jog-regla": _REGLA,
    "jog-limite": _TENUE,
    "jog-aguja": f"{_TEXTO} bold",
    "jog-aguja-elegida": f"{_AMBAR} bold",
    "jog-estado": f"{_AMBAR} bold",                         # ▲ ↑  ▼ ↓
    "jog-separador": "#2c3036",
    "jog-ok": "#87ff87",
    "jog-error": "#ff5f5f bold",
    "jog-moviendo": f"{_AMBAR} bold",
})

# Modo continuo: cuánto se espera una repetición de la tecla antes de dar por hecho
# que se soltó. La primera repetición tarda más (el retardo del teclado, ~0,5 s).
ESPERA_PRIMERA = 0.55     # s
ESPERA_REPETICION = 0.15  # s
INTERVALO = 0.05          # s entre llamadas al controlador (mantiene vivo el jog)

# Niveles que se eligen con +/-; con el robot real no se ofrece el último.
VELOCIDADES = [10, 20, 35, 50, 75, 100]   # % de la velocidad del monitor (continuo).
# Con la aceleración de fábrica, más de 25 % forzaba al Viper: idle.jog la baja (ACCEL).
PASOS_ARTICULAR = [1, 5, 15]        # grados (mm si la articulación es lineal)
PASOS_MUNDO = [1, 10, 50]           # mm (grados para el giro: 1, 5, 15)
GIRO_POR_PASO = {1: 1, 10: 5, 50: 15}

# Mundo: tecla -> (eje, signo)
TECLAS_MUNDO = {
    "right": ("dx", 1), "left": ("dx", -1),
    "up": ("dy", 1), "down": ("dy", -1),
    "pageup": ("dz", 1), "pagedown": ("dz", -1),
    ".": ("droll", 1), ",": ("droll", -1),
}
NOMBRE_EJE = {"dx": "X", "dy": "Y", "dz": "Z", "droll": "giro"}

ACENTO = "▎"          # la barra ámbar a la izquierda de la fila elegida
FLECHAS = "▲ ↑  ▼ ↓"


def nombre_eje(eje):
    return f"J{eje[1:]}" if eje.startswith("j") else NOMBRE_EJE[eje]


class _Lienzo(UIControl):
    """Dibuja el jog con el ancho y el alto del área que le da la pantalla (no los de
    toda la terminal: el área es ~70 % del ancho)."""

    def __init__(self, jog):
        self.jog = jog

    def _lineas(self, ancho, alto):
        return list(split_lines(to_formatted_text(self.jog._dibujar(ancho, alto))))

    def preferred_height(self, width, max_available_height, wrap_lines, get_line_prefix):
        return len(self._lineas(width, None))

    def create_content(self, width, height):
        app = get_app_or_none()
        if app is not None and app.is_running:
            self.jog._app_visible = app        # para invalidar desde los hilos del jog
        lineas = self._lineas(width, height)
        return UIContent(get_line=lambda i: lineas[i], line_count=len(lineas), show_cursor=False)

    def is_focusable(self):
        return True


class Jog:
    def __init__(self, backend, real=False, en_hilo=True, input=None, output=None):
        self.backend = backend
        self.real = real
        self.articular = hasattr(backend, "mover_articulacion")
        self.n_juntas = len(getattr(backend, "juntas", None) or ()) or 6
        self.junta = 1
        self.i_nivel = 0
        self.continuo_posible = hasattr(backend, "jog_mover")
        self.continuo = self.continuo_posible
        self.aviso = ""            # por qué no hay jog continuo (queda fijo en el panel)
        self.en_hilo = en_hilo
        self.moviendo = False
        self.movimientos = 0
        self.mensaje = ("", "")
        self._saludo()
        # modo continuo
        self.tecla = None          # (eje, signo) apretada
        self.limite = 0.0          # hasta cuándo seguir sin una nueva repetición
        self._en_jog = False       # el controlador está en jog
        self._usado = False        # se usó el jog continuo (hay que terminarlo al salir)
        self._candado = threading.Lock()   # una sola llamada al backend a la vez
        # tecla y limite los escriben las teclas (hilo de prompt_toolkit) y el hilo del
        # jog: se leen y cambian juntos con este candado, que nunca espera al backend.
        self._candado_tecla = threading.Lock()
        self._hilo = None          # el que llama a tick() cada INTERVALO
        self._hilo_paso = None
        self._vivo = threading.Event()
        # vista
        self.al_terminar = None    # lo asigna la pantalla (idle.en_area)
        self.app = None            # la aplicación propia de correr(), sin pantalla
        self._app_visible = None   # la aplicación que dibuja el jog (para invalidar)
        self._input, self._output = input, output
        self._ventana = Window(_Lienzo(self), style="class:jog-area", wrap_lines=False)
        self._kb = self._teclas()

    # -- vista (contrato de idle.en_area) ---------------------------------------
    def contenedor(self):
        return self._ventana

    def teclas(self):
        return self._kb

    def foco(self):
        return self._ventana

    def estilo(self):
        return ESTILO_JOG

    def banda(self):
        """Lo que dice la franja de Cubo mientras el jog está abierto."""
        titular = (f"Jog {'articular' if self.articular else 'mundo'}, "
                   f"{'continuo' if self.continuo else 'pasos'}")
        tecla = self.tecla          # una sola lectura: el hilo del jog puede borrarla
        if self.moviendo:
            if self.continuo and tecla:
                eje, signo = tecla
                return {"animo": "trabajando", "titular": titular,
                        "linea2": f"Moviendo {nombre_eje(eje)} en {'+' if signo > 0 else '−'}",
                        "linea3": "Suelta la tecla para parar."}
            return {"animo": "trabajando", "titular": titular, "linea2": "Moviendo…",
                    "linea3": "Espacio lo detiene."}
        return {"animo": "error" if self.mensaje[0] == "error" else "normal", "titular": titular,
                "linea2": self.mensaje[1], "linea3": "Esc vuelve a la consola."}

    def al_abrir(self):
        """Pone en marcha el hilo del jog continuo."""
        if self.en_hilo and self.continuo_posible and self._hilo is None:
            self._vivo.set()
            self._hilo = threading.Thread(target=self._bucle, daemon=True)
            self._hilo.start()

    def al_cerrar(self):
        """Para los hilos y, si el robot quedó en jog, lo devuelve a la consola.

        Se puede llamar desde cualquier hilo (la pantalla lo hace fuera del de
        prompt_toolkit): solo espera a los hilos y habla con el backend; para redibujar
        usa app.invalidate(), que es seguro entre hilos."""
        self._vivo.clear()
        actual = threading.current_thread()
        hilo, self._hilo = self._hilo, None
        if hilo is not None and hilo is not actual:
            hilo.join()
        paso, self._hilo_paso = self._hilo_paso, None
        if paso is not None and paso is not actual:
            paso.join()
        self.terminar()

    def _terminar(self, resultado):
        """Cierra la vista: avisa a la pantalla o sale de la aplicación propia."""
        if self.al_terminar is not None:
            self.al_terminar(resultado)
        elif self.app is not None and self.app.is_running:
            self.app.exit(result=resultado)

    def _refrescar(self):
        """Pide redibujar (se llama desde los hilos del jog)."""
        for app in (self.app, self._app_visible):
            if app is not None and app.is_running:
                app.invalidate()
                return

    # -- estado ---------------------------------------------------------------
    @property
    def niveles(self):
        if self.continuo:
            # Es un % de la velocidad del monitor, que con el robot real ya arranca baja
            # (10 %): se ofrecen todas. El tope lo pone /velocidad.
            return VELOCIDADES
        n = PASOS_ARTICULAR if self.articular else PASOS_MUNDO
        return n[:-1] if self.real else n

    @property
    def valor_nivel(self):
        return self.niveles[min(self.i_nivel, len(self.niveles) - 1)]

    @property
    def nivel(self):
        v = self.valor_nivel
        if self.continuo:
            monitor = getattr(self.backend, "velocidad", None)
            if isinstance(monitor, (int, float)) and monitor > 0:
                return f"velocidad {v} % del monitor (≈{v * monitor / 100:g} % real)"
            return f"velocidad {v} %"
        if self.articular:
            return f"paso {v}° (mm si la articulación es lineal)"
        return f"paso {v} mm / {GIRO_POR_PASO[v]}°"

    def _saludo(self):
        if self.articular:
            texto = "Elige la articulación con su número y muévela con ↑/↓."
        else:
            texto = "Muévete con las flechas y PgUp/PgDn."
        if self.continuo:
            texto += " Mantén la tecla; suéltala para parar."
        self.mensaje = ("", texto)

    # -- dibujo ---------------------------------------------------------------
    def _ancho_terminal(self) -> int:
        """Sin área (dibujo suelto, pruebas): las columnas de la terminal, menos una."""
        try:
            columnas = self._output.get_size().columns
        except Exception:  # noqa: BLE001 - sin salida (pruebas)
            columnas = 80
        return max(40, columnas - 1)

    def _articulaciones(self) -> list:
        """omron_ace.identidad.Articulacion de cada junta (nombre, descripción, límites)."""
        arts = getattr(self.backend, "articulaciones", None)
        if not arts and hasattr(self.backend, "ficha"):
            try:
                arts = self.backend.ficha().articulaciones
            except Exception:  # noqa: BLE001
                arts = None
        return list(arts or ())

    def _dibujar(self, ancho=None, alto=None):
        """Fragmentos del área: selectores arriba, una fila por articulación (o eje) y,
        pegados abajo, el estado, su explicación y el pie de teclas. Con `alto` las filas
        se achican si no caben y el estado baja hasta el fondo."""
        ancho = ancho or self._ancho_terminal()
        margen = 3 if ancho >= 90 else 2
        w = max(30, ancho - 2 * margen)
        arriba = [[]] + self._selectores(w) + [[]]
        abajo = self._estado(w) + [[], [("class:jog-separador", "─" * w)]] + self._pie(w)
        libre = None if alto is None else alto - len(arriba) - len(abajo) - 1
        filas = self._filas_articular(w, libre) if self.articular else self._filas_mundo(w, libre)
        lineas = arriba + filas
        hueco = 1 if alto is None else max(1, alto - len(lineas) - len(abajo))
        lineas += [[]] * hueco + abajo
        p = []
        for i, linea in enumerate(lineas):
            if i:
                p.append(("", "\n"))
            if linea:
                p += [("", " " * margen)] + linea
        return p

    def _selectores(self, w):
        """Tab [Articular|Mundo]   M [Continuo|Pasos]   +/- Velocidad 10 20 [35] … %."""
        def selector(tecla, opciones, elegida):
            r = [("class:jog-selector", f"{tecla} ")]
            for o in opciones:
                r.append(("class:jog-opcion-elegida" if o == elegida else "class:jog-chip", f" {o} "))
            return r

        grupos = []
        if hasattr(self.backend, "mover_relativo") and hasattr(self.backend, "mover_articulacion"):
            grupos.append(selector("Tab", ("Articular", "Mundo"), "Articular" if self.articular else "Mundo"))
        else:
            grupos.append([("class:jog-opcion-elegida", " Articular " if self.articular else " Mundo ")])
        if self.continuo_posible:
            grupos.append(selector("M", ("Continuo", "Pasos"), "Continuo" if self.continuo else "Pasos"))
        else:
            grupos.append([("class:jog-opcion-elegida", " Pasos ")])

        nivel = [("class:jog-selector", "+/- "),
                 ("class:jog-opcion", "Velocidad " if self.continuo else "Paso ")]
        for v in self.niveles:
            nivel.append(("class:jog-nivel-elegido" if v == self.valor_nivel else "class:jog-opcion", f" {v} "))
        if self.continuo:
            nivel.append(("class:jog-opcion", " %"))
            monitor = getattr(self.backend, "velocidad", None)
            if isinstance(monitor, (int, float)) and monitor > 0:
                nivel.append(("class:jog-opcion", f"   ≈ {self.valor_nivel * monitor / 100:g} % real"))
        elif self.articular:
            nivel.append(("class:jog-opcion", " °"))
        else:
            nivel.append(("class:jog-opcion", f" mm  (giro {GIRO_POR_PASO[self.valor_nivel]}°)"))
        grupos.append(nivel)

        # En una línea si cabe; si no, lo que sobra baja a la siguiente
        lineas, actual = [], []
        for g in grupos:
            if actual and _largo(actual) + 4 + _largo(g) > w:
                lineas.append(actual)
                actual = []
            actual = actual + ([("", "    ")] if actual else []) + g
        return lineas + [actual]

    def _filas_articular(self, w, libre=None):
        """Una fila alta por articulación:

            ▎ ┌───┐
            ▎ │ 1 │  J1          -44.41°   -140° ├────┃───┤ +140°   ▲ ↑  ▼ ↓
            ▎ └───┘  hombro

        con una línea en blanco entre filas. Si no hay alto, sin separación y, si
        tampoco alcanza, en dos líneas con el número sobre fondo."""
        juntas = getattr(self.backend, "juntas", None) or ()
        arts = self._articulaciones()
        n = self.n_juntas
        if libre is None or libre >= 4 * n - 1:
            alto_fila, sep = 3, 1
        elif libre >= 3 * n:
            alto_fila, sep = 3, 0
        else:
            alto_fila, sep = 2, 0
        nombres = [arts[i].nombre if i < len(arts) else f"J{i + 1}" for i in range(n)]
        descs = [_corta(a.descripcion) for a in arts]
        col_nombre = min(12, max([len(x) for x in nombres + descs] + [4]))
        valores = [_fmt_valor(juntas[i - 1], arts[i - 1].unidad if i <= len(arts) else "°")
                   if i <= len(juntas) else "?" for i in range(1, n + 1)]
        col_valor = max([len(v) for v in valores] + [9])
        caja = 5 if alto_fila == 3 else 3
        fijo = 2 + caja + 2 + col_nombre + 2 + col_valor + 3 + 3 + len(FLECHAS) + 1
        regla = min(w - fijo, 80)
        # Las etiquetas de los límites con el mismo ancho, para que las reglas queden alineadas
        lims = [(_fmt_limite(a.minimo, a.unidad), _fmt_limite(a.maximo, a.unidad)) for a in arts
                if getattr(a, "minimo", None) is not None and getattr(a, "maximo", None) is not None]
        anchos = (max((len(m) for m, _ in lims), default=0), max((len(m) for _, m in lims), default=0))

        p = []
        for i in range(1, n + 1):
            a = arts[i - 1] if i <= len(arts) else None
            es = i == self.junta
            f = "class:jog-fila " if es else ""
            unidad = a.unidad if a else "°"
            acento = [(f + "class:jog-acento", ACENTO if es else " "), (f, " ")]
            borde = f + ("class:jog-caja-elegida" if es else "class:jog-caja")
            numero = f + ("class:jog-numero-elegido" if es else "class:jog-numero")
            v = juntas[i - 1] if i <= len(juntas) else None
            centro = [(f, "  "), (f + "class:jog-nombre", nombres[i - 1][:col_nombre].ljust(col_nombre)),
                      (f, "  "),
                      (f + ("class:jog-valor-elegido" if es else "class:jog-valor"),
                       valores[i - 1].rjust(col_valor)),
                      (f, "   ")]
            centro += _regla(getattr(a, "minimo", None), getattr(a, "maximo", None), v, unidad,
                             max(0, regla), f, es, anchos)
            centro += [(f, "   "), (f + "class:jog-estado", FLECHAS if es else "")]
            desc = [(f, "  "), (f + "class:jog-eje", _corta(a.descripcion if a else "")[:col_nombre])]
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

    def _filas_mundo(self, w, libre=None):
        pose = getattr(self.backend, "pose", None) or ()
        if not pose:
            return [[("class:jog-eje", "(posición desconocida)")]]
        teclas = {"X": "← →", "Y": "↑ ↓", "Z": "PgUp PgDn", "roll": ", ."}
        ejes = {"X": "dx", "Y": "dy", "Z": "dz", "roll": "droll"}
        tecla = self.tecla
        moviendo = tecla[0] if self.moviendo and tecla else None
        sep = libre is None or libre >= 2 * len(pose) - 1
        p = []
        for k, (e, v) in enumerate(zip(("X", "Y", "Z", "yaw", "pitch", "roll"), pose)):
            es = moviendo is not None and ejes.get(e) == moviendo
            f = "class:jog-fila " if es else ""
            unidad = "mm" if e in ("X", "Y", "Z") else "°"
            fila = [(f + "class:jog-acento", ACENTO if es else " "), (f, "  "),
                    (f + "class:jog-nombre", f"{e:<6}"),
                    (f + ("class:jog-valor-elegido" if es else "class:jog-valor"), f"{_fmt_valor(v, unidad):>12}"),
                    (f, "   ")]
            if e in teclas:
                fila += [(f + ("class:jog-estado" if es else "class:jog-tecla"), teclas[e]),
                         (f + "class:jog-eje", "  giro" if e == "roll" else "")]
            if k and sep:
                p.append([])
            p.append(_rellenar(fila, w, f))
        return p

    def _estado(self, w):
        """La línea de estado (ámbar mientras se mueve), el aviso y la explicación."""
        apretada = self.tecla
        if self.moviendo:
            if self.continuo and apretada:
                eje, signo = apretada
                tecla = ("↑" if signo > 0 else "↓") if eje.startswith("j") else _flecha(eje, signo)
                texto = (f"{'▲' if signo > 0 else '▼'} {nombre_eje(eje)} {'+' if signo > 0 else '−'}"
                         f"  moviendo mientras mantengas {tecla}")
            else:
                texto = "moviendo…"
            p = [[("class:jog-moviendo", texto[:w])]]
        else:
            estilo = f"class:jog-{self.mensaje[0]}" if self.mensaje[0] else "class:jog-texto"
            p = [[(estilo, self.mensaje[1][:w])]]
        if self.aviso:
            p.append([("class:jog-error", self.aviso[:w])])
        if self.continuo:
            p.append([("class:jog-ayuda", "Suelta la tecla y el robot se detiene. Espacio para en seco."[:w])])
        else:
            p.append([("class:jog-ayuda", "Cada pulsación es un paso corto. Espacio lo detiene."[:w])])
        return p

    def _pie(self, w):
        if self.articular:
            ayuda = [(f"1-{self.n_juntas}", "articulación"), ("↑ ↓", "mover"), ("← →", "otra articulación")]
        else:
            ayuda = [("← →", "X"), ("↑ ↓", "Y"), ("PgUp PgDn", "Z"), (", .", "giro")]
        ayuda += [("+ -", "velocidad" if self.continuo else "paso"), ("Espacio", "parar")]
        if self.continuo_posible:
            ayuda.append(("M", "pasos" if self.continuo else "continuo"))
        if hasattr(self.backend, "mover_relativo") and hasattr(self.backend, "mover_articulacion"):
            ayuda.append(("Tab", "mundo" if self.articular else "articular"))
        ayuda.append(("Esc", "volver a la consola"))
        lineas, actual = [], []
        for tecla, que in ayuda:
            par = [("class:jog-tecla", tecla), ("class:jog-ayuda-pie", f" {que}")]
            if actual and _largo(actual) + 3 + _largo(par) > w:
                lineas.append(actual)
                actual = []
            actual = actual + ([("", "   ")] if actual else []) + par
        return lineas + [actual]

    # -- teclas ---------------------------------------------------------------
    def _teclas(self):
        kb = KeyBindings()

        for tecla, (eje, signo) in TECLAS_MUNDO.items():
            @kb.add(tecla)
            def _tecla(event, tecla=tecla, eje=eje, signo=signo):
                if not self.articular:
                    self.pulsar(eje, signo)
                elif tecla in ("up", "pageup"):
                    self.pulsar(f"j{self.junta}", 1)
                elif tecla in ("down", "pagedown"):
                    self.pulsar(f"j{self.junta}", -1)
                elif tecla in ("right", "left"):
                    self.elegir_junta(self.junta + (1 if tecla == "right" else -1))

        for n in range(1, 10):
            @kb.add(str(n))
            def _numero(event, n=n):
                if self.articular:
                    self.elegir_junta(n)

        @kb.add("+")
        @kb.add("=")
        def _mas(event):
            self.cambiar_nivel(1)

        @kb.add("-")
        def _menos(event):
            self.cambiar_nivel(-1)

        @kb.add(" ")
        def _parar(event):
            self.soltar()

        @kb.add("m")
        def _modo(event):
            if self.continuo_posible:
                self.soltar()
                self.continuo = not self.continuo
                self.i_nivel = 0
                if self.continuo:
                    self.aviso = ""             # reintenta: la próxima tecla vuelve a probar
                self.mensaje = ("", "Continuo: mantén la tecla para mover." if self.continuo
                                else "Pasos: cada pulsación es un movimiento corto.")

        @kb.add("tab")
        def _sistema(event):
            if hasattr(self.backend, "mover_relativo") and hasattr(self.backend, "mover_articulacion"):
                self.soltar()
                self.articular = not self.articular
                self.i_nivel = 0
                self._saludo()

        @kb.add("escape", eager=True)
        @kb.add("q")
        @kb.add("c-c")
        @kb.add("c-d")
        def _salir(event):
            self.soltar()
            self._terminar(self.movimientos)

        return kb

    def elegir_junta(self, n):
        if 1 <= n <= self.n_juntas:
            self.soltar()
            self.junta = n
            self.mensaje = ("", f"Articulación J{n}: ↑/↓ para moverla.")

    def cambiar_nivel(self, delta):
        self.soltar()
        self.i_nivel = max(0, min(len(self.niveles) - 1, self.i_nivel + delta))
        self.mensaje = ("", self.nivel.capitalize())

    # -- modo continuo --------------------------------------------------------
    def pulsar(self, eje, signo, ahora=None):
        ahora = time.monotonic() if ahora is None else ahora
        if not self.continuo:
            self.mover(eje, signo)
            return
        with self._candado_tecla:
            if self.tecla == (eje, signo):
                self.limite = ahora + ESPERA_REPETICION      # sigue apretada
            else:
                self.tecla = (eje, signo)                    # tecla nueva (o cambio de dirección)
                self.limite = ahora + ESPERA_PRIMERA

    def soltar(self):
        with self._candado_tecla:
            self.tecla = None
            self.limite = 0.0

    def _leer_tecla(self):
        """(tecla, limite) leídos juntos: soltar() puede correr en otro hilo."""
        with self._candado_tecla:
            return self.tecla, self.limite

    def _olvidar_tecla(self, tecla):
        """Borra la tecla solo si sigue siendo `tecla` (no una apretada recién)."""
        with self._candado_tecla:
            if self.tecla == tecla:
                self.tecla = None
                self.limite = 0.0

    def tick(self, ahora=None):
        """Lo llama el hilo del jog cada INTERVALO: mueve o detiene según la tecla."""
        ahora = time.monotonic() if ahora is None else ahora
        with self._candado:
            tecla, limite = self._leer_tecla()
            if tecla and ahora <= limite:
                eje, signo = tecla
                try:
                    self.backend.jog_mover(eje, signo, self.valor_nivel)
                    self._en_jog = self._usado = self.moviendo = True
                except Exception as e:  # noqa: BLE001 - fuera de alcance, potencia, límite...
                    self.soltar()
                    self._detener()
                    self.mensaje = ("error", _primera_linea(e))
                    if not isinstance(e, ValueError):
                        self.aviso = f"El jog continuo se detuvo: {_motivo(e)}"
                    if not self._usado and self.continuo_posible and not isinstance(e, ValueError):
                        # El controlador no aceptó el jog continuo: se devuelve el robot
                        # a la tarea 0 y se sigue en pasos
                        try:
                            self.backend.jog_terminar()
                        except Exception:  # noqa: BLE001
                            pass
                        self.continuo = False
                        self.i_nivel = 0
                        self.aviso = f"Jog continuo no disponible: {_motivo(e)}"
                        self.mensaje = ("", "Sigo en modo pasos. M reintenta el continuo.")
            elif self._en_jog:
                self._olvidar_tecla(tecla)
                self._detener()
                self.movimientos += 1
                self.mensaje = ("ok", "Detenido.")
        self._refrescar()

    def _detener(self):
        self.moviendo = False
        if self._en_jog:
            self._en_jog = False
            try:
                self.backend.jog_detener()
            except Exception as e:  # noqa: BLE001
                self.mensaje = ("error", _primera_linea(e))

    def _bucle(self):
        while self._vivo.is_set():
            try:
                self.tick()
            except Exception as e:  # noqa: BLE001 - un fallo no debe matar el hilo
                self._fallo_inesperado(e)
            time.sleep(INTERVALO)

    def _fallo_inesperado(self, e):
        """Un error que tick() no esperaba: para el robot, lo muestra y el jog sigue
        respondiendo (si el hilo muriera, la franja quedaría en «Moviendo…»)."""
        _log.exception("Error inesperado en el hilo del jog")
        self.soltar()
        try:
            with self._candado:
                self._detener()
        except Exception:  # noqa: BLE001
            _log.exception("No se pudo detener el jog")
        self.moviendo = False
        self.mensaje = ("error", _primera_linea(e))
        self.aviso = f"El jog continuo se detuvo: {_motivo(e)}"
        try:
            self._refrescar()
        except Exception:  # noqa: BLE001
            pass

    # -- modo pasos -----------------------------------------------------------
    def mover(self, eje, signo):
        if self.moviendo and not self._en_jog:   # un paso en curso (el continuo se cierra abajo)
            return
        v = self.valor_nivel
        self.moviendo = True

        def trabajo():
            try:
                with self._candado:
                    self._cerrar_continuo()     # idle.jog tiene el robot: se lo devuelve a la consola
                    if eje.startswith("j"):
                        self.backend.mover_articulacion(int(eje[1:]), v * signo)
                        hecho = f"J{eje[1:]} {v * signo:+g}"
                    elif eje == "droll":
                        self.backend.mover_relativo(droll=GIRO_POR_PASO[v] * signo)
                        hecho = f"giro {GIRO_POR_PASO[v] * signo:+g}°"
                    else:
                        self.backend.mover_relativo(**{eje: v * signo})
                        hecho = f"{NOMBRE_EJE[eje]} {v * signo:+g} mm"
                self.movimientos += 1
                self.mensaje = ("ok", hecho)
            except Exception as e:  # noqa: BLE001 - fuera de alcance, potencia...
                self.mensaje = ("error", _primera_linea(e))
            finally:
                self.moviendo = False
                self._refrescar()

        if self.en_hilo:
            self._hilo_paso = threading.Thread(target=trabajo, daemon=True)
            self._hilo_paso.start()
        else:
            trabajo()

    # -- correr ---------------------------------------------------------------
    def correr(self) -> int:
        """Sin pantalla: abre el jog con su propia aplicación. Devuelve cuántos
        movimientos se hicieron."""
        self.al_abrir()
        try:
            self.app = Application(
                layout=Layout(self.contenedor(), focused_element=self.foco()),
                key_bindings=self.teclas(),
                style=ESTILO_JOG,
                erase_when_done=True,
                refresh_interval=0.2,
                input=self._input,
                output=self._output,
            )
            return self.app.run()
        finally:
            self.al_cerrar()

    def terminar(self):
        """Para el robot si quedó en jog y lo devuelve al control de programa."""
        with self._candado:
            self.soltar()
            self._cerrar_continuo()

    def _cerrar_continuo(self):
        """Si hubo jog continuo, lo termina (el robot vuelve a la consola). Con el candado."""
        self._detener()
        if self._usado:
            self._usado = False
            self.backend.jog_terminar()


def _largo(fragmentos) -> int:
    return sum(len(t) for _, t in fragmentos)


def _rellenar(fila, ancho, estilo):
    """Completa la fila hasta el ancho (con el fondo de la elegida) o la recorta."""
    falta = ancho - _largo(fila)
    if falta >= 0:
        return fila + ([(estilo, " " * falta)] if estilo else [])
    r = []
    for s, t in fila:
        if ancho <= 0:
            break
        r.append((s, t[:ancho]))
        ancho -= len(t)
    return r


def _corta(descripcion: str) -> str:
    """'Hombro (giro de la base)' -> 'hombro'."""
    d = (descripcion or "").split(" (")[0].strip()
    return d[:1].lower() + d[1:]


def _fmt_valor(v, unidad) -> str:
    return f"{v:.2f}°" if unidad == "°" else f"{v:.2f} {unidad}"


def _fmt_limite(x, unidad) -> str:
    return f"{'+' if x > 0 else ''}{x:g}" + ("°" if unidad == "°" else " mm")


def _regla(minimo, maximo, valor, unidad, ancho, estilo, elegida, anchos=(0, 0)) -> list:
    """-140° ├────┼──┃────┤ +140°, con la aguja en el valor; ocupa `ancho` columnas
    (en blanco si no hay límites o no cabe). anchos: de las etiquetas mínima y máxima."""
    mn = mx = ""
    if minimo is not None and maximo is not None and maximo > minimo:
        mn = _fmt_limite(minimo, unidad).rjust(anchos[0])
        mx = _fmt_limite(maximo, unidad).ljust(anchos[1])
    barra = ancho - len(mn) - len(mx) - 2
    if not mn or barra < 7:
        return [(estilo, " " * max(0, ancho))]
    r = ["├"] + ["─"] * (barra - 2) + ["┤"]
    if minimo < 0 < maximo:
        r[round((0 - minimo) / (maximo - minimo) * (barra - 1))] = "┼"
    p = [(estilo + "class:jog-limite", mn + " ")]
    if valor is None:
        p.append((estilo + "class:jog-regla", "".join(r)))
    else:
        k = min(barra - 1, max(0, round((valor - minimo) / (maximo - minimo) * (barra - 1))))
        p += [(estilo + "class:jog-regla", "".join(r[:k])),
              (estilo + ("class:jog-aguja-elegida" if elegida else "class:jog-aguja"), "┃"),
              (estilo + "class:jog-regla", "".join(r[k + 1:]))]
    return p + [(estilo + "class:jog-limite", " " + mx)]


def _flecha(eje, signo) -> str:
    for tecla, (e, s) in TECLAS_MUNDO.items():
        if (e, s) == (eje, signo):
            return {"right": "→", "left": "←", "up": "↑", "down": "↓",
                    "pageup": "PgUp", "pagedown": "PgDn"}.get(tecla, tecla)
    return ""


def _motivo(e) -> str:
    """El error completo en una línea, para diagnosticar."""
    return " ".join(str(e).split())[:300] or type(e).__name__


def _primera_linea(e) -> str:
    return (str(e).strip().splitlines() or [type(e).__name__])[0][:110]

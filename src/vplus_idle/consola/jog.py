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
"""

import threading
import time

from prompt_toolkit.application import Application
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import Layout, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.styles import Style

# Colores de la maqueta (docs de diseño): texto claro, apagado, tenue y ámbar para lo
# que se está moviendo o se eligió.
_TEXTO, _APAGADO, _TENUE, _REGLA = "#e3e1d6", "#9a9c94", "#6c6f69", "#4a4e55"
_AMBAR, _FONDO_ELEGIDA, _OSCURO, _BORDE = "#f2b300", "#262a2f", "#1c1f23", "#3a3f46"

ESTILO_JOG = Style.from_dict({
    "titulo": _TENUE,
    "texto": _TEXTO,
    "eje": _APAGADO,                       # descripción de la articulación, etiquetas
    "tenue": _TENUE,
    "valor": f"bold {_TEXTO}",
    "tecla": f"bold {_TEXTO}",             # pie: la tecla
    "ayuda": _APAGADO,                     # pie: qué hace; explicación
    "selector": _TENUE,                    # la tecla de cada selector (Tab, M, +/-)
    "opcion": _APAGADO,
    "opcion-elegida": f"bg:{_TEXTO} {_OSCURO} bold",
    "nivel-elegido": f"bg:{_AMBAR} {_OSCURO} bold",
    "caja": f"bg:{_BORDE} {_APAGADO} bold",       # el número de la articulación
    "caja-elegida": f"bg:{_AMBAR} {_OSCURO} bold",
    "fila": f"bg:{_FONDO_ELEGIDA}",               # fondo de la fila elegida
    "acento": f"{_AMBAR} bold",                   # la barrita a la izquierda de la elegida
    "elegida": f"{_AMBAR} bold",                  # nombre de la articulación elegida
    "valor-elegido": f"{_AMBAR} bold",
    "regla": _REGLA,
    "limite": _TENUE,
    "aguja": f"{_TEXTO} bold",
    "aguja-elegida": f"{_AMBAR} bold",
    "estado": f"{_AMBAR} bold",                   # ▲ ↑  ▼ ↓
    "separador": "#2c3036",
    "paso": f"{_AMBAR} bold",
    "ok": "#87ff87",
    "error": "#ff5f5f bold",
    "moviendo": f"{_AMBAR} bold",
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


def nombre_eje(eje):
    return f"J{eje[1:]}" if eje.startswith("j") else NOMBRE_EJE[eje]


class Jog:
    def __init__(self, backend, titulo="", real=False, en_hilo=True, input=None, output=None,
                 pantalla_completa=False):
        self.backend = backend
        self.titulo = titulo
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
        self._hilo_paso = None
        self._vivo = threading.Event()
        self.app = Application(
            layout=Layout(Window(FormattedTextControl(self._dibujar, show_cursor=False),
                                 dont_extend_height=True)),
            key_bindings=self._teclas(),
            style=ESTILO_JOG,
            full_screen=pantalla_completa,
            erase_when_done=True,
            refresh_interval=0.2,
            input=input,
            output=output,
        )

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
    def _ancho(self) -> int:
        """Columnas disponibles (una menos: escribir en la última hace saltar de línea)."""
        try:
            columnas = self.app.output.get_size().columns
        except Exception:  # noqa: BLE001 - sin terminal (pruebas)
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

    def _dibujar(self):
        ancho = self._ancho()
        p = []
        if self.titulo:
            p.append(("class:titulo", f"  {self.titulo[:ancho - 2]}\n"))
        p += self._selectores(ancho) + [("", "\n")]
        p += self._filas_articular(ancho) if self.articular else self._filas_mundo(ancho)
        p.append(("", "\n"))
        p += self._estado(ancho)
        p += [("", "\n"), ("class:separador", "─" * ancho), ("", "\n")]
        p += self._pie(ancho)
        return p

    def _selectores(self, ancho):
        """Tab [Articular|Mundo]   M [Continuo|Pasos]   +/- Velocidad 10 20 [35] … %."""
        def selector(tecla, opciones, elegida):
            r = [("class:selector", f"{tecla} ")]
            for o in opciones:
                r.append(("class:opcion-elegida" if o == elegida else "class:opcion", f" {o} "))
            return r

        grupos = []
        if hasattr(self.backend, "mover_relativo") and hasattr(self.backend, "mover_articulacion"):
            grupos.append(selector("Tab", ("Articular", "Mundo"), "Articular" if self.articular else "Mundo"))
        else:
            grupos.append([("class:opcion-elegida", " Articular " if self.articular else " Mundo ")])
        if self.continuo_posible:
            grupos.append(selector("M", ("Continuo", "Pasos"), "Continuo" if self.continuo else "Pasos"))
        else:
            grupos.append([("class:opcion-elegida", " Pasos ")])

        nivel = [("class:selector", "+/- "), ("class:opcion", "Velocidad " if self.continuo else "Paso ")]
        for v in self.niveles:
            nivel.append(("class:nivel-elegido" if v == self.valor_nivel else "class:opcion", f" {v} "))
        if self.continuo:
            nivel.append(("class:opcion", " %"))
            monitor = getattr(self.backend, "velocidad", None)
            if isinstance(monitor, (int, float)) and monitor > 0:
                nivel.append(("class:opcion", f"  ≈ {self.valor_nivel * monitor / 100:g} % real"))
        elif self.articular:
            nivel.append(("class:opcion", " °"))
        else:
            nivel.append(("class:opcion", f" mm  (giro {GIRO_POR_PASO[self.valor_nivel]}°)"))
        grupos.append(nivel)

        # En una línea si cabe; si no, el nivel baja a la siguiente
        lineas, actual = [], []
        for g in grupos:
            largo = _largo(actual) + (3 if actual else 0) + _largo(g)
            if actual and 2 + largo > ancho:
                lineas.append(actual)
                actual = []
            actual = actual + ([("", "   ")] if actual else []) + g
        lineas.append(actual)
        p = []
        for linea in lineas:
            p += [("", "  ")] + linea + [("", "\n")]
        return p

    def _filas_articular(self, ancho):
        juntas = getattr(self.backend, "juntas", None) or ()
        arts = self._articulaciones()
        # Columnas fijas: acento, caja, nombre, descripción, valor y ▲ ↑  ▼ ↓; la regla, el resto
        largo_desc = max((len(_corta(a.descripcion)) for a in arts), default=0)
        desc = min(largo_desc, 15 if ancho >= 78 else 8)
        resto = ancho - (1 + 1 + 3 + 2 + 3 + (desc + 1 if desc else 0) + 11 + 2 + 10)
        # Las etiquetas de los límites con el mismo ancho, para que las reglas queden alineadas
        lims = [(_fmt_limite(a.minimo, a.unidad), _fmt_limite(a.maximo, a.unidad)) for a in arts
                if getattr(a, "minimo", None) is not None and getattr(a, "maximo", None) is not None]
        anchos = (max((len(m) for m, _ in lims), default=0), max((len(m) for _, m in lims), default=0))
        p = []
        for i in range(1, self.n_juntas + 1):
            a = arts[i - 1] if i <= len(arts) else None
            es = i == self.junta
            unidad = a.unidad if a else "°"
            f = "class:fila " if es else ""
            fila = [(f + "class:acento", "▌" if es else " "), (f, " "),
                    (f + ("class:caja-elegida" if es else "class:caja"), f" {i} "), (f, "  "),
                    (f + ("class:elegida" if es else "class:valor"), f"{(a.nombre if a else f'J{i}'):<3}")]
            if desc:
                fila.append((f + "class:eje", " " + _corta(a.descripcion if a else "")[:desc].ljust(desc)))
            valor = _fmt_valor(juntas[i - 1], unidad) if i <= len(juntas) else "?"
            fila.append((f + ("class:valor-elegido" if es else "class:valor"), f"{valor:>11}"))
            fila.append((f, "  "))
            minimo, maximo = getattr(a, "minimo", None), getattr(a, "maximo", None)
            v = juntas[i - 1] if i <= len(juntas) else None
            fila += _regla(minimo, maximo, v, unidad, min(resto, 90), f, es, anchos)
            if es:
                fila.append((f + "class:estado", "  ▲ ↑  ▼ ↓"))
            p += _rellenar(fila, ancho, f) + [("", "\n")]
        return p

    def _filas_mundo(self, ancho):
        pose = getattr(self.backend, "pose", None) or ()
        if not pose:
            return [("class:eje", "  (posición desconocida)\n")]
        teclas = {"X": "← →", "Y": "↑ ↓", "Z": "PgUp PgDn", "roll": ", ."}
        ejes = {"X": "dx", "Y": "dy", "Z": "dz", "roll": "droll"}
        moviendo = self.tecla[0] if self.moviendo and self.tecla else None
        p = []
        for e, v in zip(("X", "Y", "Z", "yaw", "pitch", "roll"), pose):
            es = moviendo is not None and ejes.get(e) == moviendo
            f = "class:fila " if es else ""
            unidad = "mm" if e in ("X", "Y", "Z") else "°"
            nombre = "giro" if e == "roll" else ""
            fila = [(f + "class:acento", "▌" if es else " "), (f, " "),
                    (f + ("class:elegida" if es else "class:valor"), f"{e:<6}"),
                    (f + ("class:valor-elegido" if es else "class:valor"), f"{_fmt_valor(v, unidad):>12}"),
                    (f, "   ")]
            if e in teclas:
                fila += [(f + ("class:estado" if es else "class:tecla"), teclas[e]),
                         (f + "class:eje", f"  {nombre}" if nombre else "")]
            p += _rellenar(fila, ancho, f) + [("", "\n")]
        return p

    def _estado(self, ancho):
        if self.moviendo:
            if self.continuo and self.tecla:
                eje, signo = self.tecla
                tecla = ("↑" if signo > 0 else "↓") if eje.startswith("j") else _flecha(eje, signo)
                texto = (f"{'▲' if signo > 0 else '▼'} {nombre_eje(eje)} {'+' if signo > 0 else '−'}"
                         f"  moviendo mientras mantengas {tecla}")
            else:
                texto = "moviendo…"
            p = [("class:moviendo", f"  {texto}"[:ancho])]
        else:
            estilo = f"class:{self.mensaje[0]}" if self.mensaje[0] else "class:texto"
            p = [(estilo, f"  {self.mensaje[1]}"[:ancho])]
        p.append(("", "\n"))
        if self.aviso:
            p += [("class:error", f"  {self.aviso}"), ("", "\n")]
        if self.continuo:
            p.append(("class:ayuda", "  Suelta la tecla y el robot se detiene. Espacio para en seco."[:ancho]))
        else:
            p.append(("class:ayuda", "  Cada pulsación es un paso corto. Espacio lo detiene."[:ancho]))
        p.append(("", "\n"))
        return p

    def _pie(self, ancho):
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
        p, col = [("", "  ")], 2
        for tecla, que in ayuda:
            largo = len(tecla) + 1 + len(que)
            if col > 2 and col + 3 + largo > ancho:
                p += [("", "\n  ")]
                col = 2
            elif col > 2:
                p.append(("", "   "))
                col += 3
            p += [("class:tecla", tecla), ("class:ayuda", f" {que}")]
            col += largo
        return p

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
            event.app.exit(result=self.movimientos)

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
        if self.tecla == (eje, signo):
            self.limite = ahora + ESPERA_REPETICION      # sigue apretada
        else:
            self.tecla = (eje, signo)                    # tecla nueva (o cambio de dirección)
            self.limite = ahora + ESPERA_PRIMERA

    def soltar(self):
        self.tecla = None
        self.limite = 0.0

    def tick(self, ahora=None):
        """Lo llama el hilo del jog cada INTERVALO: mueve o detiene según la tecla."""
        ahora = time.monotonic() if ahora is None else ahora
        with self._candado:
            if self.tecla and ahora <= self.limite:
                eje, signo = self.tecla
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
                self.tecla = None
                self._detener()
                self.movimientos += 1
                self.mensaje = ("ok", "Detenido.")
        if self.app.is_running:
            self.app.invalidate()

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
            self.tick()
            time.sleep(INTERVALO)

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
                if self.app.is_running:
                    self.app.invalidate()

        if self.en_hilo:
            self._hilo_paso = threading.Thread(target=trabajo, daemon=True)
            self._hilo_paso.start()
        else:
            trabajo()

    # -- correr ---------------------------------------------------------------
    def correr(self) -> int:
        """Abre el panel. Devuelve cuántos movimientos se hicieron."""
        hilo = None
        if self.en_hilo and self.continuo_posible:
            self._vivo.set()
            hilo = threading.Thread(target=self._bucle, daemon=True)
            hilo.start()
        try:
            return self.app.run()
        finally:
            self._vivo.clear()
            if hilo:
                hilo.join()
            if self._hilo_paso:
                self._hilo_paso.join()
            self.terminar()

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
    p = [(estilo + "class:limite", mn + " ")]
    if valor is None:
        p.append((estilo + "class:regla", "".join(r)))
    else:
        k = min(barra - 1, max(0, round((valor - minimo) / (maximo - minimo) * (barra - 1))))
        p += [(estilo + "class:regla", "".join(r[:k])),
              (estilo + ("class:aguja-elegida" if elegida else "class:aguja"), "┃"),
              (estilo + "class:regla", "".join(r[k + 1:]))]
    return p + [(estilo + "class:limite", " " + mx)]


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

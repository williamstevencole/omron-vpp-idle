"""Modo jog: mover el robot con el teclado, en pasos, viendo la posición en vivo.

    ←/→  X−/X+      ↑/↓  Y+/Y−      PgUp/PgDn (o W/S)  Z+/Z−
    ,/.  girar (roll)    1/2/3  tamaño del paso    Esc/Q  salir

Cada tecla manda un movimiento recto corto al backend (mover_relativo) en un hilo,
así el panel sigue respondiendo. Mientras se mueve, las teclas de movimiento se
ignoran: dejar una flecha apretada no acumula movimientos.
"""

import threading
from dataclasses import dataclass

from prompt_toolkit.application import Application
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import Layout, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.styles import Style

ESTILO_JOG = Style.from_dict({
    "titulo": "bold #5fd7ff",
    "eje": "#6c7086",
    "valor": "bold",
    "paso": "bold #ffd75f",
    "ok": "#87ff87",
    "error": "#ff5f5f bold",
    "moviendo": "#ffd75f",
    "ayuda": "#6c7086",
    "tecla": "bold #c8c8c8",
})


@dataclass
class Paso:
    mm: float
    grados: float

    def __str__(self):
        return f"{self.mm:g} mm / {self.grados:g}°"


PASOS = [Paso(1, 1), Paso(10, 5), Paso(50, 15)]
PASOS_REAL = PASOS[:2]   # con el robot real no se ofrece el paso de 50 mm

# tecla -> (eje, signo) ; eje: dx dy dz droll
TECLAS = {
    "right": ("dx", 1), "left": ("dx", -1),
    "up": ("dy", 1), "down": ("dy", -1),
    "pageup": ("dz", 1), "pagedown": ("dz", -1), "w": ("dz", 1), "s": ("dz", -1),
    ".": ("droll", 1), ",": ("droll", -1),
}
NOMBRE_EJE = {"dx": "X", "dy": "Y", "dz": "Z", "droll": "giro"}


class Jog:
    def __init__(self, backend, titulo="", real=False, en_hilo=True, input=None, output=None):
        self.backend = backend
        self.titulo = titulo
        self.pasos = PASOS_REAL if real else PASOS
        self.i_paso = 0
        self.en_hilo = en_hilo
        self.pose = tuple(getattr(backend, "pose", None) or ())
        self.moviendo = False
        self.mensaje = ("", "Elige el paso con 1/2/3 y muévete con las flechas.")
        self.movimientos = 0
        self._hilo = None
        self.app = Application(
            layout=Layout(Window(FormattedTextControl(self._dibujar, show_cursor=False),
                                 dont_extend_height=True)),
            key_bindings=self._teclas(),
            style=ESTILO_JOG,
            full_screen=False,
            erase_when_done=True,
            refresh_interval=0.3,
            input=input,
            output=output,
        )

    @property
    def paso(self) -> Paso:
        return self.pasos[self.i_paso]

    # -- dibujo ---------------------------------------------------------------
    def _dibujar(self):
        p = [("class:titulo", " JOG cartesiano"), ("class:eje", f"  {self.titulo}\n" if self.titulo else "\n")]
        etiquetas = ("X", "Y", "Z", "yaw", "pitch", "roll")
        if self.pose:
            for e, v in zip(etiquetas, self.pose):
                p += [("class:eje", f"  {e} "), ("class:valor", f"{v:9.3f}")]
        else:
            p.append(("class:eje", "  (posición desconocida)"))
        p += [("", "\n"), ("class:eje", "  paso "), ("class:paso", str(self.paso)), ("", "   ")]
        if self.moviendo:
            p.append(("class:moviendo", "moviendo…"))
        else:
            p.append((f"class:{self.mensaje[0]}" if self.mensaje[0] else "class:ayuda", self.mensaje[1]))
        p.append(("", "\n"))
        ayuda = [("←/→", "X"), ("↑/↓", "Y"), ("PgUp/PgDn", "Z"), (",/.", "giro"),
                 ("/".join(str(n + 1) for n in range(len(self.pasos))), "paso"), ("Esc", "salir")]
        for tecla, que in ayuda:
            p += [("class:tecla", f"  {tecla}"), ("class:ayuda", f" {que}")]
        return p

    # -- teclas ---------------------------------------------------------------
    def _teclas(self):
        kb = KeyBindings()

        for tecla, (eje, signo) in TECLAS.items():
            @kb.add(tecla)
            def _mover(event, eje=eje, signo=signo):
                self.mover(eje, signo)

        for n in range(len(self.pasos)):
            @kb.add(str(n + 1))
            def _paso(event, n=n):
                self.i_paso = n
                self.mensaje = ("", f"Paso: {self.paso}")

        @kb.add("escape", eager=True)
        @kb.add("q")
        @kb.add("c-c")
        @kb.add("c-d")
        def _salir(event):
            if self._hilo:
                self._hilo.join()     # no salir con un movimiento a medias
            event.app.exit(result=self.movimientos)

        return kb

    # -- movimiento -----------------------------------------------------------
    def mover(self, eje, signo):
        if self.moviendo:
            return
        delta = (self.paso.grados if eje == "droll" else self.paso.mm) * signo
        self.moviendo = True

        def trabajo():
            try:
                self.pose = tuple(self.backend.mover_relativo(**{eje: delta}))
                self.movimientos += 1
                unidad = "°" if eje == "droll" else " mm"
                self.mensaje = ("ok", f"{NOMBRE_EJE[eje]} {delta:+g}{unidad}")
            except Exception as e:  # noqa: BLE001 - fuera de alcance, potencia...
                self.mensaje = ("error", str(e).strip().splitlines()[0][:90])
            finally:
                self.moviendo = False
                if self.app.is_running:
                    self.app.invalidate()

        if self.en_hilo:
            self._hilo = threading.Thread(target=trabajo, daemon=True)
            self._hilo.start()
        else:
            trabajo()

    def correr(self) -> int:
        """Abre el panel. Devuelve cuántos movimientos se hicieron."""
        return self.app.run()

"""Cubo: la mascota del IDLE. Un robot cubo hecho con bloques Unicode.

El dibujo se arma por piezas (antena, cabeza, pantalla, ojos, brazos,
piernas y pinza), cada una con su color. Así se puede animar cambiando
una sola pieza por cuadro.

- Los ojos y la marca (?, !, z) dependen del ánimo.
- La luz de la antena depende de la conexión: SIM, emulador de ACE, REAL o sin conexión.
- Los brazos pueden estar abajo, arriba o saludando.
- La pinza (opcional) se dibuja abierta o cerrada.
"""

from rich.text import Text

from .sprites import (
    ANCHO_PINZA, ANIMOS, BRAZOS, CUERPO, FILAS_CARA, FILAS_GRANDE, LED_APAGADO,
    LED_CONEXION, OJOS, PANTALLA, PINZA, SOMBRA, Animo,
)


class Cubo:
    def __init__(self):
        self.animo = "normal"
        self.conexion = "sim"

    def poner(self, animo: str):
        if animo in ANIMOS:
            self.animo = animo

    @property
    def _a(self) -> Animo:
        return ANIMOS[self.animo]

    @property
    def led(self) -> str:
        return LED_CONEXION.get(self.conexion, LED_CONEXION["nada"])

    # -- dibujo ---------------------------------------------------------------
    def dibujo(self, *, cara=False, brazos=None, ojos=None, led_encendido=True, pinza=None,
               animo=None, color=None) -> Text:
        """Arma el dibujo.

        cara:  solo la pantalla (4 filas) en vez del cuerpo entero (9 filas).
        brazos / ojos:  reemplazan los del ánimo (para animar).
        pinza:  None, "abierta" o "cerrada".
        animo:  dibuja ese ánimo sin cambiar el de Cubo (la franja de la pantalla).
        color:  color de los ojos y la marca, en vez del del ánimo.
        """
        a = ANIMOS.get(animo, self._a) if animo else self._a
        color = color or a.color
        ojo = OJOS[ojos or a.ojos][0]
        brazo_izq, brazo_der = BRAZOS[brazos or a.brazos]
        color_led = self.led if led_encendido else LED_APAGADO
        en_pantalla = f"on {PANTALLA}"
        estilo_ojo = f"bold {color} {en_pantalla}"

        cuerpo = {
            0: [("       ", ""), ("●", f"bold {color_led}"), (" ", ""), (a.marca, f"bold {color}"), ("     ", "")],
            1: [("       ", ""), ("┃", SOMBRA), ("       ", "")],
            2: [("▗▄▄▄▄▄▄█▄▄▄▄▄▄▖", CUERPO)],
            3: [("▐█", CUERPO), ("▀" * 11, f"{CUERPO} {en_pantalla}"), ("█▌", CUERPO)],
            4: [("▐█", CUERPO), (" ", en_pantalla), (ojo[0], estilo_ojo), ("   ", en_pantalla),
                (ojo[0], estilo_ojo), (" ", en_pantalla), ("█▌", CUERPO)],
            5: [("▐█", CUERPO), (" ", en_pantalla), (ojo[1], estilo_ojo), ("   ", en_pantalla),
                (ojo[1], estilo_ojo), (" ", en_pantalla), ("█▌", CUERPO)],
            6: [("▐█", CUERPO), ("▄" * 11, f"{CUERPO} {en_pantalla}"), ("█▌", CUERPO)],
            7: [("▝▜███████████▛▘", CUERPO)],
            8: [("   ▜█▛   ▜█▛   ", SOMBRA)],
        }

        salida = Text()
        filas = FILAS_CARA if cara else FILAS_GRANDE
        for n, fila in enumerate(filas):
            izq = brazo_izq.get(fila, ("  ", ""))[0]
            if pinza:
                der = PINZA[pinza].get(fila, " " * (ANCHO_PINZA + 2))
                der = der.ljust(ANCHO_PINZA + 2)
            else:
                der = brazo_der.get(fila, ("", "  "))[1]
            salida.append(izq, style=CUERPO)
            for texto, estilo in cuerpo[fila]:
                salida.append(texto, style=estilo)
            salida.append(der, style=SOMBRA if pinza else CUERPO)
            if n < len(filas) - 1:
                salida.append("\n")
        return salida

    def mini(self, parpadeo=False) -> str:
        """Carita de una línea para la barra de estado (HTML de prompt_toolkit)."""
        a = self._a
        o = OJOS["cerrado" if parpadeo else a.ojos][1]
        return (
            f'<style fg="{self.led}">●</style>'
            f'<style fg="{CUERPO}">▐</style>'
            f'<style fg="{a.color}" bg="{PANTALLA}"> {o} {o} </style>'
            f'<style fg="{CUERPO}">▌</style>'
        )

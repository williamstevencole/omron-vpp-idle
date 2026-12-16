"""Sistema (articular o mundo), modo (continuo o pasos) y nivel del jog: qué velocidades
o pasos se ofrecen y lo que hacen las teclas que los cambian (Tab, M, +/-, 1-6)."""

from ...backends import Capacidad

# Niveles que se eligen con +/-; con el robot real no se ofrece el último.
VELOCIDADES = [10, 20, 35, 50, 75, 100]   # % de la velocidad del monitor (continuo).
# Con la aceleración de fábrica, más de 25 % forzaba al Viper: idle.jog la baja (ACCEL).
PASOS_ARTICULAR = [1, 5, 15]        # grados (mm si la articulación es lineal)
PASOS_MUNDO = [1, 10, 50]           # mm (grados para el giro: 1, 5, 15)
GIRO_POR_PASO = {1: 1, 10: 5, 50: 15}


class Niveles:
    """Parte de Jog (area.py), que tiene los atributos que se usan aquí."""

    # Lo que pone Jog.__init__ y se usa aquí
    backend: object
    real: bool
    articular: bool
    n_juntas: int
    junta: int
    i_nivel: int
    continuo: bool
    continuo_posible: bool
    aviso: str
    mensaje: tuple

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
    def giro_del_paso(self):
        """En mundo y pasos: grados que gira la herramienta en cada paso."""
        return GIRO_POR_PASO[self.valor_nivel]

    @property
    def nivel(self):
        v = self.valor_nivel
        if self.continuo:
            monitor = self.backend.velocidad
            if isinstance(monitor, (int, float)) and monitor > 0:
                return f"velocidad {v} % del monitor (≈{v * monitor / 100:g} % real)"
            return f"velocidad {v} %"
        if self.articular:
            return f"paso {v}° (mm si la articulación es lineal)"
        return f"paso {v} mm / {self.giro_del_paso}°"

    def dos_sistemas(self) -> bool:
        """Si el backend sabe mover en articulaciones y en mundo (Tab cambia entre ellos)."""
        return {Capacidad.JOG_ARTICULAR, Capacidad.JOG_MUNDO} <= self.backend.capacidades

    def _saludo(self):
        if self.articular:
            texto = "Elige la articulación con ↑/↓ o su número y muévela con ←/→."
        else:
            texto = "Muévete con las flechas y PgUp/PgDn."
        if self.continuo:
            texto += " Mantén la tecla; suéltala para parar."
        self.mensaje = ("", texto)

    # -- lo que hacen las teclas (teclas.py) ----------------------------------
    def elegir_junta(self, n):
        if 1 <= n <= self.n_juntas:
            self.soltar()
            self.junta = n
            self.mensaje = ("", f"Articulación J{n}: ←/→ para moverla.")

    def cambiar_nivel(self, delta):
        self.soltar()
        self.i_nivel = max(0, min(len(self.niveles) - 1, self.i_nivel + delta))
        self.mensaje = ("", self.nivel.capitalize())

    def cambiar_modo(self):
        """M: continuo ↔ pasos."""
        if self.continuo_posible:
            self.soltar()
            self.continuo = not self.continuo
            self.i_nivel = 0
            if self.continuo:
                self.aviso = ""             # reintenta: la próxima tecla vuelve a probar
            self.mensaje = ("", "Continuo: mantén la tecla para mover." if self.continuo
                            else "Pasos: cada pulsación es un movimiento corto.")

    def cambiar_sistema(self):
        """Tab: articular ↔ mundo."""
        if self.dos_sistemas():
            self.soltar()
            self.articular = not self.articular
            self.i_nivel = 0
            self._saludo()

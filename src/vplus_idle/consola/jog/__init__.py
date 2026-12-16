"""Modo jog: mover el robot con el teclado viendo la posición en vivo.

Dos sistemas (Tab cambia):
- articular (por defecto): se elige una articulación con ↑/↓ o con su número (1-6)
  y se mueve con ←/→. Es lo más simple en un brazo de 6 ejes (Viper): no hay que
  pensar en coordenadas ni se choca con los límites de la orientación.
- mundo: X, Y, Z y giro de la herramienta con las flechas y PgUp/PgDn.

Dos modos de movimiento (M cambia):
- continuo: mientras la tecla está apretada el robot se mueve; al soltarla para.
- pasos: cada pulsación es un movimiento corto y exacto (DRIVE en articular,
  MOVES en mundo).

+/- cambian la velocidad (continuo) o el tamaño del paso (pasos).

Dónde se ve: Jog es una vista de la pantalla (cumple vistas.Vista, idle.en_area): se
dibuja en el área izquierda, bajo la franja de Cubo, con el panel del robot a la
derecha. Sin pantalla (pruebas, tubería) idle.en_area llama correr(), que abre una
aplicación propia con el mismo contenedor.

- area.py:      Jog, la vista: arma las piezas de abajo y cumple el contrato Vista.
- niveles.py:   sistema, modo y nivel (velocidad o tamaño del paso) y cómo se cambian.
- errores.py:   cómo se muestra un error del robot (motivo, primera_linea).
- continuo.py:  el jog continuo: la tecla apretada, el hilo que llama a tick() y el candado.
- pasos.py:     el modo pasos: cada pulsación, un movimiento corto en otro hilo.
- teclas.py:    qué hace cada tecla y los nombres de los ejes.
- vista.py:     el dibujo del área (Lienzo, dibujar): selectores, estado y pie.
- filas.py:     las filas del dibujo: una por articulación o por eje de mundo.
"""

from .area import Jog

__all__ = ["Jog"]

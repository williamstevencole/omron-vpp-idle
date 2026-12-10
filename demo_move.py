"""Prueba: conecta al emulador de ACE y mueve el robot por unos puntos."""
from ace_robot import AceRobot

with AceRobot() as r:
    print("Posicion inicial:", r.where())
    print("Articulaciones: ", r.joints())

    puntos = [
        (300, 100, 200),
        (300, -100, 200),
        (250, 0, 150),
        (250, 0, 232.5),  # de vuelta a donde estaba
    ]
    for x, y, z in puntos:
        print(f"-> move a ({x}, {y}, {z}) ... ", end="", flush=True)
        print("llego a", r.move(x, y, z))

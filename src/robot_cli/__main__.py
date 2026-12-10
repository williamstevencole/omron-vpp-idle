"""CLI interactivo para mover un robot eV+ (emulador de ACE o robot real).

Ejemplos:
    python -m robot_cli                          # emulador de ACE (127.0.0.1, offset 2020)
    python -m robot_cli --real --ip 192.168.0.1  # robot real (offset 0, velocidad baja)

Dentro del CLI:
    guardar casa     -> guarda la posicion actual como "casa"
    casa             -> mueve el robot al punto "casa"
    lista            -> muestra los puntos guardados
    ayuda            -> todos los comandos
"""

import argparse
import sys

from omron_ace.robot import AceRobot, VPlusError

from robot_cli.comandos import ejecutar
from robot_cli.puntos import Puntos


def parse_args():
    p = argparse.ArgumentParser(description="CLI para mover un robot eV+ (ACE).")
    modo = p.add_mutually_exclusive_group()
    modo.add_argument("--sim", action="store_true", help="usar el emulador de ACE (por defecto)")
    modo.add_argument("--real", action="store_true", help="conectar a un robot real")
    p.add_argument("--ip", help="IP del controlador (default: 127.0.0.1 en sim; obligatoria con --real)")
    p.add_argument("--offset", type=int,
                   help="port offset (default: 2020 en sim, 0 en real; ver --portoffset de ACEEmulator.exe)")
    p.add_argument("--robot", type=int, default=1, help="numero de robot (default: 1)")
    p.add_argument("--velocidad", type=int,
                   help="velocidad inicial en %% (default: 50 en sim, 10 en real)")
    p.add_argument("--puntos", help="archivo JSON de puntos (default: points_sim.json / points_real.json)")
    a = p.parse_args()

    if a.real and not a.ip:
        p.error("--real necesita --ip con la IP del controlador")
    a.ip = a.ip or "127.0.0.1"
    a.offset = a.offset if a.offset is not None else (0 if a.real else 2020)
    a.velocidad = a.velocidad or (10 if a.real else 50)
    a.puntos = a.puntos or ("points_real.json" if a.real else "points_sim.json")
    return a


def main():
    a = parse_args()
    modo = "ROBOT REAL" if a.real else "emulador"
    print(f"Conectando a {modo} en {a.ip} (offset {a.offset}) ...")

    if a.real:
        print("ATENCION: el robot se va a mover fisicamente. Verifica el area de trabajo "
              "y ten el paro de emergencia a la mano.")
        if input("Escribe 'si' para continuar: ").strip().lower() != "si":
            return

    try:
        r = AceRobot(a.ip, a.offset, a.robot)
    except Exception as e:  # noqa: BLE001
        sys.exit(f"No pude conectar: {e}")

    with r:
        r.speed(a.velocidad)
        puntos = Puntos(a.puntos)
        print(f"Conectado. Velocidad {a.velocidad}%. Puntos en {a.puntos} ({len(puntos.data)}).")
        print("Escribe 'ayuda' para ver los comandos.\n")
        while True:
            try:
                linea = input("robot> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                if not ejecutar(r, puntos, linea):
                    break
            except VPlusError as e:
                print("Error V+:", e)
            except ValueError:
                print("Error: se esperaban numeros. Escribe 'ayuda'.")
            except TimeoutError as e:
                print("Error:", e)


if __name__ == "__main__":
    main()

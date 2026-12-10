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
import json
import shlex
import sys
from pathlib import Path

from omron_ace.robot import AceRobot, VPlusError

AYUDA = """\
Comandos:
  <nombre>                  ir al punto guardado con ese nombre
  ir <nombre>               lo mismo, explicito
  guardar <nombre>          guardar la posicion actual (sobrescribe si existe)
  borrar <nombre>           borrar un punto
  lista                     ver los puntos guardados
  donde                     posicion actual (cartesiana y articular)
  mover x y z [yaw p r]     mover a coordenadas absolutas (mm / grados)
  mover <nombre>            ir a un punto guardado
  rel dx dy dz              mover relativo a la posicion actual (mm)
  alcance x y z [yaw p r]   revisar si un punto es alcanzable, sin mover el robot
  velocidad <1-100>         velocidad del monitor en %
  v+ <comando>              mandar un comando de monitor V+ tal cual (ej: v+ status)
  ayuda                     esta ayuda
  salir                     terminar"""


class Puntos:
    """Puntos con nombre guardados en un archivo JSON."""

    def __init__(self, path):
        self.path = Path(path)
        self.data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}

    def guardar(self, nombre, world, joints):
        self.data[nombre] = {"world": list(world), "joints": list(joints)}
        self.path.write_text(json.dumps(self.data, indent=2), encoding="utf-8")

    def borrar(self, nombre):
        del self.data[nombre]
        self.path.write_text(json.dumps(self.data, indent=2), encoding="utf-8")


def fmt(vals):
    return "(" + ", ".join(f"{v:.1f}" for v in vals) + ")"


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


def ejecutar(r, puntos, linea):
    """Ejecuta una linea del CLI. Devuelve False para salir."""
    partes = shlex.split(linea)
    if not partes:
        return True
    cmd, args = partes[0].lower(), partes[1:]

    if cmd in ("salir", "exit", "quit", "q"):
        return False
    elif cmd in ("ayuda", "help", "?"):
        print(AYUDA)
    elif cmd == "donde":
        print("cartesiana:", fmt(r.where()))
        print("articular: ", fmt(r.joints()))
    elif cmd == "lista":
        if not puntos.data:
            print("(no hay puntos guardados; usa: guardar <nombre>)")
        for nombre, p in puntos.data.items():
            print(f"  {nombre:15s} {fmt(p['world'])}")
    elif cmd == "guardar":
        if len(args) != 1:
            print("uso: guardar <nombre>")
        else:
            puntos.guardar(args[0], r.where(), r.joints())
            print(f"guardado '{args[0]}' en {fmt(r.where())}")
    elif cmd == "borrar":
        if len(args) != 1 or args[0] not in puntos.data:
            print("uso: borrar <nombre existente>")
        else:
            puntos.borrar(args[0])
            print(f"borrado '{args[0]}'")
    elif cmd == "mover" and len(args) == 1:
        return ejecutar(r, puntos, f"ir {shlex.quote(args[0])}")
    elif cmd == "mover":
        if len(args) not in (3, 6):
            print("uso: mover x y z [yaw pitch roll]")
        else:
            print("llego a", fmt(r.move(*map(float, args))))
    elif cmd == "rel":
        if len(args) != 3:
            print("uso: rel dx dy dz")
        else:
            x, y, z, yaw, pitch, roll = r.where()
            dx, dy, dz = map(float, args)
            print("llego a", fmt(r.move(x + dx, y + dy, z + dz, yaw, pitch, roll)))
    elif cmd == "alcance":
        if len(args) not in (3, 6):
            print("uso: alcance x y z [yaw pitch roll]")
        else:
            motivos = r.in_range(*map(float, args))
            print("alcanzable" if not motivos else "NO alcanzable: " + "; ".join(motivos))
    elif cmd == "velocidad":
        if len(args) != 1 or not args[0].isdigit() or not 1 <= int(args[0]) <= 100:
            print("uso: velocidad <1-100>")
        else:
            r.speed(int(args[0]))
            print(f"velocidad {args[0]}%")
    elif cmd == "v+":
        print(r.command(linea.split(None, 1)[1]) if args else "uso: v+ <comando>")
    else:
        nombre = args[0] if cmd == "ir" and args else partes[0]
        if nombre not in puntos.data:
            print(f"no conozco '{nombre}'. Escribe 'ayuda' o 'lista'.")
        else:
            # Se mueve por articulaciones: reproduce exactamente la pose guardada
            # (incluida la configuracion del brazo, ej. lefty/righty en un SCARA).
            r.move_joints(*puntos.data[nombre]["joints"])
            print(f"en '{nombre}' {fmt(r.where())}")
    return True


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

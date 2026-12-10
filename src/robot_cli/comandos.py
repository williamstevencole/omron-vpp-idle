"""Comandos del CLI: cada linea que escribe el usuario."""

import shlex

from .puntos import fmt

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

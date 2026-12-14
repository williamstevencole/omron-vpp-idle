# 5. Uso del CLI (`robot_cli`)

CLI interactivo para mover el robot, guardar puntos con nombre y volver a ellos con solo escribir el nombre.

> Fue la primera herramienta del proyecto. La herramienta principal ahora es la [consola V+ IDLE](12-consola.md), que detecta el offset del emulador, maneja los programas del proyecto y tiene el modo real seguro. `robot_cli` se mantiene por sus puntos guardados en la PC, que la consola todavía no tiene.

## Arrancar

```bash
# Emulador de ACE (por defecto)
.venv/Scripts/python.exe -m robot_cli

# Robot real
.venv/Scripts/python.exe -m robot_cli --real --ip 192.168.0.10
```

(La IP es solo un ejemplo. Usa la de tu controlador.)

### Opciones

| Opción | Por defecto | Descripción |
|---|---|---|
| `--sim` | sí | Usar el emulador de ACE. |
| `--real` | | Usar un robot real. Requiere `--ip` y pide confirmación. |
| `--ip IP` | `127.0.0.1` en sim | IP del controlador. |
| `--offset N` | `2020` en sim, `0` en real | *Port offset*. Ver [emulador](03-emulador.md#el-port-offset). |
| `--velocidad N` | `50` en sim, `10` en real | Velocidad inicial del monitor, en %. |
| `--puntos ARCHIVO` | `points_sim.json` / `points_real.json` | Archivo de puntos guardados. |
| `--robot N` | `1` | Número de robot. Ver la limitación en [Robot real](04-robot-real.md#qué-puede-salir-distinto-que-en-el-emulador). |
| `-h`, `--help` | | Ayuda. |

## Comandos

| Comando | Qué hace |
|---|---|
| `<nombre>` | Va al punto guardado con ese nombre. |
| `ir <nombre>` / `mover <nombre>` | Lo mismo. |
| `guardar <nombre>` | Guarda la posición actual con ese nombre. Si ya existía, la sobrescribe. |
| `borrar <nombre>` | Borra un punto. |
| `lista` | Muestra los puntos guardados. |
| `donde` | Posición actual: cartesiana (x, y, z, yaw, pitch, roll) y articular (J1–J4). |
| `mover x y z [yaw pitch roll]` | Mueve a coordenadas absolutas, en mm y grados. Si no se da la orientación, se usa `0 180 180` (herramienta apuntando hacia abajo). |
| `rel dx dy dz` | Mueve relativo a la posición actual, en mm. |
| `alcance x y z [yaw pitch roll]` | Dice si un punto es alcanzable y por qué no, **sin mover** el robot. |
| `velocidad <1-100>` | Velocidad del monitor, en %. |
| `v+ <comando>` | Manda un comando de monitor V+ tal cual, por ejemplo `v+ status` o `v+ where`. |
| `ayuda` | Lista de comandos. |
| `salir` | Termina. También funcionan `Ctrl+C` y `Ctrl+D`/`Ctrl+Z`. |

Los nombres de los puntos distinguen mayúsculas: `P1` y `p1` son puntos distintos. Si un nombre tiene espacios, va entre comillas: `guardar "mesa 2"`.

## Ejemplo de sesión

```
robot> mover 250 0 150
llego a (250.0, 0.0, 150.0, 0.0, 180.0, 180.0)
robot> guardar casa
guardado 'casa' en (250.0, 0.0, 150.0, 0.0, 180.0, 180.0)
robot> alcance 300 100 120
alcanzable
robot> mover 300 100 120
llego a (300.0, 100.0, 120.0, 0.0, 180.0, 180.0)
robot> guardar mesa
guardado 'mesa' en (300.0, 100.0, 120.0, 0.0, 180.0, 180.0)
robot> casa
en 'casa' (250.0, 0.0, 150.0, 0.0, 180.0, 180.0)
robot> mesa
en 'mesa' (300.0, 100.0, 120.0, 0.0, 180.0, 180.0)
robot> mover 20 10 10
Error V+: 'move trans(20.0,10.0,10.0,0.0,180.0,180.0)' -> -1002 Position out of range Jt 2
robot> alcance 20 10 10
NO alcanzable: articulacion 2 en su limite; articulacion 3 en su limite
```

## Cómo funcionan los puntos guardados

Cada punto guarda **dos cosas**: la posición cartesiana (`world`) y los ángulos de las articulaciones (`joints`).

```json
{
  "casa": {
    "world": [250.0, 0.0, 150.0, 0.0, 180.0, 180.0],
    "joints": [-44.415, 88.831, 92.5, 44.415]
  }
}
```

Al ir a un punto, el robot se mueve a los **ángulos articulares** con `MOVE #PPOINT(...)`, no a las coordenadas. Hay una razón: en un SCARA, la misma posición X, Y, Z se puede alcanzar con el brazo en dos configuraciones (*lefty* y *righty*, como un brazo izquierdo o derecho). Con las articulaciones, el robot vuelve **exactamente** a la pose guardada. Las coordenadas `world` se guardan para mostrarlas en `lista` y como referencia.

Si editas el JSON a mano y cambias `world`, eso **no** cambia a dónde va el robot. Lo que manda son `joints`.

## Errores

Cuando V+ rechaza un movimiento, el CLI muestra el error y sigue funcionando:

```
Error V+: '<instrucción>' -> <código> <mensaje>
```

El significado de cada código está en [Códigos de error](08-errores.md). Los más comunes:

- `-610 Location out of range`: el punto está fuera del espacio de trabajo.
- `-1002 Position out of range Jt N`: la articulación N tendría que pasar su límite.

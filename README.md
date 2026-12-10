# robotics2-robot-manipulator-cli

Control de un robot manipulador Omron/Adept (controlador **eV+**) desde **Python**, tanto en el **emulador de Omron ACE** como en un **robot real**. Incluye un CLI interactivo para mover el robot, guardar puntos con nombre y volver a ellos escribiendo solo el nombre.

```
robot> mover 250 0 150
llego a (250.0, 0.0, 150.0, 0.0, 180.0, 180.0)
robot> guardar casa
robot> mover 300 100 120
robot> guardar mesa
robot> casa
en 'casa' (250.0, 0.0, 150.0, 0.0, 180.0, 180.0)
```

## Cómo funciona

```
Python ──pythonnet──> Ace.Communication.dll (ActiveVLink) ──red──> controlador eV+ (emulador o real)
```

Python carga con **pythonnet** la librería .NET que trae ACE y, con ella, manda comandos V+ al controlador (`do move ...`, `where`, ...). Los detalles están en [docs/01-como-funciona.md](docs/01-como-funciona.md).

## Requisitos

- Windows con **Omron ACE 4.8** instalado.
- Python 3 (probado con 3.15).

## Inicio rápido

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
```

Para usar el **emulador**, ACE debe estar abierto y online con un controlador emulado:

```bash
.venv/Scripts/python.exe robot_cli.py
```

Con un **robot real** se pide una confirmación antes de conectar y la velocidad arranca en 10 %:

```bash
.venv/Scripts/python.exe robot_cli.py --real --ip <IP_DEL_CONTROLADOR>
```

> En PowerShell usa `\` en lugar de `/`: `.\.venv\Scripts\python.exe robot_cli.py`.

Dentro del CLI, escribe `ayuda` para ver todos los comandos: `guardar`, `<nombre>`, `mover`, `rel`, `alcance`, `donde`, `lista`, `velocidad`, `v+`, ...

## Consola V+ IDLE

Consola interactiva para escribir V+ directamente, con colores, autocompletado, historial y una mascota (Cubo). Arranca en un **simulador** local; para trabajar con Omron, **ACE debe estar abierto con un proyecto en emulación online** (o un robot real en la red).

```powershell
.\.venv\Scripts\python.exe -m vplus_idle          # simulador
.\.venv\Scripts\python.exe -m vplus_idle --ace    # conecta al emulador de ACE al arrancar
```

Lo que empieza con `/` lo atiende la consola; todo lo demás es V+ y va al controlador:

```
V+ ❯ /ace                  # ¿ACE abierto? ¿proyecto en emulación online? ¿qué offset?
V+ ❯ /conectar             # conecta al emulador (detecta el port offset solo)
V+ ❯ WHERE                 # comando de monitor, tal cual
V+ ❯ MOVE TRANS(250,0,150,0,180,180)   # instrucción: se manda como DO y espera a que termine
V+ ❯ EXECUTE pick          # corre un programa del proyecto de ACE y espera a que termine
V+ ❯ /estado               # potencia, velocidad y posición
V+ ❯ /parar                # ABORT 0 (también Ctrl+C mientras algo corre)
```

`/ayuda` muestra todos los comandos: `/conectar real <IP>`, `/desconectar`, `/donde`, `/alcance`, `/velocidad`, `/potencia`, `/panico`, ... La barra inferior muestra la posición del robot en vivo.

Los programas (`.PROGRAM`) se crean en el proyecto de ACE (V+ Module) y se ejecutan desde la consola con `EXECUTE`. Cargarlos desde la consola al controlador todavía no está soportado (en el simulador sí).

## Uso desde Python

```python
from ace_robot import AceRobot

with AceRobot() as r:              # emulador; robot real: AceRobot("IP", port_offset=0)
    print(r.where())
    r.move(250, 0, 150)
    print(r.in_range(20, 10, 10))  # revisar un punto sin moverse
```

## Archivos

| Archivo | Descripción |
|---|---|
| [`ace_robot.py`](ace_robot.py) | Librería: clase `AceRobot`. |
| [`robot_cli.py`](robot_cli.py) | CLI interactivo con puntos guardados. |
| [`demo_move.py`](demo_move.py) | Demo mínima: mueve el robot por cuatro puntos. |
| [`vplus_idle/`](vplus_idle/) | Consola interactiva V+ (V+ IDLE): simulador y conexión con ACE. `python -m vplus_idle` |
| [`docs/`](docs/README.md) | Documentación completa. |

## Documentación

| | |
|---|---|
| [Cómo funciona](docs/01-como-funciona.md) | Arquitectura, tareas, `DO` y `ATTACH`, puertos |
| [Instalación](docs/02-instalacion.md) | Requisitos, venv, PowerShell vs. bash |
| [Robot simulado](docs/03-emulador.md) | Conectarse al emulador de ACE, *port offset* |
| [Robot real](docs/04-robot-real.md) | IP, potencia, calibración, seguridad |
| [Uso del CLI](docs/05-cli.md) | Comandos y puntos guardados |
| [API de Python](docs/06-api-python.md) | `AceRobot` y cómo extenderla |
| [Referencia de V+](docs/07-referencia-vplus.md) | Instrucciones, comandos y funciones de estado |
| [Códigos de error](docs/08-errores.md) | Qué significa cada error y qué hacer |
| [Robot i4-350L](docs/09-robot-i4-350L.md) | Espacio de trabajo medido |
| [Solución de problemas](docs/10-solucion-de-problemas.md) | Problemas frecuentes |
| [Próximos pasos](docs/11-proximos-pasos.md) | Ideas y pendientes |

## Estado

- ✅ Probado de punta a punta con el emulador de ACE 4.8 (robot i4-350L).
- ⚠️ **No probado todavía con un robot real.** Lee [docs/04-robot-real.md](docs/04-robot-real.md) antes de intentarlo.

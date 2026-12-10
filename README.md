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
.venv/Scripts/python.exe -m robot_cli
```

Con un **robot real** se pide una confirmación antes de conectar y la velocidad arranca en 10 %:

```bash
.venv/Scripts/python.exe -m robot_cli --real --ip <IP_DEL_CONTROLADOR>
```

> En PowerShell usa `\` en lugar de `/`: `.\.venv\Scripts\python.exe -m robot_cli`.

> `robot_cli` usa el offset 2020 por defecto; si tu emulador usa otro, pásalo con `--offset NNNN`. La consola lo detecta sola con `/ace`.

Dentro del CLI, escribe `ayuda` para ver todos los comandos: `guardar`, `<nombre>`, `mover`, `rel`, `alcance`, `donde`, `lista`, `velocidad`, `v+`, ...

## Consola V+ IDLE

Consola interactiva para escribir V+ directamente, con colores, autocompletado, historial y una mascota (Cubo). Arranca en un **simulador** local; para trabajar con Omron, **ACE debe estar abierto con un proyecto en emulación online** (o un robot real en la red).

```powershell
.\.venv\Scripts\vplus-idle.exe          # simulador
.\.venv\Scripts\vplus-idle.exe --ace    # conecta al emulador de ACE al arrancar
```

Lo que empieza con `/` lo atiende la consola; todo lo demás es V+ y va al controlador:

```
V+ ❯ /ace                  # ¿ACE abierto? ¿proyecto en emulación online? ¿qué offset?
V+ ❯ /conectar             # pregunta: 1 simulación (emulador de ACE) o 2 robot real (pide la IP)
V+ ❯ WHERE                 # comando de monitor, tal cual
V+ ❯ MOVE TRANS(250,0,150,0,180,180)   # instrucción: se manda como DO y espera a que termine
V+ ❯ /programa             # lista los V+ Modules del proyecto y sus programas
V+ ❯ /programa pick        # abre pick en el editor (o lo crea); Ctrl+S lo guarda en el controlador
V+ ❯ EXECUTE pick          # corre el programa y espera a que termine
V+ ❯ /estado               # potencia, velocidad y posición
V+ ❯ /parar                # ABORT 0 (también Ctrl+C mientras algo corre)
```

`/ayuda` muestra todos los comandos: `/conectar emulador`, `/conectar real <IP>`, `/desconectar`, `/donde`, `/alcance`, `/velocidad`, `/potencia`, `/panico`, ... La barra inferior muestra la posición del robot en vivo.

Los programas viven en los V+ Modules del proyecto de ACE. `/programa` los lista, los abre en un editor a pantalla completa y los guarda de vuelta en el controlador; `/cargar archivo.v2` sube todos los programas de un archivo. Lo guardado queda en la memoria del controlador: para conservarlo en el proyecto, guarda el proyecto en ACE.

## Uso desde Python

```python
from omron_ace import AceRobot

with AceRobot() as r:              # emulador; robot real: AceRobot("IP", port_offset=0)
    print(r.where())
    r.move(250, 0, 150)
    print(r.in_range(20, 10, 10))  # revisar un punto sin moverse
```

## Archivos

| Archivo | Descripción |
|---|---|
| [`src/omron_ace/`](src/omron_ace/) | Librería (API): clase `AceRobot` y detección del emulador. |
| [`src/robot_cli/`](src/robot_cli/) | CLI interactivo con puntos guardados (`robot-cli`). |
| [`src/vplus_idle/`](src/vplus_idle/) | Consola interactiva V+ IDLE (`vplus-idle`). |
| [`ejemplos/`](ejemplos/) | `demo_move.py` y un programa V+ de ejemplo. |
| [`tests/`](tests/) | Pruebas con `pytest`; no necesitan ACE. |
| [`docs/`](docs/README.md) | Documentación completa. Organización del código: [Arquitectura](docs/13-arquitectura.md). |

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
| [Consola V+ IDLE](docs/12-consola.md) | Comandos `/`, simulador y conexión con ACE |
| [Arquitectura](docs/13-arquitectura.md) | Carpetas, cómo extender y flujo de commits |

## Estado

- ✅ Probado de punta a punta con el emulador de ACE 4.8 (robot i4-350L).
- ⚠️ **No probado todavía con un robot real.** Lee [docs/04-robot-real.md](docs/04-robot-real.md) antes de intentarlo.

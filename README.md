# omron-vpp-idle — V+ IDLE

Control de un robot manipulador Omron/Adept (controlador **eV+**) desde **Python**, tanto en el **emulador de Omron ACE** como en un **robot real**. La herramienta principal es **V+ IDLE**, una consola interactiva para escribir V+ en tiempo real, mover el robot, ver su posición en vivo y editar los programas del proyecto de ACE.

```
V+ ❯ /conectar               # 1 simulación (emulador de ACE) o 2 robot real (pide la IP)
V+ ❯ WHERE
V+ ❯ MOVE TRANS(250,0,150,0,180,180)
V+ ❯ /programa pick          # abre el programa en un editor; Ctrl+S lo guarda en el controlador
V+ ❯ EXECUTE pick
```

## Cómo funciona

```
Python ──pythonnet──> Ace.Communication.dll (ActiveVLink) ──red──> controlador eV+ (emulador o real)
```

Python carga con **pythonnet** la librería .NET que trae ACE y, con ella, manda comandos V+ al controlador (`do move ...`, `where`, ...). Los detalles están en [docs/01-como-funciona.md](docs/01-como-funciona.md).

## Requisitos

- Windows con **Omron ACE** instalado (4.7 o 4.8; se detecta la versión instalada). Para el emulador, ACE abierto con un proyecto en emulación online; para un robot real, basta con que esté instalado.
- Python 3.10 o superior, de 64 bits (probado con 3.12 en GitHub Actions y 3.14 en local).

## Instalar

**Para usar la consola:** descargar `VPlusIDLE-Setup-<versión>.exe` de [Releases](https://github.com/williamstevencole/omron-vpp-idle/releases) e instalarlo. Después se abre desde cualquier terminal con **`aceidle`** (queda en el `PATH`, como un compilador). No necesita Python ni permisos de administrador; ACE se instala aparte (sin ACE funciona el simulador). Ver [Instalador de Windows](docs/16-instalador.md).

**Para desarrollar:**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\vplus-idle.exe
```

> En bash usa `/` en lugar de `\`: `.venv/Scripts/vplus-idle.exe`.

## Consola V+ IDLE

Consola interactiva con colores, autocompletado, historial, un panel lateral con el robot en vivo (articulaciones y posición) y una mascota (Cubo). Sin conectar, usa un **simulador** local que no necesita ACE.

```powershell
.\.venv\Scripts\vplus-idle.exe          # simulador
.\.venv\Scripts\vplus-idle.exe --ace    # conecta al emulador de ACE al arrancar
```

Lo que empieza con `/` lo atiende la consola; todo lo demás es V+ y va al controlador:

```
V+ ❯ /ace                  # ¿ACE abierto? ¿proyecto en emulación online? ¿qué offset?
V+ ❯ /conectar             # pregunta: 1 simulación (emulador de ACE) o 2 robot real (pide la IP)
V+ ❯ WHERE                 # comando de monitor, tal cual
V+ ❯ /puntos               # las posiciones guardadas en el controlador, y si son alcanzables
V+ ❯ /ir pick              # se acerca por arriba (APPRO) y baja recto (MOVES)
V+ ❯ /jog                  # mover con las flechas: mantener para moverse, soltar para parar
V+ ❯ MOVE TRANS(250,0,150,0,180,180)   # instrucción: se manda como DO y espera a que termine
V+ ❯ /programa             # lista los V+ Modules del proyecto y sus programas
V+ ❯ /programa pick        # abre pick en el editor (o lo crea); Ctrl+S lo guarda en el controlador
V+ ❯ EXECUTE pick          # corre el programa y espera; lo que imprime (TYPE) se ve en vivo
V+ ❯ /correr pick          # lo corre en segundo plano: la consola queda libre
V+ ❯ /robot                # qué robot es (modelo, controlador) y sus articulaciones
V+ ❯ /estado               # potencia, velocidad y posición
V+ ❯ /parar                # ABORT 0 (también Ctrl+C mientras algo corre)
V+ ❯ /actualizar           # busca, descarga, verifica (SHA-256) e instala la versión nueva
```

`/ayuda` muestra todos los comandos: `/conectar emulador`, `/conectar real <IP>`, `/desconectar`, `/alcance`, `/velocidad`, `/potencia`, `/panico`, ...

Con un **robot real** la consola pide confirmación al conectar, arranca al 10 % de velocidad, pide confirmar antes de subirla de 30 %, de `EXECUTE` y de guardar programas, y `Ctrl+C` manda `PANIC`. Ver [docs/04-robot-real.md](docs/04-robot-real.md).

Los programas viven en los V+ Modules del proyecto de ACE. Lo que se guarda con `/programa` queda en la memoria del controlador: para conservarlo en el proyecto, guarda el proyecto en ACE.

Guía completa: [docs/12-consola.md](docs/12-consola.md).

## CLI de puntos guardados (`robot_cli`)

El primer CLI del proyecto: mover a coordenadas, guardar puntos con nombre en la PC y volver a ellos escribiendo el nombre.

```
robot> mover 250 0 150
robot> guardar casa
robot> casa
en 'casa' (250.0, 0.0, 150.0, 0.0, 180.0, 180.0)
```

```powershell
.\.venv\Scripts\robot-cli.exe --offset 1020          # emulador (usa 2020 si no se indica)
.\.venv\Scripts\robot-cli.exe --real --ip <IP>        # robot real, al 10 %
```

Ver [docs/05-cli.md](docs/05-cli.md).

## Uso desde Python

```python
from omron_ace import AceRobot

with AceRobot(port_offset=1020) as r:   # emulador (usa tu offset); robot real: AceRobot("IP", port_offset=0)
    print(r.where())
    r.move(250, 0, 150)
    print(r.in_range(20, 10, 10))  # revisar un punto sin moverse
```

## Archivos

| Archivo | Descripción |
|---|---|
| [`src/omron_ace/`](src/omron_ace/) | Librería (API): clase `AceRobot` y detección del emulador. |
| [`src/vplus_idle/`](src/vplus_idle/) | Consola interactiva V+ IDLE (`vplus-idle`). |
| [`src/robot_cli/`](src/robot_cli/) | CLI interactivo con puntos guardados (`robot-cli`). |
| [`ejemplos/`](ejemplos/) | `demo_move.py` y un programa V+ de ejemplo. |
| [`tests/`](tests/) | Pruebas con `pytest`; la mayoría no necesitan ACE. |
| [`empaquetado/`](empaquetado/) | Instalador de Windows (PyInstaller + Inno Setup). |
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
| [Consola V+ IDLE](docs/12-consola.md) | Comandos `/`, conexión, editor de programas, modo real |
| [Arquitectura](docs/13-arquitectura.md) | Carpetas, cómo extender y flujo de commits |
| [Avance del proyecto](docs/14-avance.md) | Estado para el informe: funcionalidades, pruebas, hallazgos y pendientes |
| [Prueba con el robot real](docs/15-prueba-robot-real.md) | Guion paso a paso para la primera prueba con hardware |
| [Instalador de Windows](docs/16-instalador.md) | Instalar sin Python y publicar una versión nueva |

## Estado

- ✅ Probado de punta a punta con el emulador de ACE 4.8 (robot i4-350L): conexión, movimientos, errores, programas y V+ Modules.
- ✅ Probado con robots reales Omron **Viper** (6 ejes) y **SCARA**: conexión, ficha del robot, jog por articulación (pasos y continuo) y movimientos; en el SCARA también el editor V+ y la ejecución de programas.
- ✅ 336 pruebas automáticas (`pytest`), también en GitHub Actions. La mayoría no necesita ACE; 8 pruebas de conexión real requieren ACE instalado y 1 de `/cargar` requiere una ruta sin espacios.
- ✅ Instalador de Windows (`VPlusIDLE-Setup-<versión>.exe`) que no necesita Python, con `aceidle` en el `PATH` y actualizaciones desde la consola (`/actualizar`).
- ⚠️ Queda pendiente probar la pinza neumática y corregir las pruebas que aún dependen del entorno. Lee [docs/04-robot-real.md](docs/04-robot-real.md) antes de operar el robot.
- Resumen del avance para el informe: [docs/14-avance.md](docs/14-avance.md).

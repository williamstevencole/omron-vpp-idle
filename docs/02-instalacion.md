# 2. Instalación

## Requisitos

| Requisito | Notas |
|---|---|
| **Windows** | La DLL de ACE es .NET Framework, que solo existe en Windows. |
| **Omron ACE 4.8** instalado | Se usa `C:\Program Files\OMRON\ACE 4.8\bin\Modules\Ace\Ace.Communication.dll`. Con otra versión o ruta, define la variable de entorno `ACE_BIN` con la carpeta `bin` de ACE. |
| **.NET Framework 4.6.1 o superior** | Lo instala ACE. |
| **Python 3** | Se probó con Python 3.15 de 64 bits. |
| **pythonnet** | Se instala con `requirements.txt` (extra `[ace]` del paquete). |

ACE solo tiene que estar **abierto** para usar el emulador, porque es ACE quien lo arranca. Con un robot real basta con que esté **instalado**, por la DLL.

## Crear el entorno virtual

PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Bash (Git Bash / MSYS2 UCRT64):

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
```

## Correr los scripts

| Terminal | Comando |
|---|---|
| PowerShell | `.\.venv\Scripts\python.exe -m robot_cli` |
| Bash | `.venv/Scripts/python.exe -m robot_cli` |
| Cualquiera, con el venv activado | `python -m robot_cli` (o `robot-cli`) |

Para activar el venv:

```powershell
.\.venv\Scripts\Activate.ps1
```

```bash
source .venv/Scripts/activate
```

> **Ojo en bash:** las barras invertidas `\` son caracteres de escape. `.\.venv\Scripts\python` se convierte en `..venvScriptspython` y falla con `command not found`. En bash usa siempre `/`.

## Comprobar la instalación

Con ACE y el emulador abiertos:

```bash
.venv/Scripts/python.exe ejemplos/demo_move.py
```

Debe imprimir la posición inicial y llevar el robot a cuatro puntos. Si algo falla, ver [Solución de problemas](10-solucion-de-problemas.md).

## Archivos del proyecto

| Archivo | Qué es |
|---|---|
| `src/omron_ace/` | Librería: clase `AceRobot` (conexión, movimientos, lectura de posición). Ver [API de Python](06-api-python.md). |
| `src/robot_cli/` | CLI interactivo con puntos guardados. Ver [Uso del CLI](05-cli.md). |
| `src/vplus_idle/` | Consola V+ IDLE. Ver [Consola V+ IDLE](12-consola.md). |
| `ejemplos/demo_move.py` | Prueba mínima: mueve el robot por cuatro puntos. |
| `tests/` | Pruebas (`pytest`); no necesitan ACE. |
| `points_sim.json` / `points_real.json` | Puntos guardados desde el CLI. Se crean solos y no se suben al repo. |
| `pyproject.toml` / `requirements.txt` | El paquete y sus dependencias. `requirements.txt` instala el proyecto en modo editable. |

La organización completa está en [Arquitectura](13-arquitectura.md).

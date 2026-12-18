# 2. Instalación

Hay dos formas:

- **Con el instalador** (para usar la consola): un `VPlusIDLE-Setup-<versión>.exe` que trae todo menos ACE. No necesita Python ni permisos de administrador. Ver [Instalador de Windows](16-instalador.md).
- **Desde el código** (para desarrollar): Python, un entorno virtual y el proyecto instalado en modo editable. Es lo que explica el resto de esta página.

## Requisitos

| Requisito | Notas |
|---|---|
| **Windows** | La DLL de ACE es .NET Framework, que solo existe en Windows. |
| **Omron ACE instalado (4.7 o 4.8)** | Se busca `Ace.Communication.dll` en `C:\Program Files\OMRON\ACE *\bin` (y en Program Files (x86)), usando la versión más nueva que esté completa. Para otra ruta, define la variable de entorno `ACE_BIN` con la carpeta `bin` de ACE. |
| **.NET Framework 4.6.1 o superior** | Lo instala ACE. |
| **Python 3** | 3.10 o superior, de 64 bits. Se probó con 3.12 en GitHub Actions y 3.14 en local. |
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

La herramienta principal es la consola **V+ IDLE** ([Consola](12-consola.md)):

| Terminal | Comando |
|---|---|
| PowerShell | `.\.venv\Scripts\vplus-idle.exe` (agrega `--ace` para conectarte al emulador al arrancar) |
| Bash | `.venv/Scripts/vplus-idle.exe` |
| Cualquiera, con el venv activado | `aceidle`, `vplus-idle` o `python -m vplus_idle` (`--version` dice la versión) |

El CLI de puntos guardados se corre igual con `robot-cli` o `python -m robot_cli` ([Uso del CLI](05-cli.md)).

Para activar el venv:

```powershell
.\.venv\Scripts\Activate.ps1
```

```bash
source .venv/Scripts/activate
```

> **Ojo en bash:** las barras invertidas `\` son caracteres de escape. `.\.venv\Scripts\python` se convierte en `..venvScriptspython` y falla con `command not found`. En bash usa siempre `/`.

## Comprobar la instalación

Sin ACE, las pruebas automáticas:

```bash
.venv/Scripts/python.exe -m pytest -q
```

Con ACE abierto y un proyecto en emulación online, abre la consola, escribe `/conectar`, elige `1` y luego `WHERE`. También sirve el ejemplo mínimo de la API:

```bash
.venv/Scripts/python.exe ejemplos/demo_move.py
```

Debe imprimir la posición inicial y llevar el robot a cuatro puntos (usa el offset 2020; si tu emulador usa otro, cámbialo en el script). Si algo falla, ver [Solución de problemas](10-solucion-de-problemas.md).

## Archivos del proyecto

| Archivo | Qué es |
|---|---|
| `src/omron_ace/` | Librería: clase `AceRobot` (conexión, movimientos, lectura de posición). Ver [API de Python](06-api-python.md). |
| `src/robot_cli/` | CLI interactivo con puntos guardados. Ver [Uso del CLI](05-cli.md). |
| `src/vplus_idle/` | Consola V+ IDLE, la herramienta principal. Ver [Consola V+ IDLE](12-consola.md). |
| `ejemplos/demo_move.py` | Prueba mínima: mueve el robot por cuatro puntos. |
| `tests/` | Pruebas (`pytest`); la mayoría no necesita ACE. |
| `points_sim.json` / `points_real.json` | Puntos guardados desde el CLI. Se crean solos y no se suben al repo. |
| `pyproject.toml` / `requirements.txt` | El paquete y sus dependencias. `requirements.txt` instala el proyecto en modo editable. |
| `empaquetado/` | El instalador de Windows: PyInstaller, Inno Setup y el ícono. Ver [Instalador de Windows](16-instalador.md). |
| `.github/workflows/` | GitHub Actions: pruebas en cada push e instalador publicado en Releases. |

La organización completa está en [Arquitectura](13-arquitectura.md).

# 16. Instalador de Windows

V+ IDLE se puede instalar como cualquier programa de Windows, sin Python: el instalador `VPlusIDLE-Setup-<versión>.exe` trae la consola con su propio Python y todas las librerías.

La primera parte es para **quien lo instala**; la segunda, para **quien arma una versión nueva**.

## Instalar

### Requisitos

| Requisito | Notas |
|---|---|
| **Windows 10 u 11 de 64 bits** | |
| **Omron ACE 4.8** | **No viene en el instalador** (ver abajo). Sin ACE la consola funciona en **modo simulador**; para conectarse al emulador o a un robot real hace falta ACE instalado. |
| Permisos de administrador | **No hacen falta**: se instala para el usuario. |
| Python, pip, internet | **No hacen falta.** |

**Por qué no trae ACE:** la conexión usa `Ace.Communication.dll`, que es software de Omron y viene con ACE 4.8. No se puede redistribuir, y además tiene que coincidir con el ACE de la PC. La consola la carga desde `C:\Program Files\OMRON\ACE 4.8\bin`; si ACE está en otra carpeta, se indica con la variable de entorno `ACE_BIN` (la carpeta `bin` de ACE).

### Pasos

1. Descargar `VPlusIDLE-Setup-<versión>.exe` de la página **Releases** del repositorio en GitHub.
2. Abrirlo. Windows puede mostrar **"Windows protegió su PC"** (SmartScreen), porque el instalador no está firmado: **Más información → Ejecutar de todas formas**.
3. Si ACE no está instalado, el instalador lo avisa y pregunta si seguir igual.
4. Dejar marcada **"Agregar el comando aceidle a la terminal (PATH)"** (viene marcada) y elegir si se quiere un acceso directo en el escritorio.
5. Terminar. Desde ahí, en **cualquier terminal nueva**, se abre con `aceidle`.

### Qué instala

| Dónde | Qué |
|---|---|
| `%LOCALAPPDATA%\Programs\V+ IDLE\` | La consola (`aceidle.exe` y `vplus-idle.exe`, son el mismo programa), sus librerías (`_internal\`) y los ejemplos (`ejemplos\ejemplo.v2`, `ejemplos\prueba_real.v2`). |
| `PATH` del usuario | Esa carpeta, para que `aceidle` funcione en cualquier terminal (si se dejó marcada la opción). Con una instalación para todos los usuarios va al `PATH` del sistema. |
| Menú Inicio → **V+ IDLE** | Abre la consola en modo simulador. |
| Menú Inicio → **V+ IDLE - emulador de ACE** | Abre la consola y se conecta al emulador (igual que `--ace`). |
| Escritorio (opcional) | Lo mismo que el primero. |

Si **Windows Terminal** está instalado, los accesos directos abren la consola ahí, que muestra mejor los colores y los caracteres de Cubo. Si no, se abre en la consola clásica de Windows.

Quien tenga permisos de administrador puede elegir, al principio, instalar **para todos los usuarios** (queda en `C:\Program Files\V+ IDLE`).

### Archivos del usuario

La consola no escribe en la carpeta del programa. Lo que guarda va a la carpeta personal, así que **sobrevive a una reinstalación**:

| Archivo | Qué es |
|---|---|
| `%USERPROFILE%\.vplus_idle_history` | Historial de comandos (↑). |
| `%USERPROFILE%\.vplus_idle.log` | Registro de errores con su traza: es lo primero que hay que mandar si algo falla. |

Desde el acceso directo, la carpeta de trabajo es la del programa: `/cargar ejemplos\ejemplo.v2` funciona tal cual.

### Actualizar y desinstalar

- **Actualizar:** instalar la versión nueva encima; reemplaza la anterior.
- **Desinstalar:** Configuración → Aplicaciones → **V+ IDLE** → Desinstalar. Borra la carpeta del programa y los accesos directos y la quita del `PATH`; el historial y el registro quedan.

### Desde la terminal: `aceidle`

Como con un compilador, el instalador agrega la carpeta del programa al `PATH`. En una terminal **abierta después de instalar** (PowerShell, cmd, Windows Terminal):

```powershell
aceidle                      # simulador
aceidle --ace                # conecta al emulador de ACE al arrancar
aceidle --ace 1020           # con un port offset fijo
aceidle --real 192.168.0.10  # robot real (pide confirmar)
aceidle --version            # V+ IDLE 0.2.0
aceidle --help
```

`vplus-idle` funciona igual. Si `aceidle` no se reconoce: cerrar y abrir la terminal (las que ya estaban abiertas no ven el `PATH` nuevo), o revisar que la opción del `PATH` haya quedado marcada al instalar.

## Armar una versión nueva

### Cómo funciona

```
pyproject.toml (versión)
        │
        ▼
empaquetado/construir.ps1
   1. pytest
   2. PyInstaller  (vplus-idle.spec)   ──>  dist/vplus-idle/            app con Python y librerías
   3. Inno Setup   (instalador.iss)    ──>  dist/VPlusIDLE-Setup-X.Y.Z.exe
```

| Archivo | Qué hace |
|---|---|
| `empaquetado/vplus-idle.spec` | Configura PyInstaller: modo **carpeta** (arranca más rápido que un solo `.exe` y los antivirus lo marcan menos), incluye todos los módulos de `vplus_idle` y `omron_ace` (`omron_ace.robot` se importa recién al conectar) y los metadatos del paquete para que la versión se vea en la consola. |
| `empaquetado/vplus_idle_app.py` | Punto de entrada del ejecutable. Fuerza UTF-8 en la salida: el ejecutable ignora `PYTHONIOENCODING` y, si la salida está redirigida, Windows usaría cp1252, que no tiene los caracteres de Cubo. |
| `empaquetado/instalador.iss` | Inno Setup: instalación por usuario, accesos directos (con Windows Terminal si existe), ejemplos y el aviso si falta ACE. |
| `empaquetado/vplus-idle.ico` | El ícono: Cubo en pixel art. Lo genera `empaquetado/icono.py` con los colores de `vplus_idle/paleta.py`; solo hay que volver a correrlo si cambia el dibujo o la paleta. |
| `empaquetado/construir.ps1` | Hace todo en orden y se detiene si algo falla (por ejemplo, si una prueba no pasa). |
| `.github/workflows/instalador.yml` | Lo mismo en GitHub Actions, y publica el instalador en Releases. |
| `.github/workflows/pruebas.yml` | Corre `pytest` en cada push y pull request. |

### En la PC (para probar)

Una vez:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[ace,dev,empaquetado]"
winget install JRSoftware.InnoSetup --scope user
```

Cada vez:

```powershell
.\empaquetado\construir.ps1              # pruebas, ejecutable e instalador
.\empaquetado\construir.ps1 -SinPruebas  # más rápido, para probar el empaquetado
```

El resultado queda en `dist\` (que no se sube al repositorio). Si PowerShell no deja correr scripts: `powershell -ExecutionPolicy Bypass -File .\empaquetado\construir.ps1`.

Para probar el instalador sin tocar el menú Inicio de verdad conviene una instalación silenciosa en una carpeta aparte, y desinstalarla después:

```powershell
.\dist\VPlusIDLE-Setup-0.2.0.exe /VERYSILENT /CURRENTUSER /DIR="C:\temp\vplus-prueba"
C:\temp\vplus-prueba\unins000.exe /VERYSILENT
```

### Publicar una versión (GitHub Releases)

1. Subir la versión en `pyproject.toml` (por ejemplo, `0.3.0`) y hacer commit.
2. Crear el tag con la **misma** versión y subirlo:

   ```powershell
   git tag v0.3.0
   git push origin main v0.3.0
   ```

3. GitHub Actions (**Instalador**) corre las pruebas, arma el instalador y crea el release `v0.3.0` con `VPlusIDLE-Setup-0.3.0.exe` y las notas generadas a partir de los commits. Si el tag no coincide con `pyproject.toml`, falla antes de armar nada.

También se puede lanzar a mano desde la pestaña **Actions → Instalador → Run workflow**: el instalador queda como artefacto del run, sin crear un release.

### Qué se probó (diciembre de 2026)

| Prueba | Resultado |
|---|---|
| PyInstaller con pythonnet | El ejecutable carga `Ace.Communication.dll` desde la instalación de ACE **(probado)**: `/conectar emulador 1020` sin el emulador online devuelve el error de conexión de Windows, que viene de dentro de la DLL. |
| Instalación silenciosa en una carpeta temporal | Copia la app y los ejemplos y crea los dos accesos directos, apuntando a Windows Terminal **(probado)**. |
| La app instalada | Carga `ejemplos/ejemplo.v2` y corre V+ en el simulador **(probado)**. |
| `aceidle` en el `PATH` | Después de instalar, `aceidle --version` responde desde una terminal nueva **(probado)**. |
| Desinstalación | Borra la carpeta y los accesos directos, y deja el `PATH` del usuario exactamente como estaba **(probado)**. |
| Conexión al emulador o a un robot desde la app instalada | Pendiente: hay que probarla con el emulador online o con el robot. |
| GitHub Actions | Pendiente: corre la primera vez que se suba un tag `v*` o se lance a mano. |

### Problemas conocidos

| Síntoma | Causa y solución |
|---|---|
| "Windows protegió su PC" al abrir el instalador | No está firmado con un certificado de código. **Más información → Ejecutar de todas formas.** Firmarlo requiere comprar un certificado. |
| Un antivirus marca el ejecutable | Pasa a veces con programas armados con PyInstaller. El modo carpeta lo reduce; si pasa, agregar una excepción para la carpeta del programa. |
| `aceidle` no se reconoce como comando | La terminal se abrió antes de instalar: cerrarla y abrir otra. Si sigue, reinstalar con la opción del `PATH` marcada. |
| `/conectar` dice que no encuentra ACE | ACE no está instalado o está en otra carpeta: definir `ACE_BIN` con la carpeta `bin` de ACE. |
| Los caracteres de Cubo se ven como `?` o cuadros | La consola clásica con una fuente sin esos caracteres. Usar Windows Terminal (los accesos directos lo usan si está instalado). |
| `construir.ps1`: "No encontré Inno Setup 6" | Instalarlo con `winget install JRSoftware.InnoSetup --scope user`, o indicar la ruta de `ISCC.exe` en la variable `ISCC`. |

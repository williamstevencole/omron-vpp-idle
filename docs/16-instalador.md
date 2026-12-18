# 16. Instalador de Windows

V+ IDLE se puede instalar como cualquier programa de Windows, sin Python: el instalador `VPlusIDLE-Setup-<versión>.exe` trae la consola con su propio Python y todas las librerías.

La primera parte es para **quien lo instala**; la segunda, para **quien arma una versión nueva**.

## Instalar

### Requisitos

| Requisito | Notas |
|---|---|
| **Windows 10 u 11 de 64 bits** | |
| **Omron ACE** | **No viene en el instalador** (ver abajo). Sin ACE la consola funciona en **modo simulador**; para conectarse al emulador o a un robot real hace falta Omron ACE (4.7 o superior) instalado. |
| Permisos de administrador | **No hacen falta**: se instala para el usuario. |
| Python, pip, internet | **No hacen falta.** |

**Por qué no trae ACE:** la conexión usa `Ace.Communication.dll`, que es software de Omron y viene con ACE. No se puede redistribuir, y además tiene que coincidir con el ACE de la PC. La consola busca la DLL en las instalaciones de ACE bajo `C:\Program Files\OMRON\ACE *\bin` (y Program Files (x86)); si ACE está en otra carpeta, se indica con la variable de entorno `ACE_BIN` (la carpeta `bin` de ACE).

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
| `%USERPROFILE%\.vplus_idle_actualizacion.json` | El día en que se buscó una versión nueva por última vez (se busca una vez al día). |

Desde el acceso directo, la carpeta de trabajo es la del programa: `/cargar ejemplos\ejemplo.v2` funciona tal cual.

### Actualizar y desinstalar

- **Actualizar desde la consola:** `/actualizar` (ver abajo). También sirve bajar el instalador nuevo de Releases e instalarlo encima: reemplaza la versión anterior.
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

### Actualizar desde la consola: `/actualizar`

La consola instalada sabe buscar versiones nuevas en [GitHub Releases](https://github.com/williamstevencole/omron-vpp-idle/releases):

- **Al arrancar**, como mucho una vez al día y en segundo plano (no demora la apertura), revisa si hay una versión nueva. Si la hay, lo dice en la salida: *Hay una versión nueva de V+ IDLE: 0.3.0 (tienes 0.2.0). Escribe /actualizar.* Sin internet no dice nada.
- **`/actualizar`** muestra la versión nueva, su tamaño y sus novedades, y pregunta si instalarla. Con **Sí**:

```
V+ ❯ /actualizar
Versión instalada 0.2.0  ·  nueva 0.3.0 (15 MB)
- feat(consola): ...
¿Descargar e instalar la 0.3.0? › Sí
Descargando 0.3.0... 100%
Instalando la 0.3.0: la consola se cierra y se vuelve a abrir sola en unos segundos.
```

1. Descarga el instalador a una carpeta temporal y **comprueba su huella SHA-256** con el archivo `.sha256` publicado junto a él. Si no coincide (descarga corrupta o alterada), lo borra y no instala nada.
2. Abre el instalador en modo silencioso y **cierra la consola**: Windows no deja reemplazar un programa abierto. Si el robot estaba conectado, se desconecta ordenadamente, como con `/salir`.
3. El instalador reemplaza los archivos y **vuelve a abrir la consola**. El historial, el registro, el `PATH` y los accesos directos quedan como estaban.
4. La próxima vez que se abre la consola, borra el instalador descargado.

Detalles:

- **No pide permisos de administrador** (la instalación es por usuario).
- **Con un programa corriendo** (`/correr`) no actualiza: primero hay que detenerlo con `/parar`.
- **Desde el código fuente** (`.venv`) no instala nada: muestra la versión nueva y recuerda usar `git pull`. Tampoco revisa al arrancar.
- **Privacidad:** la única consulta es a la API pública de GitHub, con un nombre de programa genérico. No se manda nada del usuario, de la PC ni del robot.
- **Variables de entorno:** `VPLUS_IDLE_ACTUALIZAR=0` apaga la revisión al arrancar; `VPLUS_IDLE_API` cambia de dónde se lee la última versión (por ejemplo, un fork o un servidor de prueba).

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
                                       ──>  dist/VPlusIDLE-Setup-X.Y.Z.exe.sha256   (huella para /actualizar)
```

| Archivo | Qué hace |
|---|---|
| `empaquetado/vplus-idle.spec` | Configura PyInstaller: modo **carpeta** (arranca más rápido que un solo `.exe` y los antivirus lo marcan menos), incluye todos los módulos de `vplus_idle` y `omron_ace` (`omron_ace.robot` se importa recién al conectar) y los metadatos del paquete para que la versión se vea en la consola. |
| `empaquetado/vplus_idle_app.py` | Punto de entrada del ejecutable. Fuerza UTF-8 en la salida: el ejecutable ignora `PYTHONIOENCODING` y, si la salida está redirigida, Windows usaría cp1252, que no tiene los caracteres de Cubo. |
| `empaquetado/instalador.iss` | Inno Setup: instalación por usuario, accesos directos (con Windows Terminal si existe), ejemplos, `aceidle` en el `PATH`, el aviso si falta ACE, y `/RELANZAR=1` para volver a abrir la consola después de `/actualizar`. |
| `src/vplus_idle/actualizacion.py` | Consulta la última versión, descarga y verifica el instalador, y lo lanza. `/actualizar` (en `consola/comandos/actualizar.py`) solo muestra y pregunta. |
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

3. GitHub Actions (**Instalador**) corre las pruebas, arma el instalador y crea el release `v0.3.0` con `VPlusIDLE-Setup-0.3.0.exe`, su `.sha256` y las notas generadas a partir de los commits. Si el tag no coincide con `pyproject.toml`, falla antes de armar nada.
4. Desde ese momento, las consolas instaladas avisan de la versión nueva al arrancar y se actualizan con `/actualizar`.

> **El release tiene que traer el `.sha256`.** `/actualizar` no instala nada que no pueda verificar. Si se sube un instalador a mano, subir también su huella: `construir.ps1` la deja en `dist\` junto al instalador.
>
> **La versión del release manda.** `/actualizar` compara el tag (`v0.3.0`) con la versión instalada: subir siempre la versión en `pyproject.toml` antes de crear el tag.

También se puede lanzar a mano desde la pestaña **Actions → Instalador → Run workflow**: el instalador queda como artefacto del run, sin crear un release.

### Qué se probó (diciembre de 2026)

| Prueba | Resultado |
|---|---|
| PyInstaller con pythonnet | El ejecutable carga `Ace.Communication.dll` desde la instalación de ACE **(probado)**: `/conectar emulador 1020` sin el emulador online devuelve el error de conexión de Windows, que viene de dentro de la DLL. |
| Instalación silenciosa en una carpeta temporal | Copia la app y los ejemplos y crea los dos accesos directos, apuntando a Windows Terminal **(probado)**. |
| La app instalada | Carga `ejemplos/ejemplo.v2` y corre V+ en el simulador **(probado)**. |
| `aceidle` en el `PATH` | Después de instalar, `aceidle --version` responde desde una terminal nueva **(probado)**. |
| Desinstalación | Borra la carpeta y los accesos directos, y deja el `PATH` del usuario exactamente como estaba **(probado)**. |
| `/actualizar` de punta a punta | Con la 0.2.0 instalada y una 9.9.9 servida por un GitHub falso en `127.0.0.1`: la app instalada la encontró, la descargó, verificó la huella, se cerró, el instalador quedó registrado como 9.9.9 y **volvió a abrir la consola** **(probado)**. |
| `/actualizar` en las pruebas automáticas | 22 pruebas con un servidor local: versiones, huella que no coincide, release sin huella o sin instalador, sin red, programa corriendo, cancelar, código fuente y el aviso una vez al día **(probado)**. |
| Conexión al emulador o a un robot desde la app instalada | Pendiente: hay que probarla con el emulador online o con el robot. |
| GitHub Actions | Pendiente: corre la primera vez que se suba un tag `v*` o se lance a mano. |
| `/actualizar` contra GitHub de verdad | Pendiente: hacen falta dos versiones publicadas (por ejemplo, `v0.2.0` y después `v0.3.0`). |

### Problemas conocidos

| Síntoma | Causa y solución |
|---|---|
| "Windows protegió su PC" al abrir el instalador | No está firmado con un certificado de código. **Más información → Ejecutar de todas formas.** Firmarlo requiere comprar un certificado. |
| Un antivirus marca el ejecutable | Pasa a veces con programas armados con PyInstaller. El modo carpeta lo reduce; si pasa, agregar una excepción para la carpeta del programa. |
| `aceidle` no se reconoce como comando | La terminal se abrió antes de instalar: cerrarla y abrir otra. Si sigue, reinstalar con la opción del `PATH` marcada. |
| `/actualizar`: "No pude consultar GitHub" | Sin internet, un proxy que bloquea `api.github.com`, o todavía no hay ningún release publicado. Se puede bajar el instalador a mano desde Releases. |
| `/actualizar`: "no trae la huella" | El release se publicó sin el `.sha256`. Subirlo al release (lo genera `construir.ps1`). |
| `/conectar` dice que no encuentra ACE | ACE no está instalado o está en otra carpeta: instálalo o define `ACE_BIN` con la carpeta `bin` de ACE. |
| Los caracteres de Cubo se ven como `?` o cuadros | La consola clásica con una fuente sin esos caracteres. Usar Windows Terminal (los accesos directos lo usan si está instalado). |
| `construir.ps1`: "No encontré Inno Setup 6" | Instalarlo con `winget install JRSoftware.InnoSetup --scope user`, o indicar la ruta de `ISCC.exe` en la variable `ISCC`. |

# 1. Cómo funciona

## Panorama general

```
┌────────────┐   pythonnet    ┌──────────────────────────┐   red (ActiveV)   ┌──────────────────────┐
│  Python    │ ─────────────> │ Ace.Communication.dll    │ ────────────────> │ Controlador eV+      │
│ omron_ace  │  (.NET 4.x)    │ clase ActiveVLink        │   UDP/TCP         │ (emulador o real)    │
│ vplus_idle │                │ (viene instalada c/ ACE) │                   │  └─ robot (i4-350L)  │
└────────────┘                └──────────────────────────┘                   └──────────────────────┘
```

- **El que mueve el robot es el controlador eV+.** Es un sistema operativo de tiempo real que ejecuta el lenguaje **V+** (Omron también lo llama eV+). Puede ser un equipo físico, como un SmartController, o el controlador integrado en el robot. También puede ser el **emulador** que ACE arranca en la PC (`ACEEmulator.exe`).
- **ACE** (Automation Control Environment) es el programa de escritorio de Omron para configurar y programar esos controladores. Este proyecto **no usa la ventana de ACE**. Solo usa una de sus librerías.
- **`Ace.Communication.dll`** es la librería .NET que ACE usa por dentro para hablar con los controladores. Tiene la clase `ActiveVLink`, que abre una conexión con el protocolo **ActiveV** de Omron.
- **pythonnet** permite cargar librerías .NET desde Python. ACE está hecho para **.NET Framework 4.x**, así que se carga con `pythonnet.load("netfx")`.

## Qué se manda por la conexión

`ActiveVLink.SendString(texto)` envía un **comando de monitor V+** como texto, igual que si lo escribieras en la ventana *Monitor* de ACE o en una terminal del controlador. La respuesta es el texto que imprimiría el controlador.

```python
link.SendString("where", "")        # -> (1, "Robot 1:  X mm  Y mm ...")
link.SendString("listr state(1)", "")  # -> (1, "4")
```

Algunos comandos de monitor útiles (lista completa en [la referencia de V+](07-referencia-vplus.md)):

| Comando | Qué hace |
|---|---|
| `where` | Imprime la posición actual (cartesiana y articular). |
| `status` | Imprime el estado de las tareas (programas) del controlador. |
| `speed 30` | Velocidad del monitor al 30 %. |
| `listr <expresión>` | Evalúa una expresión numérica e imprime el resultado. Así se leen funciones como `state(1)` o `inrange(...)`. |
| `do <instrucción>` | Ejecuta **una** instrucción de programa V+, por ejemplo `do move trans(...)`. |

`ActiveVLink` también trae métodos directos, como `WhereWorld(robot)` y `WhereJoint(robot)`, que devuelven la posición ya como objetos.

## Tareas, `DO` y `ATTACH` (importante)

El controlador eV+ ejecuta programas en **tareas** numeradas (0 a 27). Para ver cuáles están activas se usa `status`. En el emulador conectado a ACE, ACE tiene sus propios programas corriendo en las tareas 25 a 27 (`sv.q_mgr`, `a.ace_srvr`).

- Los **comandos de monitor** (`where`, `speed`, `status`) se ejecutan directamente.
- Las **instrucciones de programa** (`MOVE`, `APPRO`, `OPEN`...) solo pueden correr dentro de un programa. El comando `DO` ejecuta una sola instrucción **como si fuera un programa en la tarea 0**.
- Para mover el robot, la tarea tiene que tener al robot **attached**, es decir, tomado para ella. Si no lo tiene, V+ responde con el error `-601 Robot not attached to this program` **(probado)**.
- `do attach` toma el robot para la tarea 0. Por eso `AceRobot()` lo ejecuta apenas se conecta.

### `DO` no espera a que termine el movimiento

`SendString("do move ...")` regresa en cuanto el controlador **acepta** la instrucción, no cuando el robot llega al destino. Además:

- Mientras la tarea 0 sigue ocupada, un nuevo `DO` falla con `-311 Invalid when program task active` **(probado)**.
- Si la instrucción falla (por ejemplo, un punto fuera de alcance), `SendString` **sigue devolviendo éxito**. El error queda guardado en la función `ERROR(0)`.

Por eso `AceRobot.do()` hace esto:

1. Manda `do <instrucción>`.
2. Pregunta cada 50 ms `listr task(1,0)` hasta que vale `0` (tarea inactiva). Un `4` significa que sigue ejecutando.
3. Lee `listr error(0)`. Si es negativo, lanza `VPlusError` con el mensaje (`GetErrorString`).
4. Si el error está entre -1000 y -1099 (errores de servo), lee `error(0,1)`, que es una máscara de bits con las articulaciones involucradas, y la agrega al mensaje. Por ejemplo, `Position out of range Jt 2`.

Todo lo anterior está **(probado)** en el emulador.

## Programas y V+ Modules

Los programas V+ del proyecto de ACE están agrupados en **V+ Modules**. Desde la DLL se manejan así **(probado)**:

| Qué | Método de `ActiveVLink` |
|---|---|
| Listar módulos | comando de monitor `mdirectory` |
| Programas de un módulo | `MDirectory(módulo)` |
| Leer un programa | `ListP(nombre)`: devuelve las líneas de `.PROGRAM` a `.END` |
| Cargar o reemplazar un programa | `SendProgram(nombre, líneas)` |
| Asignarlo a un módulo | `Module(módulo, programa)`: si el módulo no existe, se crea |
| Borrar un programa | `DeleteP(nombre)` |
| Recibir lo que imprime un programa (`TYPE`) | evento `ProgramOutput` |

Tres detalles del controlador:

- `SendProgram` **acepta programas con errores de sintaxis**. Los guarda y marca esas líneas con `?` al principio en `ListP`, igual que ACE.
- Al **reemplazar** un programa, el controlador lo pasa al módulo `global`. `AceRobot.send_program()` lo devuelve a su módulo original.
- Lo que se carga queda en la **memoria del controlador**, no en el archivo del proyecto. Para conservarlo hay que guardar el proyecto en ACE.

Además, un programa detenido con `ABORT` queda en la pila de su tarea y **conserva el robot**. Un `do attach` posterior se queda esperando. `KILL 0` lo saca de la tarea 0 (el programa no se borra) y solo funciona si la tarea no está ejecutando.

## Puertos de red

Según el manual de ACE (sección 2-1-3):

| Dónde | Puerto | Uso |
|---|---|---|
| Controlador | UDP 1992 | Búsqueda de controladores (scan) |
| Controlador | UDP 1994–1997 | **ActiveV** (lo que usa este proyecto) |
| Controlador | TCP 1999 | AdeptWindows |
| Controlador | TCP 43234 | Comunicación con ACE |
| PC | TCP 43434 | Conexiones remotas a ACE |

El **emulador** usa esos mismos puertos **más un desplazamiento** (*port offset*). En una PC el desplazamiento fue 2020 (puertos 4017–4019 = 1997–1999 + 2020) y en otra 1020 (puertos 3017 y 3019): cambia según la PC. Por eso `OpenEthernet(ip, port_offset)` recibe el offset. Con un robot real el offset es `0`. Para encontrar el del emulador, ver [Robot simulado](03-emulador.md).

## Alternativas que no se usaron

- **API remota de ACE** (`RemotingUtil.GetRemoteServerObject`, puerto 43434). Da acceso a todo el proyecto de ACE, pero requiere arrancar ACE en modo servidor (`Ace.AppMgr.exe startserver`) y .NET Remoting. Es más complejo y no hace falta para mover el robot.
- **Programa V+ con socket TCP** (un programa en el controlador que escucha comandos). Es la alternativa clásica y funciona sin la DLL de ACE, pero hay que cargar el programa en el controlador. Se podría hacer más adelante si se necesita independencia de Windows y de ACE (ver [Próximos pasos](11-proximos-pasos.md)).

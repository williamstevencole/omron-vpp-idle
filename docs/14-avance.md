# 14. Avance del proyecto

Resumen del estado del proyecto para quien escriba el informe: qué se construyó, cómo se probó, qué se aprendió del controlador y qué falta. Cada punto enlaza al documento con el detalle.

Fecha de corte: diciembre de 2026.

## Objetivo

Controlar un robot Omron/Adept con controlador **eV+** desde una **consola interactiva en tiempo real**, sin depender de la ventana de ACE para el trabajo diario: escribir V+, mover el robot, ver su posición en vivo y editar los programas del proyecto. La misma herramienta tiene que servir con el **emulador de ACE** (para desarrollar y probar sin riesgo) y con un **robot real**.

## Qué se construyó

El proyecto tiene tres partes, en capas ([Arquitectura](13-arquitectura.md)):

| Parte | Qué es | Estado |
|---|---|---|
| **`omron_ace`** (API) | Librería de Python que habla con el controlador a través de la DLL de ACE (`ActiveVLink`, cargada con pythonnet). Mueve el robot, lee la posición, revisa errores y maneja programas y módulos V+. | Funciona con el emulador |
| **`vplus_idle`** (consola V+ IDLE) | La herramienta principal: consola interactiva con colores, autocompletado, panel lateral con el robot en vivo, editor de programas y la mascota Cubo. | Funciona con el emulador |
| **`robot_cli`** | El primer CLI: mover a coordenadas y guardar puntos con nombre en la PC. | Funciona; se mantiene como herramienta secundaria |

### Funcionalidades de la consola

| Área | Qué se puede hacer | Detalle |
|---|---|---|
| **Conexión** | `/conectar` pregunta si es **simulación** (emulador de ACE) o **robot real** (pide la IP). Detecta solo el *port offset* del emulador. Sin conectar, hay un simulador local que no necesita ACE. | [Consola](12-consola.md#arrancar) |
| **V+ directo** | Comandos de monitor (`WHERE`, `STATUS`, `LISTL`...) e instrucciones (`MOVE`, `APPRO`...). Las instrucciones se mandan como `DO`, se espera a que terminen y los errores se muestran en rojo con su código. | [Consola](12-consola.md#cómo-se-manda-v-al-controlador) |
| **Programas** | `/programa` lista los **V+ Modules** del proyecto, abre un programa en un **editor a pantalla completa** y lo guarda en el controlador. Las líneas con error de sintaxis se marcan en rojo. `EXECUTE` corre un programa y espera a que termine. | [Consola](12-consola.md#editor-de-programas) |
| **Posiciones** | `/puntos` muestra las posiciones guardadas en el controlador y si son alcanzables. `/aqui` guarda la actual, `/punto` define una sin moverse, `/ir` va a una acercándose por arriba. | [Consola](12-consola.md#comandos-) |
| **Jog** | `/jog` mueve el robot con el teclado viendo la posición en vivo, **por articulación** (se elige con su número) o en X Y Z: de forma continua mientras se mantiene la tecla, con velocidades de 10 a 100 % del monitor, o en pasos exactos. | [Consola](12-consola.md#jog) |
| **Tiempo real** | Lo que imprimen los programas (`TYPE`) aparece en el momento. `/correr` arranca un programa sin bloquear la consola: se puede consultar el robot mientras trabaja. El panel lateral muestra la posición y las articulaciones cada 0,5 s. | [Consola](12-consola.md#tiempo-real) |
| **Seguridad** | `/parar` y `Ctrl+C` detienen el robot. En **modo real**: confirmación al conectar, velocidad inicial de 10 %, confirmación para pasar de 30 %, para `EXECUTE` y para guardar programas, y `Ctrl+C` manda `PANIC`. | [Robot real](04-robot-real.md) |
| **Cubo** | La mascota muestra el estado: trabajando, listo, error, conectado. Tiene animaciones, LED de conexión y pinza. | [Consola](12-consola.md#cubo) |
| **Pantalla** | Pantalla completa: franja con Cubo y una torre de luces arriba, salida y prompt a la izquierda, y un panel con el robot en vivo (articulaciones con sus límites) a la derecha. `/robot` muestra la ficha del robot (modelo, controlador, tipo y límites de cada articulación). | [Consola](12-consola.md) |
| **Instalador** | `VPlusIDLE-Setup-<versión>.exe`: instala la consola sin Python ni permisos de administrador, con accesos directos en el menú Inicio y el comando `aceidle` en el `PATH`. GitHub Actions lo arma y lo publica en Releases con cada versión. | [Instalador](16-instalador.md) |
| **Actualizaciones** | La consola instalada avisa al arrancar si hay una versión nueva en GitHub. `/actualizar` la descarga, verifica su huella SHA-256, la instala y vuelve a abrir la consola. | [Instalador](16-instalador.md#actualizar-desde-la-consola-actualizar) |

## Cómo se probó

| Prueba | Resultado |
|---|---|
| **Pruebas automáticas** (`pytest`, 336 pruebas) | Usan un robot falso y un enlace falso que imita las respuestas del controlador real (`-311`, `-318`, `-366`), así que la mayoría no necesita ACE. En una PC sin ACE y con la ruta del proyecto en una carpeta con espacios: 326 pasan, 9 fallan y 2 se omiten. Los fallos son de entorno: 8 pruebas de conexión real asumen ACE instalado y 1 de `/cargar` usa una ruta con espacios. GitHub Actions las corre en cada push. |
| **Emulador de ACE 4.8** con el robot i4-350L | Probado de punta a punta: conexión, detección del offset, lectura de posición, movimientos, errores de alcance, `EXECUTE`, listar y editar programas y módulos, recuperación del robot, modo real forzado contra el emulador. |
| **Robots reales** (Omron **Viper**, 6 ejes, y **SCARA**) | **Probado en parte:** conexión por IP, lectura de posición y articulaciones, ficha del robot y jog por articulación en pasos (`DRIVE`, `MOVES`) y continuo en el Viper; en el SCARA, además, jog, editor V+ y ejecución de programas. De ahí salieron varios hallazgos (abajo). Falta completar el resto del [guion de prueba](15-prueba-robot-real.md). |
| **Instalador** | Armado e instalado en silencio en una carpeta temporal: la app instalada carga la DLL de ACE, corre el simulador y se desinstala sin dejar rastros. Falta probarlo en una PC sin Python y conectado al robot. |

## Hallazgos sobre el controlador

Comportamientos del controlador eV+ que no estaban claros en los manuales y se comprobaron en el emulador. Son útiles para el informe porque explican varias decisiones del diseño.

| Hallazgo | Consecuencia en el diseño |
|---|---|
| `DO` regresa apenas el controlador **acepta** la instrucción, no cuando termina, y devuelve éxito aunque el movimiento falle. | La API espera a que la tarea 0 quede libre y lee `ERROR(0)` después de cada instrucción. ([Cómo funciona](01-como-funciona.md#do-no-espera-a-que-termine-el-movimiento)) |
| Para mover el robot, la tarea 0 tiene que tenerlo tomado (`ATTACH`). | La conexión hace `do attach`. |
| Un programa detenido con `ABORT` se queda en la pila de la tarea 0 **y conserva el robot**. El siguiente `do attach` espera para siempre. | Antes de tomar el robot se hace `KILL 0`. Con un robot real, la consola pregunta antes. ([Solución de problemas](10-solucion-de-problemas.md)) |
| Al reemplazar un programa con `SendProgram`, el controlador lo pasa al módulo `global`. | La API lo devuelve a su módulo original. |
| `SendProgram` acepta programas con errores de sintaxis y marca esas líneas con `?`. | El editor muestra esas líneas en rojo, como ACE. |
| El emulador usa los puertos estándar **más un offset** que cambia según la PC (2020 en una, 1020 en otra). ACE 4.8 lo escribe como `portoffset=NNNN`, sin guiones. | La consola lee el offset de la línea de comandos de `ACEEmulator.exe`. ([Emulador](03-emulador.md#el-port-offset)) |
| La velocidad del monitor **multiplica** la del programa. | Al 10 % del modo real, un `SPEED 50` dentro de un programa queda en 5 %. |
| Cerrar Python mientras un hilo sigue dentro de la DLL hace caer el proceso con una excepción de .NET. | La conexión espera a la llamada en curso y bloquea las siguientes antes de cerrar. |
| **(Viper real)** El comando `JOG` de V+ responde sin error, pero el robot no se mueve: el controlador sigue en control de programa (`STATE(3)` = 5). | El jog continuo usa un programa propio, `idle.jog`, que corre en la tarea 1 y encadena movimientos cortos (`DRIVE`, `MOVES`) con camino continuo. La consola lo mantiene vivo; si deja de hacerlo, el robot para solo. ([Consola](12-consola.md#jog)) |
| **(Viper real)** Un `DO` mientras la tarea 0 todavía ejecuta el anterior falla con `-311 Invalid when program task active`. | Los `DO` van de a uno, esperando a que la tarea 0 quede libre, y las variables del jog se escriben con `SetR` de la DLL, que no usa ninguna tarea. |
| **(Viper real)** `TASK(1,t)` vale 4 solo mientras la tarea ejecuta; 1, 2 y 3 son programas detenidos que siguen en la pila. `ABORT` de una tarea detenida da `-318`, y recargar un programa que está en la pila da `-366`. | "Ejecutando" es solo el estado 4. Antes de recargar `idle.jog` se vacía la tarea con `KILL`. |
| **(Viper real)** En coordenadas mundo, un brazo de 6 ejes llega seguido a `out of range` al mover con pasos cortos. | El jog arranca por articulación: cada una gira sola, sin calcular coordenadas. |
| **(Viper real)** El jog continuo tenía mucho retraso al soltar: el robot terminaba el tramo en curso y el que ya estaba en cola (hasta 16° o 60 mm), y a poca velocidad eso eran segundos. | `idle.jog` pide el siguiente tramo solo cuando al actual le quedan 0,25 s (`STATE(9)`), revisa cada ciclo si tiene que parar y frena con `BRAKE` (también el movimiento en cola). Hombre muerto por tiempo (300 ms, con `TIMER(-2)`) en vez de por cantidad de tramos. La PC manda un solo `SetR` por ciclo. |
| **(Viper real)** Con la aceleración de fábrica (100 %), el jog a más de 25 % se sentía brusco. `ACCEL` queda en el robot aunque el programa termine. | `idle.jog` usa `ACCEL 30, 30`, guarda la aceleración original y la restablece al salir; la consola también la restablece. |

## Decisiones técnicas

- **Usar la DLL de ACE (`ActiveVLink`)** en vez de un programa servidor en el controlador o de la API remota de ACE. Es el mismo canal que usa ACE, no requiere cargar nada en el controlador y funciona igual con el emulador y con un robot real. La desventaja es que exige Windows y ACE instalado. ([Cómo funciona](01-como-funciona.md#alternativas-que-no-se-usaron))
- **Python con pythonnet** y no PowerShell: con PowerShell la DLL tumba el proceso. ([Solución de problemas](10-solucion-de-problemas.md#al-desarrollar))
- **Backends intercambiables:** la consola habla con un contrato común, así que el simulador y el controlador real se usan igual. ([Arquitectura](13-arquitectura.md))
- **Comandos en hilo aparte:** la consola sigue respondiendo (y el panel lateral se actualiza) mientras el robot se mueve, y se puede detener.
- **Interfaz en español** y código de la API en inglés.

## Limitaciones conocidas

- La prueba con hardware real es parcial: conexión, lectura y jog con un Viper y un SCARA, y editor y ejecución de programas en el SCARA.
- Lo que se guarda con `/programa` queda en la **memoria del controlador**. Para conservarlo en el proyecto hay que guardar el proyecto en ACE.
- `/correr` usa la tarea 0: mientras corre un programa no se pueden mandar movimientos desde la consola.
- El jog continuo carga el programa `idle.jog` (módulo `idle`) en la memoria del controlador; se puede borrar cuando ya no se use.
- El instalador no está firmado: Windows muestra el aviso de SmartScreen la primera vez. No incluye ACE (es de Omron): hay que instalarlo aparte.
- Un controlador con varios robots: solo se mueve el robot 1.
- La pinza no se pudo probar en el emulador porque el proyecto no tiene una configurada.

## Siguientes pasos

Ver [Próximos pasos](11-proximos-pasos.md).

## Cronología

| Etapa | Qué se hizo |
|---|---|
| 1 | Conexión desde Python con la DLL de ACE y primer CLI con puntos guardados (`robot_cli`). Documentación base. |
| 2 | Consola V+ IDLE a partir del prototipo, con la mascota Cubo y conexión al emulador de ACE. |
| 3 | Reorganización del repositorio en paquetes (`omron_ace`, `vplus_idle`, `robot_cli`), pruebas automáticas y flujo de commits (PR #1). |
| 4 | Programas: lectura y escritura de V+ Modules, editor a pantalla completa y `/programa`. |
| 5 | Correcciones encontradas al usarlo: robot retenido por un programa detenido, módulo perdido al reemplazar, caída al salir. |
| 6 | `/conectar` con elección entre simulación y robot real, y modo real seguro. |
| 7 | Menú con flechas para las preguntas, posiciones guardadas (`/puntos`, `/ir`), jog con el teclado y tiempo real (salida en vivo y `/correr`). |
| 8 | Primera prueba con un robot real (Viper): jog por articulación y jog continuo con el programa `idle.jog`, y las correcciones que salieron de ahí (`DO` de a uno, `SetR`, estados de `TASK`, aceleración suave). |
| 9 | Interfaz a pantalla completa con panel del robot, ficha `/robot` con límites por articulación, y reorganización del código en paquetes chicos (PR #2). |
| 10 | Instalador de Windows (PyInstaller + Inno Setup) y GitHub Actions: pruebas en cada push e instalador publicado en Releases. Comando `aceidle` en el `PATH` y `/actualizar` desde la consola. |

El historial completo está en `git log`.

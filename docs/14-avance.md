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
| **Jog** | `/jog` mueve el robot con las flechas viendo la posición en vivo: de forma continua mientras se mantiene la tecla (como el pendant) o en pasos de 1, 10 o 50 mm. | [Consola](12-consola.md#jog) |
| **Tiempo real** | Lo que imprimen los programas (`TYPE`) aparece en el momento. `/correr` arranca un programa sin bloquear la consola: se puede consultar el robot mientras trabaja. El panel lateral muestra la posición y las articulaciones cada 0,5 s. | [Consola](12-consola.md#tiempo-real) |
| **Seguridad** | `/parar` y `Ctrl+C` detienen el robot. En **modo real**: confirmación al conectar, velocidad inicial de 10 %, confirmación para pasar de 30 %, para `EXECUTE` y para guardar programas, y `Ctrl+C` manda `PANIC`. | [Robot real](04-robot-real.md) |
| **Cubo** | La mascota muestra el estado: trabajando, listo, error, conectado. Tiene animaciones, LED de conexión y pinza. | [Consola](12-consola.md#cubo) |

## Cómo se probó

| Prueba | Resultado |
|---|---|
| **Pruebas automáticas** (`pytest`, 167 pruebas) | Todas pasan. Usan un robot falso, así que no necesitan ACE y se pueden correr en cualquier PC. |
| **Emulador de ACE 4.8** con el robot i4-350L | Probado de punta a punta: conexión, detección del offset, lectura de posición, movimientos, errores de alcance, `EXECUTE`, listar y editar programas y módulos, recuperación del robot, modo real forzado contra el emulador. |
| **Robot real** | **No probado todavía.** El código usa la misma DLL y el mismo protocolo que ACE. La lista de pasos está en [Robot real](04-robot-real.md). |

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

## Decisiones técnicas

- **Usar la DLL de ACE (`ActiveVLink`)** en vez de un programa servidor en el controlador o de la API remota de ACE. Es el mismo canal que usa ACE, no requiere cargar nada en el controlador y funciona igual con el emulador y con un robot real. La desventaja es que exige Windows y ACE instalado. ([Cómo funciona](01-como-funciona.md#alternativas-que-no-se-usaron))
- **Python con pythonnet** y no PowerShell: con PowerShell la DLL tumba el proceso. ([Solución de problemas](10-solucion-de-problemas.md#al-desarrollar))
- **Backends intercambiables:** la consola habla con un contrato común, así que el simulador y el controlador real se usan igual. ([Arquitectura](13-arquitectura.md))
- **Comandos en hilo aparte:** la consola sigue respondiendo (y el panel lateral se actualiza) mientras el robot se mueve, y se puede detener.
- **Interfaz en español** y código de la API en inglés.

## Limitaciones conocidas

- Sin prueba con hardware real.
- Lo que se guarda con `/programa` queda en la **memoria del controlador**. Para conservarlo en el proyecto hay que guardar el proyecto en ACE.
- `/correr` usa la tarea 0: mientras corre un programa no se pueden mandar movimientos desde la consola.
- El jog es solo cartesiano (no por articulación). El modo continuo copia el protocolo que usa ACE internamente (`JogTo`), pero no se ha probado con el controlador.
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

El historial completo está en `git log`.

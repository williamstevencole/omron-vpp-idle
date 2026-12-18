# 12. Consola V+ IDLE (`vplus_idle`)

Consola interactiva para escribir V+ directamente, al estilo del intérprete de Python. Tiene colores de sintaxis, autocompletado (`Tab`), historial (`↑`), sugerencias en gris (`→`) y un **panel lateral** con el robot en vivo: modelo, conexión, estado, velocidad, articulaciones y posición del efector. La consola ocupa la pantalla completa: la salida a la izquierda (`PgUp`/`PgDn` o la rueda del mouse para desplazarse; `Shift`+arrastrar para seleccionar texto) y el panel a la derecha (se esconde si la ventana tiene menos de 90 columnas). La mascota, Cubo, muestra lo que está pasando.

## Arrancar

Con el [instalador](16-instalador.md), desde cualquier terminal: `aceidle` (acepta los mismos argumentos de abajo). La versión instalada avisa al arrancar si hay una versión nueva, y se actualiza con `/actualizar` ([cómo funciona](16-instalador.md#actualizar-desde-la-consola-actualizar)). Desde el código fuente:

```powershell
.\.venv\Scripts\vplus-idle.exe                 # simulador local (no necesita ACE)
.\.venv\Scripts\vplus-idle.exe --ace           # conecta al emulador de ACE al arrancar
.\.venv\Scripts\vplus-idle.exe --ace 1020      # con un port offset fijo
.\.venv\Scripts\vplus-idle.exe --real 192.168.0.10
.\.venv\Scripts\vplus-idle.exe --real          # pide la IP
```

`python -m vplus_idle` es equivalente.

Qué hace falta según a qué te conectes:

| Conexión | ACE instalado | ACE abierto con un proyecto |
|---|---|---|
| Simulador local (sin conectar) | No | No |
| Simulación: emulador de ACE | Sí | **Sí**, en modo emulación online (la barra amarilla). Sin proyecto online no hay controlador |
| Robot real | **Sí**: la conexión usa su DLL `Ace.Communication.dll` | No |

## Preguntas

Cuando la consola necesita una decisión (a qué conectarse, confirmar algo en el robot real) muestra las opciones y se elige con las flechas, como en un menú:

```
¿Poner el ROBOT REAL al 50%?
   1. Sí   más de 30 %
 ❯ 2. No   cancelar
 ↑↓ mover · Enter elegir · Esc cancelar
```

| Tecla | Acción |
|---|---|
| `↑` / `↓` (o `Tab`) | Mover el cursor |
| `Enter` | Elegir la opción marcada |
| `1`, `2`... | Elegir esa opción de una vez |
| `Esc` / `Ctrl+C` | Cancelar |

En las preguntas de sí o no el cursor empieza en **No**, así que confirmar siempre es un paso a propósito. Al elegir, el menú se borra y queda una línea con la respuesta (`¿Poner el ROBOT REAL al 50%? › Sí`). Lo que no es una elección, como la IP, se sigue escribiendo.

Sin terminal interactiva (por ejemplo, con los comandos por una tubería) se muestra la lista numerada y se escribe el número o la opción (`1`, `si`, `no`).

## Dos tipos de líneas

- Lo que **empieza con `/`** lo atiende la consola: conectarse, ver el estado, parar...
- **Todo lo demás es V+** y va al backend activo: el simulador o el controlador.

## Comandos `/`

| Comando | Qué hace |
|---|---|
| `/ace` | Revisa si ACE está abierto, si hay un proyecto en emulación online y qué port offset usa. |
| `/conectar` | Pregunta a qué conectarse: **1** simulación (emulador de ACE) o **2** robot real (pide la IP). |
| `/conectar emulador [offset]` | Directo al emulador. Sin offset, lo detecta de `ACEEmulator.exe`. `/conectar 1020` también sirve. |
| `/conectar real [IP] [offset]` | Directo a un robot real (ver **Modo real** abajo). Sin IP, la pide. |
| `/desconectar` (`/sim`) | Cierra la conexión y vuelve al simulador. |
| `/robot` (o `/info`) | Ficha del robot: modelo y controlador (comando `ID`), estado, velocidad, la posición de cada articulación con su unidad (° o mm) y la del efector. Se muestra sola al conectar. El panel lateral muestra lo mismo, resumido y en vivo. |
| `/estado` | Estado del robot (`STATE(1)`), velocidad y posición. |
| `/alcance x y z [yaw pitch roll]` | Si el punto es alcanzable, **sin mover** el robot (`INRANGE`). |
| `/velocidad <1-100>` | Velocidad del monitor. |
| `/potencia on\|off` | Enciende o apaga la alta potencia. |
| `/puntos` (`/posiciones`) | Tabla de las posiciones guardadas en el controlador (`LISTL`), con ✓ o ✗ según sean alcanzables. |
| `/aqui <nombre>` | Guarda la posición actual con ese nombre (`HERE`). |
| `/punto <nombre> x y z [yaw pitch roll]` | Define una posición sin mover el robot y avisa si no es alcanzable. |
| `/ir <nombre> [mm]` | Va a una posición guardada: `APPRO` hasta quedar `mm` encima (50 por defecto) y `MOVES` para bajar recto. No se mueve si no es alcanzable. |
| `/jog` | Mueve el robot con las flechas, de forma continua o en pasos (ver **Jog** abajo). |
| `/correr <programa>` (`/fondo`) | Corre un programa **sin bloquear la consola** (ver **Tiempo real** abajo). |
| `/parar` | `ABORT 0`: termina el `DO` o el programa en curso. También con `Ctrl+C`. |
| `/panico` | `PANIC`: detiene todos los robots de inmediato, sin apagar la potencia. |
| `/programa` (`/programas`) | Lista los módulos y sus programas: los V+ Modules del controlador con ACE, o los del simulador. |
| `/programa nombre [módulo]` | Abre el programa en el editor; si no existe, lo crea con una plantilla en el módulo `módulo` (por defecto, uno con su nombre). |
| `/cargar archivo.v2` | Sube los programas del archivo. Con ACE van a un módulo con el nombre del archivo. |
| `/guardar archivo.v2` | Guarda los programas del simulador en un archivo. |
| `/ayuda`, `/limpiar`, `/salir` | |

## Cómo se manda V+ al controlador

| Lo que escribes | Lo que pasa |
|---|---|
| Comando de monitor (`WHERE`, `STATUS`, `LISTR state(1)`...) | Se manda tal cual y se muestra la respuesta. |
| `DO <instrucción>` | Se espera a que la tarea 0 termine y se revisa `ERROR(0)`; un movimiento fallido se muestra como error (ver [Cómo funciona](01-como-funciona.md#do-no-espera-a-que-termine-el-movimiento)). |
| Instrucción sin `DO` (`MOVE p2`, `OPENI`...) | Se manda como `DO MOVE p2`. |
| `EXECUTE programa` | Se espera a que el programa termine y se revisa su error. Mientras tanto se ve en vivo lo que imprime y la posición del robot. |
| `.PROGRAM ... .END` | Se guarda en el controlador (con ACE) o en el simulador. |

## Jog

`/jog` abre un panel debajo del prompt con la posición en vivo.

**Articular (por defecto).** Se elige una articulación con `↑`/`↓` o con su número (`1`-`6`) y se mueve con `←`/`→`. Es lo más simple en un brazo de 6 ejes como el Viper: cada articulación gira sola, sin calcular coordenadas, así que no aparecen los `out of range` que da el modo mundo cuando la orientación de la herramienta llega a un límite. `Tab` cambia al modo **mundo** (X, Y, Z y giro de la herramienta).

```
 JOG articular · continuo  ACE REAL 192.168.250.100:0
  J1   111.613  J2   -43.533  J3    18.080  J4  -243.246  J5     0.000  J6     0.000
  velocidad 10 % del monitor (≈1 % real)   moviendo J2+…
  1-6 articulación  ↑/↓ otra articulación  ←/→ mover  +/- velocidad  Espacio parar  M pasos  Tab mundo  Esc salir
```

Dos modos de movimiento; `M` cambia:

- **Continuo (por defecto):** mientras mantienes la tecla, el robot se mueve; al soltarla se detiene. `+`/`-` cambian la velocidad: 10, 20, 35, 50, 75 o 100 % de la velocidad del monitor.
- **Pasos:** cada pulsación es un movimiento corto y exacto. En articular, `DRIVE` de 1°, 5° o 15° (mm si la articulación es lineal). En mundo, `MOVES` en línea recta de 1, 10 o 50 mm (1°, 5° o 15° de giro). `+`/`-` cambian el tamaño.

| Tecla | Articular | Mundo |
|---|---|---|
| `1` … `6` | Elegir articulación | — |
| `↑` / `↓` | Articulación anterior / siguiente | Y + / Y − |
| `←` / `→` | Mover la articulación − / + | X − / X + |
| `PgUp` / `PgDn` | Mover la articulación + / − | Z + / Z − |
| `,` / `.` | — | Girar la herramienta |
| `+` / `-` | Velocidad (continuo) o tamaño del paso (pasos) | ídem |
| `Espacio` | Parar | ídem |
| `M` | Continuo ↔ pasos | ídem |
| `Tab` | Cambiar a mundo | Cambiar a articular |
| `Esc` / `Q` | Salir | ídem |

Cómo funciona el modo continuo con ACE:

- El comando `JOG` de V+ no sirvió: con el Viper respondía sin error, pero el robot no se movía (`STATE(3)` seguía en 5, control de programa). Por eso el modo continuo usa lo mismo que el modo pasos, que sí funciona.
- Al entrar al modo continuo, la consola carga en el controlador un programa pequeño, **`idle.jog`** (módulo `idle`), suelta el robot de la tarea 0 y arranca el programa en la **tarea 1**. El programa toma el robot y encadena movimientos cortos (`DRIVE` por articulación, `MOVES` en X Y Z) con camino continuo (CP): cada movimiento se une con el siguiente sin detenerse, y por eso se ve fluido.
- La consola le indica qué mover escribiendo variables globales con `SetR` de la DLL, sin `DO` (`idle.jog.eje`, `idle.jog.paso`, `idle.jog.vel`) y, mientras la tecla sigue apretada, pone `idle.jog.vivo` en 1 cada ~50 ms. **Hombre muerto:** si pasan 300 ms sin noticias de la PC (se cuelga, se corta la red), el programa **frena solo**. Lo mide con `TIMER(-2)`, el reloj en ms del controlador; no usa los timers 1-15, que pueden ser de los programas del usuario.
- **Al soltar, el robot frena enseguida con `BRAKE`, sin terminar el tramo en curso.** El programa no se queda esperando dentro de un `DRIVE`: pide el siguiente tramo recién cuando al actual le quedan 0,25 s (`STATE(9)`) y, mientras tanto, revisa en cada ciclo de trayectoria si tiene que parar. `BRAKE` frena el movimiento en curso y después sigue con el que esté en cola, así que el programa lo repite hasta que el robot queda quieto (`STATE(2)`). También frena antes de cambiar de articulación o de sentido. Antes de este cambio, al soltar el robot terminaba el tramo en curso y el siguiente (hasta 16° o 60 mm), y a poca velocidad eso eran segundos de movimiento de más.
- Los tramos crecen con la velocidad, con un tope: de 2° o 6 mm a 10 %, hasta 8° o 30 mm. Con tramos más cortos el robot no alcanzaba a acelerar y el jog se sentía lento. Como al soltar ya no se termina el tramo, su tamaño no cambia cuánto se pasa el robot.
- Mientras se mueve, la consola solo manda un `SetR` por ciclo: revisa el estado de `idle.jog` cada 0,3 s y lee la posición cada 0,2 s, y la lectura del panel en segundo plano se pausa. Así el aviso de "sigo apretando" llega a tiempo aunque la red sea lenta.
- Durante el jog, `idle.jog` baja la aceleración y la deceleración al 30 % (`ACCEL 30, 30`) para que arranque y frene suave: con la de fábrica, a más de 25 % el Viper se esforzaba demasiado. Como `ACCEL` queda en el robot aunque el programa termine, `idle.jog` guarda la original y la restablece al salir; la consola también la restablece al cerrar el jog, por si el programa terminó abortado.
- La velocidad es un % de la **velocidad del monitor** (`/velocidad`): con el monitor en 10 %, "velocidad 50 %" es un 5 % real. El panel muestra la velocidad real resultante. Para un jog más rápido, sube `/velocidad` (en modo real pide confirmar sobre 30 %).
- Si el robot llega a un límite (articulación o alcance), el programa se detiene con el error del controlador, el panel lo muestra y la siguiente tecla lo vuelve a arrancar.
- Al salir de `/jog`, la consola termina `idle.jog` y vuelve a tomar el robot. El programa queda cargado en la memoria del controlador (módulo `idle`); se puede borrar cuando ya no se use.
- La terminal no avisa cuándo se suelta una tecla: se nota porque dejan de llegar las repeticiones automáticas del teclado. La consola da la tecla por soltada a los 0,15 s sin repeticiones y, en ese momento, el robot empieza a frenar (con la deceleración del jog, `ACCEL 30`). Un toque suelto mueve el robot hasta ~0,55 s: el retardo antes de que el teclado empiece a repetir.

En el modo pasos, mientras el robot se mueve las teclas se ignoran: dejar una flecha apretada no acumula movimientos. Si un paso no es alcanzable, el error aparece en el panel y el robot no se mueve.

Con el robot real, `/jog` pide confirmar al entrar y no ofrece el nivel más alto: todas las velocidades del continuo (el tope es `/velocidad`), pasos de 1° y 5° (articular) o 1 y 10 mm (mundo).

Con el jog se enseñan posiciones: mover hasta el punto y guardarlo con `/aqui <nombre>`.

> Con el Viper real funcionaron el modo pasos y el modo continuo con `idle.jog`.

## Tiempo real

- **Salida en vivo.** Lo que un programa imprime con `TYPE` aparece en la consola en el momento, marcado con `▏`. Funciona con `EXECUTE` y con `/correr`, y si estás escribiendo en el prompt, el texto aparece arriba sin borrar lo que escribías.
- **`EXECUTE programa`** espera a que el programa termine. Mientras tanto Cubo se anima y muestra la posición del robot.
- **`/correr programa`** arranca el programa y **devuelve el prompt enseguida**. Mientras corre se pueden usar comandos de monitor (`WHERE`, `STATUS`, `LISTL`, `/puntos`, `/estado`); las instrucciones que mueven el robot (`MOVE`, `DO`, otro `EXECUTE`, `/jog`) se rechazan con un aviso. `/parar` lo detiene. Al terminar, la consola avisa (con el error, si lo hubo) y recupera el robot.

En el simulador, `/correr` ejecuta el programa directamente, porque el simulador lo resuelve al instante.

## Modo real

Con un robot real la consola es más cuidadosa que con el emulador:

| Situación | Emulador | Robot real |
|---|---|---|
| Al conectar | Toma el robot | Pide confirmar; revisa la tarea 0 y, si hay un programa (por ejemplo, uno de producción pausado), **pregunta antes de sacarlo** con `KILL 0` |
| Velocidad inicial | La que tenga | **10 %**. La velocidad del monitor multiplica la de los programas: un `SPEED 20` queda en 2 % |
| `/velocidad` más de 30 % | Sin preguntar | Pide confirmar |
| `Ctrl+C` mientras algo corre | `ABORT 0` (para al terminar el movimiento) | **`PANIC`** (para de inmediato, sin apagar la potencia) |
| `EXECUTE`, `/correr`, `/programa`, `/cargar` | Sin preguntar | Piden confirmar |
| `/jog` | Continuo de 10 a 100 % de la velocidad del monitor; pasos de 1°, 5° y 15° (o 1, 10 y 50 mm) | Pide confirmar; las mismas velocidades (el monitor ya arranca en 10 %); pasos de 1° y 5° (o 1 y 10 mm) |

> Probado con el robot falso de las pruebas y, en parte, con robots reales **Viper** y **SCARA**: conexión, `/robot`, `/jog` (pasos y continuo) y movimientos; en el SCARA también el editor V+ y la ejecución de programas. Ver [Robot real](04-robot-real.md).

## Editor de programas

`/programa nombre` abre un editor a pantalla completa, sin modos (como nano): se escribe directamente.

| Tecla | Acción |
|---|---|
| `Ctrl+S` | Guardar en el controlador (o en el simulador) |
| `Ctrl+Q` | Salir; si hay cambios sin guardar, pide confirmar con otro `Ctrl+Q` |
| `Ctrl+Z` / `Ctrl+Y` | Deshacer / rehacer |
| `Ctrl+E` | Ir a la siguiente línea con error |
| `Tab` / `Shift+Tab` | Completar la palabra o agregar sangría / quitar sangría |

`Enter` mantiene la sangría de la línea anterior y el mouse sirve para mover el cursor.

Antes de guardar se revisa la forma: un solo `.PROGRAM` al inicio y `.END` al final. La sintaxis de cada línea la revisa el controlador: igual que ACE, guarda el programa aunque tenga errores y marca esas líneas, que el editor pinta en rojo **(probado en el emulador)**.

Lo que se guarda queda en la memoria del controlador, en el V+ Module elegido. Para conservarlo en el proyecto hay que guardar el proyecto en ACE.

Mientras algo corre, Cubo se anima y la consola sigue respondiendo a `Ctrl+C` (que manda `ABORT 0`).

## Cubo

| Señal | Significado |
|---|---|
| Luz de la antena | Azul: simulador. Violeta: emulador de ACE. Verde: robot real. Rojo: se perdió la comunicación. |
| Ojos | Abiertos: normal. Arcos `^ ^`: listo. `?`: pensando. `╳`: error. Cerrados: durmiendo. |
| Brazos arriba | El movimiento terminó bien. |
| Pinza | Aparece abierta o cerrada con `OPENI` / `CLOSEI`. |

## Probado

Con el emulador de ACE 4.8 (offset 1020) **(probado)**:

- Conexión con `/conectar` (opción 1 y atajos), detección del offset, `/estado`, `WHERE`, `STATUS`, `LISTR`, `LISTL` y `/alcance`.
- `/programa`: listar los V+ Modules, leer un programa, crear uno nuevo en su módulo, guardar con errores de sintaxis y ver las líneas marcadas, y reemplazar un programa sin que cambie de módulo.
- `EXECUTE` de un programa y recuperación del robot cuando un programa queda detenido en la tarea 0.
- Modo real forzado contra el emulador (`/conectar real 127.0.0.1 1020`): confirmación, velocidad de 10 % y confirmación de `/velocidad` sobre 30 %.
- Salida limpia con `/salir` estando conectado.

Con el robot falso de `tests/` (167 pruebas): todos los comandos `/`, el editor con un teclado simulado, `MOVE` y los errores, la elección de conexión y el modo real (IP inválida, ACE no instalado, programa en la tarea 0, `PANIC`).

**Falta:** probar el editor en una terminal real (solo se probó con teclado simulado) y todo con un robot real.

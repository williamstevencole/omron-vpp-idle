# 7. Referencia de V+ (resumen)

Resumen de lo más útil de V+ para este proyecto. Para la referencia completa, abre los `.chm` de ACE:

- `v_osrg.chm`: comandos de monitor.
- `v_langrg.chm`: instrucciones y funciones.

Ver [Fuentes](README.md#fuentes).

Marcas: ✅ probado en el emulador · 📖 según el manual, no probado.

## Conceptos

### Comandos de monitor vs. instrucciones de programa

| Tipo | Ejemplos | Cómo se mandan desde Python |
|---|---|---|
| **Comando de monitor**: se ejecuta directo en el controlador | `WHERE`, `STATUS`, `SPEED`, `ENABLE POWER`, `CALIBRATE`, `LISTR` | `r.command("where")` |
| **Instrucción de programa**: va dentro de un programa | `MOVE`, `APPRO`, `DEPART`, `OPEN`, `SIGNAL`, `LEFTY` | `r.do("move ...")`, que equivale a `DO move ...` |
| **Función**: devuelve un valor | `STATE(1)`, `INRANGE(...)`, `ERROR(0)`, `SIG(1001)` | `r.eval("state(1)")`, que equivale a `LISTR state(1)` |

V+ **no distingue mayúsculas**: `MOVE` y `move` son lo mismo.

### Ubicaciones (*locations*)

V+ tiene dos formas de describir a dónde va el robot:

| Tipo | Qué es | Cómo se escribe |
|---|---|---|
| **Transformación** | Posición y orientación cartesiana: X, Y, Z en mm; yaw, pitch y roll en grados. Es independiente de la configuración del brazo. | `TRANS(x, y, z, yaw, pitch, roll)` o una variable como `p.mesa` |
| **Precision point** | Valor de cada articulación. Es exacto e incluye la configuración del brazo. | `#PPOINT(j1, j2, j3, j4)` o una variable `#p.mesa` |

En el i4-350L la orientación `0, 180, 180` significa herramienta apuntando hacia abajo. En un SCARA, el yaw es el giro de la muñeca (J4). Pitch y roll quedan fijos.

Funciones de ubicación útiles:

| Función | Qué devuelve | |
|---|---|---|
| `TRANS(x,y,z,y,p,r)` | Una transformación. Los parámetros omitidos valen 0. | ✅ |
| `#PPOINT(j1,...)` | Un precision point. | ✅ |
| `SHIFT(loc BY dx,dy,dz)` | `loc` desplazada en X, Y, Z. | ✅ |
| `HERE` | La posición actual del robot (transformación). | ✅ |
| `DEST` | El destino del movimiento en curso. | 📖 |
| `DISTANCE(a, b)` | Distancia en mm entre dos transformaciones. | ✅ |

Las variables de ubicación también se pueden guardar **en el controlador**. Por ejemplo, `HERE p.mesa` (comando de monitor) guarda la posición actual en la variable `p.mesa` y `LISTL p.mesa` la muestra ✅. Este proyecto guarda los puntos en la PC (JSON), porque en el emulador la memoria del controlador se pierde al cerrar ACE.

## Instrucciones de movimiento

Todas se mandan con `r.do("...")`.

| Instrucción | Qué hace | |
|---|---|---|
| `MOVE loc` | Movimiento **articulado**: cada articulación va de su valor inicial al final. El camino de la herramienta es una curva, pero es lo más rápido. Puede cambiar la configuración del brazo. | ✅ |
| `MOVES loc` | Movimiento en **línea recta**. No puede cambiar la configuración del brazo (error -612). | ✅ |
| `APPRO loc, d` / `APPROS loc, d` | Va a `loc` pero quedándose `d` mm **antes**, sobre el eje Z de la herramienta. Con la herramienta hacia abajo, queda `d` mm más arriba. Sirve para acercarse antes de tomar una pieza. | ✅ |
| `DEPART d` / `DEPARTS d` | Se aleja `d` mm de la posición actual sobre el eje Z de la herramienta (hacia arriba si apunta abajo). | ✅ |
| `JMOVE j1, j2, ...` | Mueve articulaciones a valores dados. Si se omite un valor, esa articulación no se mueve: `JMOVE ,,100` solo mueve J3. | ✅ |
| `READY` | Va a la posición READY estándar del robot. **Cuidado:** puede chocar con algo. | 📖 |
| `DELAY t` | Detiene el robot `t` segundos entre movimientos. | 📖 |
| `BREAK` | Espera a que termine el movimiento actual. Con `DO` no hace falta, porque `do()` ya espera. | 📖 |

Ejemplo de "tomar una pieza" (el movimiento está probado; la pinza no, ver abajo):

```python
r.do("appro trans(300,100,120,0,180,180), 50")   # 50 mm arriba de la pieza
r.do("moves trans(300,100,120,0,180,180)")       # bajar en línea recta
r.do("closei")                                   # cerrar pinza (no probado)
r.do("departs 50")                               # subir en línea recta
```

## Configuración del brazo (SCARA)

| Instrucción | Qué hace | |
|---|---|---|
| `RIGHTY` | El próximo movimiento usa la configuración "brazo derecho". | ✅ |
| `LEFTY` | Configuración "brazo izquierdo". | ✅ |

La configuración se aplica al **siguiente** `MOVE` (no a `MOVES`) y queda activa después. En el emulador, el mismo punto `(250, 100, 150)` dio J1=-17.9, J2=79.4 en *righty* y J1=61.5, J2=-79.4 en *lefty* ✅. Por eso el CLI guarda y reproduce **articulaciones**.

## Velocidad y precisión

| Instrucción / comando | Qué hace | |
|---|---|---|
| `SPEED n` (monitor) | Velocidad general en % (máximo 100). Afecta incluso al movimiento en curso. Es lo que usa `r.speed()`. | ✅ |
| `SPEED n` (instrucción) | Velocidad de programa. La velocidad real es la combinación de la del monitor y la del programa. | 📖 |
| `ACCEL a, d` | Aceleración y desaceleración en %. | 📖 |
| `DURATION t` | Tiempo mínimo que debe durar el próximo movimiento. | 📖 |
| `FINE` / `COARSE` | Tolerancia alta o baja para considerar que el robot "llegó". `FINE` es el valor por defecto. | 📖 |
| `TOOL trans` | Define la punta de la herramienta respecto a la brida. Cambia lo que significan X, Y, Z. | 📖 |

## Pinza y señales digitales

| Instrucción / comando | Qué hace | |
|---|---|---|
| `OPEN` / `CLOSE` / `RELAX` | Abre, cierra o suelta la pinza neumática **durante** el próximo movimiento. | 📖 |
| `OPENI` / `CLOSEI` / `RELAXI` | Lo mismo, pero **inmediatamente** al terminar el movimiento actual. | ❗ En el emulador `OPENI` falló con `ERROR(0) = -2`, probablemente porque no hay pinza configurada. |
| `SIGNAL n, -m` | Enciende la salida `n` y apaga la `m`. Las salidas válidas son 1–8 y 33–512; las señales internas, 2001–2512. | 📖 |
| `SIG(n)` (función) | Lee una señal: -1 = encendida, 0 = apagada. | 📖 |
| `IO` (monitor) | Muestra el estado de todas las entradas y salidas. | ✅ |
| `RESET` (monitor) | **Apaga todas las salidas.** Cuidado con lo que esté conectado. | 📖 |

## Comandos de monitor

Se mandan con `r.command("...")` o con `v+ ...` en el CLI.

| Comando | Qué hace | |
|---|---|---|
| `WHERE` | Posición actual, cartesiana y articular. | ✅ |
| `STATUS` | Estado del robot y de cada tarea. | ✅ |
| `ID` | Identificación del controlador y del robot (modelo y versión). | ✅ |
| `SPEED n` | Velocidad del monitor. | ✅ |
| `ENABLE POWER` / `DISABLE POWER` | Pide encender o apagar la alta potencia. En un robot real puede requerir presionar un botón físico. | ✅ en el emulador |
| `CALIBRATE` | Calibra el robot. Es obligatorio tras encender, si el robot no lo hace solo. Requiere modo AUTO. | 📖 |
| `DO instrucción` | Ejecuta una instrucción en la tarea 0. **`DO` sin nada repite la última instrucción**, lo que puede mover el robot sin querer. | ✅ |
| `LISTR expr` | Evalúa e imprime una expresión numérica. | ✅ |
| `HERE var` / `LISTL var` | Guarda o muestra una variable de ubicación en el controlador. | ✅ |
| `IO` | Estado de las E/S digitales. | ✅ |
| `EXECUTE t prog(args)` | Ejecuta un programa V+ cargado en la tarea `t`. | 📖 |
| `ABORT t` | Detiene el programa de la tarea `t` (por defecto la 0) al terminar el paso actual. | 📖 |
| `KILL t` | Limpia la pila de la tarea `t`. | 📖 |
| `PANIC` | Detiene **todos** los robots de inmediato **sin** apagar la alta potencia. | 📖 |
| `ESTOP` | Paro de emergencia por software: detiene y apaga la alta potencia. | 📖 |
| `JOG ...` | Mueve una articulación o eje durante 300 ms. Deja el sistema en modo MANUAL. | 📖 |
| `ZERO` | ⚠️ **Borra todos los programas y variables** de la memoria del controlador. No usar. | 📖 |

## Funciones de estado

### `STATE(1)`: estado del robot

| Valor | Significado (📖) |
|---|---|
| 0 | Reiniciando tras apagar la potencia. |
| 1 | Error fatal; no se puede encender la potencia. |
| 2 | Esperando que el usuario encienda la potencia. |
| 3 | Potencia recién encendida, inicializando. |
| 4 | Modo de control manual activo. **Es lo que devuelve el emulador** ✅, y aun así acepta movimientos con `DO`. |
| 5 | Calibración en curso. |
| 7 | Robot bajo control de programa. |
| 8 | Potencia encendida, pero el robot **no está calibrado**. |
| 10 / 11 | La luz de potencia parpadea: hay que presionar el botón del panel o el del pendant para encender. |

### `STATE(2)`: movimiento actual

0 = todavía no se ha ejecutado ningún movimiento (📖); 1 = trayectoria en curso (✅, se observó durante un `DO MOVE`); 2 = movimiento detenido o terminado (✅, se observó antes y después del movimiento).

### `TASK(1, n)`: estado de la tarea `n`

| Valor | Significado (📖; 0 y 4 ✅) |
|---|---|
| -1 | Número de tarea inválido. |
| 0 | Inactiva. |
| 1 | Terminó normalmente. |
| 2 | Se detuvo por un error de ejecución. |
| 3 | Se detuvo por ABORT, PANIC, un error del robot o un watchpoint. |
| 4 | **Ejecutando.** |
| 5 | En pausa o en un breakpoint. |
| 7 | En ejecución paso a paso. |

`TASK(2, n)` devuelve bits de estado: el bit 2 (valor 2) indica que la tarea tiene el robot *attached* 📖.

### `ERROR(fuente, select)`: último error

- `ERROR(0)`: número del último error de la tarea 0, que es donde corren los `DO`. Vale **0** si la última instrucción salió bien ✅.
- `ERROR(0, 1)`: en errores -1000 a -1099, una **máscara de bits** con las articulaciones o motores afectados (bit 1 = J1, bit 2 = J2, ...). Por ejemplo, `2` = J2 ✅.
- `ERROR(-1)`: último error del programa que llama a la función.
- `ERROR(1001)` a `ERROR(1020)`: cola de errores asíncronos desde que se encendió la potencia (1001 = el más reciente) 📖.

El texto de un código se obtiene con `r.link.GetErrorString(código)` ✅.

### `INRANGE(loc)`: ¿es alcanzable?

Devuelve **0** si el robot puede llegar a `loc`. Si no, devuelve un número cuyos bits dicen por qué ✅:

| Valor del bit | Significado |
|---|---|
| 1, 2, 4, 8, ... 2048 | La articulación 1, 2, 3, 4, ... 12 estaría fuera de su límite. |
| 4096 | Colisión detectada. |
| 8192 | Demasiado cerca (hacia adentro). |
| 16384 | Demasiado lejos. |
| 32768 | Limita un motor, no la articulación. |
| 65536 | Orientación fuera de rango (solo Quattro). |
| 131072 | No se encontró solución cinemática. |

Ejemplos reales del emulador: `INRANGE(TRANS(20,10,10,0,180,180)) = 6`, que es J2 + J3; `INRANGE(TRANS(300,300,300,0,180,180)) = 16388`, que es J3 + demasiado lejos.

`INRANGE` solo acepta **transformaciones**. Con `#PPOINT` da el error -454 ✅. `AceRobot.in_range()` ya traduce los bits a texto.

### Otras funciones

| Función | Qué devuelve | |
|---|---|---|
| `SWITCH(POWER)` | -1 si la alta potencia está encendida, 0 si no. | ✅ |
| `SWITCH(DRY.RUN)` | -1 si está en modo *dry run*: el controlador ejecuta programas pero no mueve el robot. | ✅ (vale 0) |
| `SIG(n)` | Estado de una señal digital. | 📖 |
| `DISTANCE(a, b)` | Distancia entre dos ubicaciones. | ✅ |

# 12. Consola V+ IDLE (`vplus_idle`)

Consola interactiva para escribir V+ directamente, al estilo del intérprete de Python. Tiene colores de sintaxis, autocompletado (`Tab`), historial (`↑`), sugerencias en gris (`→`) y una barra de estado con la posición del robot en vivo. La mascota, Cubo, muestra lo que está pasando.

## Arrancar

```powershell
.\.venv\Scripts\vplus-idle.exe                 # simulador local (no necesita ACE)
.\.venv\Scripts\vplus-idle.exe --ace           # conecta al emulador de ACE al arrancar
.\.venv\Scripts\vplus-idle.exe --ace 1020      # con un port offset fijo
.\.venv\Scripts\vplus-idle.exe --real 192.168.0.10
```

`python -m vplus_idle` es equivalente.

Para usar el emulador, **ACE debe estar abierto con un proyecto en modo emulación online** (la barra amarilla). El emulador lo arranca ACE: sin proyecto online no hay controlador al cual conectarse.

## Dos tipos de líneas

- Lo que **empieza con `/`** lo atiende la consola: conectarse, ver el estado, parar...
- **Todo lo demás es V+** y va al backend activo: el simulador o el controlador.

## Comandos `/`

| Comando | Qué hace |
|---|---|
| `/ace` | Revisa si ACE está abierto, si hay un proyecto en emulación online y qué port offset usa. |
| `/conectar [offset]` | Conecta al emulador. Sin offset, lo detecta de `ACEEmulator.exe`. |
| `/conectar real <IP> [offset]` | Conecta a un robot real. Pide escribir `si` y pone la velocidad en 10 %. |
| `/desconectar` (`/sim`) | Cierra la conexión y vuelve al simulador. |
| `/estado` | Estado del robot (`STATE(1)`), velocidad y posición. |
| `/donde` | Posición cartesiana y articular. |
| `/alcance x y z [yaw pitch roll]` | Si el punto es alcanzable, **sin mover** el robot (`INRANGE`). |
| `/velocidad <1-100>` | Velocidad del monitor. |
| `/potencia on\|off` | Enciende o apaga la alta potencia. |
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
| `EXECUTE programa` | Se espera a que el programa termine y se revisa su error. |
| `.PROGRAM ... .END` | Se guarda en el controlador (con ACE) o en el simulador. |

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

- Con el emulador de ACE 4.8 (offset 1020): conexión, `/estado`, `WHERE`, `/donde`, `STATUS`, `LISTR` y `/alcance` **(probado)**.
- `MOVE` y `EXECUTE` desde la consola: probados con un robot falso en `tests/`; falta confirmarlos en el emulador.

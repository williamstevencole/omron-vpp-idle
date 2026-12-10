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
| `/cargar archivo.v2` / `/guardar archivo.v2` | Programas del simulador. |
| `/ayuda`, `/limpiar`, `/salir` | |

## Cómo se manda V+ al controlador

| Lo que escribes | Lo que pasa |
|---|---|
| Comando de monitor (`WHERE`, `STATUS`, `LISTR state(1)`...) | Se manda tal cual y se muestra la respuesta. |
| `DO <instrucción>` | Se espera a que la tarea 0 termine y se revisa `ERROR(0)`; un movimiento fallido se muestra como error (ver [Cómo funciona](01-como-funciona.md#do-no-espera-a-que-termine-el-movimiento)). |
| Instrucción sin `DO` (`MOVE p2`, `OPENI`...) | Se manda como `DO MOVE p2`. |
| `EXECUTE programa` | Se espera a que el programa termine y se revisa su error. |
| `.PROGRAM ... .END` | Solo en el simulador. Con ACE, los programas se crean en el proyecto (V+ Module) y se corren con `EXECUTE`. |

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

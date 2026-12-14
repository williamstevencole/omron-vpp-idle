# 11. Próximos pasos

Pendientes e ideas, ordenados por prioridad. El estado actual está en [Avance del proyecto](14-avance.md).

## 1. Validar

- **Robot real.** Seguir los pasos de [Robot real](04-robot-real.md): primero solo lectura (`STATUS`, `/estado`, `LISTL`, `/donde`), después `APPRO`/`MOVE`/`DEPART` a una posición guardada al 10 %.
- **Editor en una terminal real.** Solo se probó con un teclado simulado. Revisar que `Ctrl+S`, `Ctrl+Q` y `Ctrl+Z` lleguen en Windows Terminal y en PowerShell.
- **`state(1)`.** El emulador devolvió 3 y luego 4; falta confirmar qué significa el 3 para mostrar bien la etiqueta en `/estado`.

## 2. No perder trabajo

Lo que se guarda con `/programa` queda en la memoria del controlador. Opciones:

- `/exportar <módulo>`: guardar un módulo del controlador en un `.v2` local (versionado en git).
- Investigar si la DLL o la API remota de ACE permiten guardar el proyecto o el disco del controlador.

## 3. Tiempo real

- **Salida en vivo de `EXECUTE`.** `AceRobot.on_output()` ya recibe lo que imprimen los `TYPE` **(probado)**; falta mostrarlo en la consola mientras el programa corre.
- **Programas en otra tarea.** Con `Execute(programa, tarea, ...)` un programa podría correr en la tarea 1: la consola quedaría libre para consultar `WHERE` o `STATUS` mientras tanto y `/parar` detendría esa tarea.

## 4. Comandos nuevos en la consola

| Comando | Qué haría |
|---|---|
| `/puntos` | Tabla de las posiciones guardadas en el controlador (`LISTL`), con un aviso si alguna no es alcanzable |
| `/aqui <nombre>` | Guardar la posición actual (`HERE`) |
| `/ir <nombre>` | `APPRO`, `MOVE` y `DEPART` a una posición guardada en un solo comando |
| `/jog` | Mover con las flechas en pasos de 1, 10 o 50 mm viendo la posición en vivo |
| `/mover x y z`, `/relativo dx dy dz`, `/articular j1..j4` | Moverse sin escribir `TRANS(...)` |
| `/io`, `/senal n on\|off` | Ver y activar entradas y salidas digitales |
| `/error` | El último error con su explicación de [Códigos de error](08-errores.md) |
| `/programa borrar <nombre>` | Borrar un programa (`DeleteP`) |
| `/macro archivo.txt` | Correr una lista de comandos de consola |

También: `Ctrl+R` en el editor para guardar y ejecutar, `Ctrl+F` para buscar, autocompletar con nombres de programas y posiciones del controlador, e historial que se guarde entre sesiones.

## 5. Infraestructura

- GitHub Actions que corra `pytest` en cada push (las pruebas no necesitan ACE).
- `.gitattributes` para los finales de línea.
- Decidir si `robot_cli` se retira cuando la consola tenga `/puntos`. Mientras tanto, que detecte el offset del emulador.

## 6. Más adelante

- **Varios robots.** Hoy solo se mueve el robot 1. Habría que seleccionar el robot de la tarea 0, por ejemplo con `do select robot = N` (📖, no probado).
- **Pinza.** `openi`/`closei` fallaron en el emulador (`ERROR(0) = -2`): hay que configurar una pinza o salidas digitales en ACE y probar `OPEN`, `CLOSE` y `SIGNAL`.
- **Cubo** que reaccione al estado del robot (potencia apagada, fuera de alcance, programa corriendo).
- **Interfaz gráfica o web** sobre `omron_ace`. La API ya permite leer la posición desde otro hilo mientras se mueve.

## Sin depender de la DLL de ACE

Si algún día se necesita correr desde Linux o sin ACE instalado, existe la alternativa clásica: un **programa V+ en el controlador** que abre un socket TCP (`ATTACH`/`FOPEN` con el dispositivo `TCP`, ver `fopen_i` y `fcmnd_i` en `v_langrg.chm`), recibe comandos de texto y ejecuta los movimientos. Python se conectaría con un simple `socket`. A cambio, hay que escribir y cargar ese programa en el controlador.

## Dónde buscar

| Necesito... | Buscar en |
|---|---|
| Una instrucción o función de V+ | `v_langrg.chm` → índice, por ejemplo `APPRO` |
| Un comando de monitor | `v_osrg.chm` |
| Un método de la DLL | `ACE API Reference Manual.chm` → `ActiveVLink` |
| Configuración del controlador, IP, emulador | `ACE Version 4 Users Manual.pdf`, secciones 1-4-1, 4-1 y 7-4 |

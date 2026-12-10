# 11. Próximos pasos

Ideas para ampliar el proyecto, ordenadas más o menos de lo más simple a lo más complejo.

## Pendientes conocidos

- **Probar con un robot real.** Seguir la lista de [Robot real](04-robot-real.md).
- **Botón de parar en el software.** Hoy `do()` bloquea hasta que termina el movimiento. Para poder detenerlo desde la interfaz, habría que esperar en un hilo aparte y exponer un `stop()` que mande `abort 0` (o `panic`).
- **Varios robots.** `--robot N` solo afecta la lectura de posición. Para moverlos habría que seleccionar el robot de la tarea 0, por ejemplo con `do select robot = N` (📖, no probado).
- **Encontrar el offset del emulador automáticamente.** Leer `--portoffset` de la línea de comandos de `ACEEmulator.exe` (ver [emulador](03-emulador.md#el-port-offset)) en lugar de usar 2020 fijo.
- **Pinza.** `openi`/`closei` fallaron en el emulador (`ERROR(0) = -2`). Hay que configurar una pinza o salidas digitales en ACE y luego probar `OPEN`, `CLOSE` y `SIGNAL`.

## Funciones nuevas para el CLI

Cada una son pocas líneas en `AceRobot` (ver [cómo agregar una función](06-api-python.md#agregar-una-función-nueva)):

- `recta x y z`: movimiento en línea recta (`straight=True`).
- `arriba <nombre> d` / `subir d`: `APPRO` y `DEPART` para acercarse y alejarse de un punto.
- `secuencia a b c`: recorrer varios puntos guardados seguidos, o repetirlos N veces.
- `articular j1 j2 j3 j4`: mover por articulaciones.
- `lefty` / `righty`: cambiar la configuración del brazo.
- `pinza abrir|cerrar`.
- `editar <nombre> x y z`: cambiar un punto sin mover el robot (habría que recalcular las articulaciones o guardar solo el `world`).

## Interfaz gráfica

`AceRobot` ya está separado del CLI, así que una interfaz solo tiene que usar la misma clase. Hay dos cosas a considerar:

- **No bloquear la interfaz.** Los movimientos tardan, así que deben correr en un hilo aparte (o con `asyncio.to_thread`) y avisar a la interfaz cuando terminen.
- **Leer la posición en vivo.** Un temporizador que llame `where()` cada 100–200 ms es suficiente. Es una lectura liviana.

Opciones: **Tkinter**, que viene con Python; **PySide6/PyQt**, más completo; o una interfaz web con **FastAPI** + HTML, que también serviría para controlar el robot desde otra máquina.

## Sin depender de la DLL de ACE

Si algún día se necesita correr desde Linux o sin ACE instalado, existe la alternativa clásica: un **programa V+ en el controlador** que abre un socket TCP (`ATTACH`/`FOPEN` con el dispositivo `TCP`, ver `fopen_i` y `fcmnd_i` en `v_langrg.chm`), recibe comandos de texto y ejecuta los movimientos. Python se conectaría con un simple `socket`. A cambio, hay que escribir y cargar ese programa en el controlador, y en el emulador se pierde al cerrar ACE.

## Dónde buscar

| Necesito... | Buscar en |
|---|---|
| Una instrucción o función de V+ | `v_langrg.chm` → índice, por ejemplo `APPRO` |
| Un comando de monitor | `v_osrg.chm` |
| Un método de la DLL | `ACE API Reference Manual.chm` → `ActiveVLink` |
| Configuración del controlador, IP, emulador | `ACE Version 4 Users Manual.pdf`, secciones 1-4-1, 4-1 y 7-4 |

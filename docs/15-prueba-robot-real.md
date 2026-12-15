# 15. Guion de prueba con el robot real

Lista paso a paso para probar **todas** las funciones de la consola con un robot real. Va de menos a más riesgo: primero solo se lee, después se mueve 1 mm, y al final se corren programas. **No te saltes fases:** si algo falla, se anota y se sigue solo cuando se entiende por qué.

Lleva esta hoja impresa o abierta y llena la columna **Resultado** de cada tabla.

> Nada de esto se ha probado con hardware. Cuatro funciones tampoco se probaron en el emulador: el jog continuo, la tabla de `/puntos` (el formato de `LISTL`), `/correr` y la salida en vivo de `TYPE`. Si fallan, copia el texto exacto que salga en pantalla.

## Antes de ir al laboratorio

- [ ] **Si vas con otra PC:** sube los commits (`git push`) y en esa PC haz `git pull` y `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.
- [ ] **ACE instalado** en esa PC (la conexión usa su DLL; no hace falta abrirlo).
- [ ] Las pruebas pasan: `.\.venv\Scripts\python.exe -m pytest -q`.
- [ ] Sabes la **IP del controlador** (ACE: *Connect to Device* → *Detect and Configure Controller*) y la PC está en la **misma subred**.
- [ ] Alguien del laboratorio que conozca el robot está presente.
- [ ] Una terminal de verdad (Windows Terminal o PowerShell), no la de un editor: el jog y los menús lo necesitan.

## Reglas durante toda la prueba

1. **Una persona con la mano en el paro de emergencia** mientras el robot tenga potencia. No es la misma que escribe.
2. **Nadie dentro del área de trabajo.**
3. Antes de cada movimiento, decir en voz alta a dónde va.
4. **Velocidad:** la consola arranca en 10 %. No pasar de 30 % hasta la fase 8.
5. Cómo parar, de más rápido a más lento:

| Forma | Efecto |
|---|---|
| Paro de emergencia físico | Corta la potencia. Siempre funciona |
| `Ctrl+C` mientras algo corre | Manda `PANIC`: para de inmediato |
| `/panico` | `PANIC` |
| `/parar` | `ABORT 0`: termina el movimiento actual y luego para |

## Fase 1. Conectar (sin mover)

```powershell
.\.venv\Scripts\vplus-idle.exe
```

| # | Qué hacer | Qué debe pasar | Resultado |
|---|---|---|---|
| 1.1 | `/conectar` → elegir **Robot real** con las flechas | Pide la IP | |
| 1.2 | Escribir la IP | Pregunta `¿Conectar al robot real en …?` con el cursor en **No** | |
| 1.3 | Enter sin moverse | Cancela | |
| 1.4 | Repetir y elegir **Sí** | `Conectado al ROBOT REAL … (velocidad 10%)`. Cubo con la luz verde | |
| 1.5 | Si avisa que la tarea 0 tiene un programa | Anota cuál. Pregúntale al encargado antes de elegir **Sí** (se pierde dónde iba ese programa) | |

Si no conecta: `ping <IP>`, revisa el firewall (UDP 1992–1997, TCP 1999) y que ACE no tenga tomado el robot. Ver [Solución de problemas](10-solucion-de-problemas.md#no-conecta-a-un-robot-real).

## Fase 2. Leer el estado (sin mover)

| # | Qué hacer | Qué debe pasar | Resultado |
|---|---|---|---|
| 2.1 | `ID` | Modelo del controlador y del robot | |
| 2.2 | `/estado` | Estado, velocidad 10 % y posición | |
| 2.3 | `STATUS` | Tareas del controlador. ¿Hay programas de producción corriendo? Si sí, **detente** y pregunta | |
| 2.4 | `/donde` | Posición cartesiana y articular. **¿Coincide con donde está el robot de verdad?** | |
| 2.5 | Mirar la barra inferior | Muestra `ACE REAL`, la velocidad y X Y Z | |
| 2.6 | `/puntos` | Tabla de posiciones guardadas con ✓/✗. *(No probado en el emulador: si sale vacía o rara, corre `LISTL` y copia la salida)* | |
| 2.7 | `LISTL` | Las mismas posiciones, en texto | |
| 2.8 | `/alcance <x> <y> <z>` con la posición de `/donde` | `Alcanzable` | |
| 2.9 | `/alcance 2000 0 100` | `NO alcanzable: …` | |
| 2.10 | `/programa` | Lista de módulos y programas del robot. **No abras ninguno todavía** | |

## Fase 3. Preparar el robot

| # | Qué hacer | Qué debe pasar | Resultado |
|---|---|---|---|
| 3.1 | `/potencia on` | Puede pedir presionar un botón que parpadea en el panel: presionarlo | |
| 3.2 | `/estado` | Ya no dice "potencia apagada" | |
| 3.3 | Solo si `/estado` dice que no está calibrado: `CALIBRATE` | El robot se mueve un poco por sí solo. **Avisar antes** | |

## Fase 4. Primer movimiento: jog

El panel arranca en **articular**: se elige la articulación con su número y se mueve con `↑`/`↓`. Primero en **pasos** (giros exactos), después en **continuo** (mantener la tecla).

| # | Qué hacer | Qué debe pasar | Resultado |
|---|---|---|---|
| 4.1 | `/jog` | Pregunta `¿Mover el ROBOT REAL con el teclado?` → **Sí**. El panel dice `JOG articular · continuo` y muestra J1…J6 | |
| 4.2 | `M` | Cambia a **pasos**: `paso 1°` | |
| 4.3 | `1` y `↑` una vez | **J1 gira 1°** (la base). El panel dice `J1 +1` | |
| 4.4 | `↓` una vez | J1 vuelve | |
| 4.5 | `2`, `↑`, `↓` | J2 (hombro) ±1° | |
| 4.6 | `3`, `↑`, `↓` | J3 (codo) ±1° | |
| 4.7 | `5`, `+`, `↑`, `↓` | J5 (muñeca) ±5° | |
| 4.8 | `→` y `←` | Cambia de articulación resaltada, sin mover el robot | |
| 4.9 | `M` | Cambia a **continuo**: `velocidad 5 %` | |
| 4.10 | `1`, mantener `↑` 1 segundo y soltar | J1 gira **de forma fluida** mientras está apretada y **para al soltar**. Si sale `Jog continuo no disponible (…)`, anota el mensaje completo; el panel sigue en pasos | |
| 4.11 | Mantener `↓` y apretar `Espacio` | Para de inmediato | |
| 4.12 | `+` y mantener `↑` medio segundo | Más rápido (20 %) | |
| 4.13 | `Tab` | Cambia a **mundo** (X Y Z). Repetir 4.10 con `→`: mueve en X | |
| 4.14 | Mantener una tecla y desconectar el cable de red *(solo si el encargado lo autoriza)* | El robot **para solo** al dejar de recibir la señal | |
| 4.15 | `Esc` | Sale. Muestra la posición y las articulaciones finales | |
| 4.16 | `WHERE` y `DEPARTS 5` | Responden: el robot volvió al control de la consola | |

### Si el jog continuo no mueve el robot

Prueba el comando `JOG` a mano, fuera de `/jog`, para ver el error exacto. Cada `JOG` mueve el robot **0,3 s**, así que el movimiento es corto:

```
V+ ❯ DO DETACH                # suelta el robot de la consola (JOG lo exige)
V+ ❯ JOG (st) 1, 2, 1, 10     # robot 1, modo articular, J1, 10 %: gira 0,3 s
V+ ❯ LISTR st                 # 1 = funcionó; negativo = código de error
V+ ❯ LISTR STATE(3)           # 2 = jog articular activo; 5 = lo ignoró (control de programa)
V+ ❯ JOG 1, 5, 0, 0           # vuelve al modo COMP: SIEMPRE antes de seguir
V+ ❯ DO ATTACH                # la consola vuelve a tomar el robot
```

Con el Viper, `JOG 1, 3, 1, 10` (mundo) respondió sin error, pero el robot no se movió y `STATE(3)` siguió en 5. `LISTR st` dice el motivo.

Anota la respuesta de cada línea. Si `JOG` responde con un error entre asteriscos (`*Robot interlocked*`, `*Robot power off*`, `*COMP mode disabled*`...), ese es el motivo.

## Fase 5. Posiciones guardadas

Se enseñan dos puntos seguros, **p_a** y **p_b**, a unos 50 mm uno del otro y por encima de la mesa. Los usa el programa de la fase 7.

| # | Qué hacer | Qué debe pasar | Resultado |
|---|---|---|---|
| 5.1 | Con `/jog`, llevar el robot a un lugar libre y alto. `Esc` | | |
| 5.2 | `/aqui p_a` | `p_a guardada: …` | |
| 5.3 | `/jog`, `M` (pasos), `2` (10 mm), cinco veces `→` (50 mm). `Esc` | | |
| 5.4 | `/aqui p_b` | `p_b guardada` | |
| 5.5 | `/puntos` | Aparecen p_a y p_b con ✓ | |
| 5.6 | `/subir 30` | Se aleja 30 mm recto hacia arriba | |
| 5.7 | `/ir p_a` | Va a 50 mm encima de p_a y **baja recto**. Mirar que la bajada sea vertical | |
| 5.8 | `/subir` | Sube 50 mm | |
| 5.9 | `/ir p_b 20` | Igual, con 20 mm de aproximación | |
| 5.10 | `/punto prueba_lejos 2000 0 100` | `definida, pero NO es alcanzable` | |
| 5.11 | `/ir prueba_lejos` | `no es alcanzable … No me muevo`. **El robot no se mueve** | |

## Fase 6. V+ directo y errores

| # | Qué hacer | Qué debe pasar | Resultado |
|---|---|---|---|
| 6.1 | `DEPARTS 30` | Sube 30 mm (se manda como `DO DEPARTS 30`) | |
| 6.2 | `MOVE p_a` | Va a p_a con movimiento articular (el camino puede no ser recto) | |
| 6.3 | `MOVES p_b` | Va a p_b en línea recta | |
| 6.4 | `WHERE` | Posición, igual a p_b | |
| 6.5 | `MOVE TRANS(2000,0,100,0,180,0)` | Error en rojo con código (`-610` o parecido). Cubo con ojos en X. **El robot no se mueve** | |
| 6.6 | `FOO` | Error de V+ (comando desconocido) | |

## Fase 7. Programas y tiempo real

| # | Qué hacer | Qué debe pasar | Resultado |
|---|---|---|---|
| 7.1 | `/cargar ejemplos/prueba_real.v2` | Muestra el archivo, pide confirmar → **Sí** → `Programa idle_prueba cargado en el módulo prueba_real` | |
| 7.2 | `/programa idle_prueba` | Confirmar → se abre el editor con el programa. `Ctrl+Q` para salir sin cambios | |
| 7.3 | `EXECUTE idle_prueba` | Confirmar → Cubo animado con la posición en vivo. El robot va 3 veces entre p_a y p_b | |
| 7.4 | Mientras corre 7.3 | Los mensajes `Vuelta 1 de 3…` aparecen **mientras corre**, marcados con `▏` *(no probado en el emulador)* | |
| 7.5 | Al terminar | `Programa idle_prueba terminado.` | |
| 7.6 | `EXECUTE idle_prueba` y a mitad, `Ctrl+C` | `PANIC enviado`: el robot para **de inmediato** | |
| 7.7 | `/estado` y `WHERE` después de 7.6 | La consola sigue funcionando. Si hay que reactivar la potencia, `/potencia on` | |
| 7.8 | `/correr idle_prueba` | Confirmar → el prompt vuelve **enseguida** mientras el robot se mueve *(no probado en el emulador)* | |
| 7.9 | Mientras corre 7.8: `WHERE` y `/puntos` | Responden | |
| 7.10 | Mientras corre 7.8: `MOVE p_a` | Se rechaza: `idle_prueba está corriendo…` | |
| 7.11 | Mientras corre 7.8 | Los `TYPE` aparecen arriba del prompt sin borrar lo que escribes | |
| 7.12 | Al terminar 7.8 | Aviso `Programa idle_prueba terminado` y el robot queda libre: `DEPARTS 10` funciona | |
| 7.13 | `/correr idle_prueba` y `/parar` a mitad | Termina el movimiento actual y para. Luego avisa el fin con un error de "aborted" o similar | |

## Fase 8. Velocidad

| # | Qué hacer | Qué debe pasar | Resultado |
|---|---|---|---|
| 8.1 | `/velocidad 20` | Cambia sin preguntar | |
| 8.2 | `/velocidad 50` | Pregunta `¿Poner el ROBOT REAL al 50%?` → **No** → no cambia | |
| 8.3 | `/estado` | Sigue en 20 % | |
| 8.4 | `EXECUTE idle_prueba` | Se mueve más rápido que en la fase 7. Recordar: el `SPEED 50` del programa se multiplica por el 20 % | |
| 8.5 | `/velocidad 10` | Volver a 10 % | |

## Fase 9. Cerrar y reconectar

| # | Qué hacer | Qué debe pasar | Resultado |
|---|---|---|---|
| 9.1 | `/desconectar` | Vuelve al simulador; la barra dice `SIM` | |
| 9.2 | `/conectar real <IP>` → **Sí** | Conecta otra vez sin problemas (la tarea 0 está libre) | |
| 9.3 | `/salir` | Cubo se despide y la consola cierra **sin errores de .NET** | |
| 9.4 | `.\.venv\Scripts\vplus-idle.exe --real <IP>` | Conecta directo al arrancar | |
| 9.5 | `/salir` | Cierra limpio | |

## Fase 10. Dejar el robot como estaba

- [ ] Llevar el robot a una posición segura (o la que pida el encargado).
- [ ] Borrar lo que creaste, si el encargado lo pide: `DELETEP idle_prueba` y `DELETEL p_a, p_b, prueba_lejos` *(según el manual, no probado)*.
- [ ] `/velocidad` como estaba (anota el valor de la fase 2) y `/potencia off` si así lo encontraste.
- [ ] Lo que se cargó está en la memoria del controlador; si nadie lo guarda, se pierde al reiniciarlo.

## Qué anotar si algo falla

- El **número de la prueba** y el **texto exacto** del error (una captura de pantalla sirve).
- La salida de `STATUS` y `/estado` justo después.
- Si el robot hizo algo distinto de lo esperado: qué hizo y desde qué posición.

Con eso se puede reproducir y corregir. Las pruebas que dicen *(no probado en el emulador)* son las más probables de fallar.

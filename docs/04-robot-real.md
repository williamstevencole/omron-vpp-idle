# 4. Robot real

> **Estado:** probado de punta a punta en el emulador de ACE 4.8 (i4-350L) y, con hardware real, en un Omron **Viper** (6 ejes) y un **SCARA**: conexión, lectura de estado, `/robot` y jog por articulación (pasos y continuo); en el SCARA también el editor V+ y la ejecución de programas. Falta completar el resto del [guion de prueba](15-prueba-robot-real.md). Lo marcado como *(según el manual)* sale de la documentación de Omron.

## Seguridad primero

Un robot industrial puede lastimar a una persona. Antes de mover un robot real desde el código:

- [ ] El área de trabajo está despejada y nadie está dentro de la celda.
- [ ] Tienes el **paro de emergencia** al alcance de la mano y sabes dónde está.
- [ ] Empiezas con **velocidad baja**. El CLI usa 10 % por defecto en modo real.
- [ ] Revisas los puntos con `alcance x y z` **antes** de moverte a ellos.
- [ ] Usas un archivo de puntos **aparte** para el robot real (`points_real.json`). Los puntos del emulador no consideran obstáculos reales.
- [ ] Conoces el comportamiento de `ESTOP` y `PANIC` (ver abajo).

## Pasos para conectarse

### 1. Red

- Conecta la PC a la misma red que el controlador. La PC debe tener una IP en la **misma subred** que el controlador.
- Para averiguar o cambiar la IP del controlador, en ACE usa *Connect to Device* → **Detect and Configure Controller** (sección 4-1-2 del manual de ACE). Ahí aparecen los controladores detectados y se puede cambiar su IP.
- Asegúrate de que el firewall de Windows no bloquee los puertos UDP 1992–1997 ni TCP 1999. Ver la tabla en [Cómo funciona](01-como-funciona.md#puertos-de-red).

### 2. Estado del controlador *(según el manual)*

- **Selector en modo AUTO.** Si el controlador tiene panel frontal (físico o remoto), la llave debe estar en *Automatic*. En *Manual*, algunas operaciones (como `CALIBRATE`) no se procesan.
- **Alta potencia encendida.** El comando `enable power` (o `ENABLE POWER`) pide encender la alta potencia, igual que el botón COMP/PWR del pendant. Según el sistema, el controlador puede exigir además **presionar un botón físico que parpadea** en el panel frontal o en el pendant. Es una medida de seguridad y está bien que sea así. Para ver el estado se usa `listr state(1)` (tabla en [Referencia de V+](07-referencia-vplus.md#state1-estado-del-robot)).
- **Robot calibrado.** Después de encender el sistema, el robot debe calibrarse con el comando `calibrate`. Sin calibrar, cualquier movimiento falla con `-605 Robot not calibrated`. Muchos robots se calibran solos al arrancar.
- **ACE conectado al mismo tiempo.** Según el manual de ACE, si hay otros programas corriendo mientras ACE está conectado, algunas operaciones de ACE fallan. Lo más simple para empezar es **cerrar ACE** cuando uses Python con el robot real. Python no lo necesita abierto.

### 3. Conectar

Hace falta **ACE instalado** en la PC (la conexión usa su DLL), pero no abierto ni con un proyecto. Lo más simple para empezar es cerrarlo.

```powershell
.\.venv\Scripts\vplus-idle.exe
V+ ❯ /conectar
¿A qué te quieres conectar?
   1. Simulación   emulador de ACE: ...
 ❯ 2. Robot real   controlador en la red: ...
 ↑↓ mover · Enter elegir · Esc cancelar
IP del controlador: 192.168.0.10
¿Conectar al robot real en 192.168.0.10?
   1. Sí   arranca al 10 % de velocidad
 ❯ 2. No   cancelar
```

Las opciones se eligen con **↑/↓ y Enter** (o con su número). En las preguntas de sí o no el cursor empieza en **No**: un Enter sin mirar cancela.

O directo: `vplus-idle --real 192.168.0.10`, o `/conectar real 192.168.0.10` dentro de la consola.

Al conectar, la consola:

- Usa el offset 0 (puertos estándar).
- Revisa la tarea 0. Si tiene un programa (por ejemplo, uno de producción pausado), muestra cuál y **pregunta** antes de sacarlo con `KILL 0`. Si contestas que no, no se conecta.
- Toma el robot (`ATTACH`) y pone la velocidad del monitor en **10 %**. Esa velocidad multiplica la de los programas: un `SPEED 20` dentro de un programa queda en 2 %.

En modo real también se pide confirmar `/velocidad` por encima de 30 %, `EXECUTE`, `/programa` y `/cargar`. Ver la tabla en [Consola](12-consola.md#modo-real).

> `robot_cli --real --ip <IP>` sigue funcionando, con 10 % de velocidad y `points_real.json`, pero no tiene estas protecciones.

### 4. Primera prueba recomendada

El guion completo, con todas las funciones y una hoja para anotar resultados, está en [Guion de prueba con el robot real](15-prueba-robot-real.md).

Primero solo lectura:

```
V+ ❯ ID                  # qué controlador y qué robot es
V+ ❯ /estado             # potencia, calibración, velocidad, posición
V+ ❯ STATUS              # qué tareas corren
V+ ❯ /robot              # ¿las articulaciones coinciden con el robot de verdad?
V+ ❯ /puntos             # las posiciones que el robot ya tiene guardadas, y si son alcanzables
```

Si el robot ya tiene posiciones guardadas (`pick`, `place`...), la forma más segura de moverse es ir a una de ellas acercándose por arriba:

```
V+ ❯ /ir pick            # APPRO pick, 50 (queda 50 mm encima) y MOVES pick (baja recto)
V+ ❯ DEPARTS 50          # se aleja recto
```

`/ir` revisa con `INRANGE` que la posición sea alcanzable antes de moverse. Para ajustes finos, `/jog` mueve con las flechas en pasos de 1 o 10 mm (con el robot real no se ofrece el de 50 mm).

Después preparar el robot y hacer un movimiento mínimo:

```
V+ ❯ /potencia on        # puede pedir presionar un botón que parpadea en el panel
V+ ❯ CALIBRATE           # solo si /estado dice que no está calibrado
V+ ❯ /alcance <x> <y> <z>          # un punto a pocos mm de la posición actual
V+ ❯ MOVE TRANS(<x>,<y>,<z>,0,180,180)
```

Si todo eso funciona, sigue con movimientos más grandes, siempre a velocidad baja.

## Detener el robot

| Cómo | Efecto |
|---|---|
| **Botón de paro de emergencia físico** | Siempre es la primera opción. |
| `/panico` o **`Ctrl+C`** mientras algo corre | `PANIC`: detiene todos los robots de inmediato **sin apagar** la alta potencia *(según el manual)*. En modo real, `Ctrl+C` manda `PANIC`. |
| `ESTOP` | Paro de emergencia por software: detiene y **apaga** la alta potencia *(según el manual)*. |
| `/parar` | `ABORT 0`: termina el programa de la tarea 0. El robot se detiene al terminar el movimiento actual *(según el manual)*. |

> Mientras un movimiento corre, la consola sigue leyendo el teclado, así que `Ctrl+C` llega. Aun así, el paro físico es lo único que no depende de la red ni del software.

## Qué puede salir distinto que en el emulador

- Errores físicos: `-604 Robot power off`, `-605 Robot not calibrated`, `-607 No air pressure`, `-640 E-STOP from robot`, `-1007 Motor stalled`... Ver [Códigos de error](08-errores.md).
- El robot puede ser otro modelo, con otro espacio de trabajo y otro número de articulaciones. Revisa con `v+ id` qué robot es, y con `alcance` cuál es su espacio de trabajo.
- Si el controlador tiene varios robots: hoy `--robot N` solo cambia **de qué robot se lee la posición**. Los movimientos van al robot que tiene seleccionado el monitor (`SELECT`). Soportar varios robots está pendiente (ver [Próximos pasos](11-proximos-pasos.md)).

# 4. Robot real

> **Estado:** todo el código se probó solo en el emulador. Con un robot real debería funcionar igual, porque se usa la misma DLL y el mismo protocolo que usa ACE. Aun así, **todavía no se probó con hardware**. Lo marcado como *(según el manual)* sale de la documentación de Omron.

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

```bash
.venv/Scripts/python.exe -m robot_cli --real --ip <IP_DEL_CONTROLADOR>
```

Con `--real`, el CLI hace esto:

- Usa `--offset 0` (puertos estándar).
- Pone la velocidad en **10 %**. Se puede cambiar con `--velocidad`.
- Usa `points_real.json` para los puntos.
- Pide escribir `si` antes de conectarse, como confirmación de seguridad.

### 4. Primera prueba recomendada

```
robot> donde                  # ¿lee bien la posición?
robot> v+ status              # ¿qué tareas corren? ¿power on?
robot> v+ listr state(1)      # 7 = bajo control de programa / 8 = sin calibrar / 2 = esperando power
robot> alcance <x> <y> <z>    # un punto cercano a donde está ahora
robot> rel 0 0 10             # moverse 10 mm hacia arriba, nada más
```

Si todo eso funciona, sigue con movimientos más grandes, siempre a velocidad baja.

## Detener el robot

| Cómo | Efecto |
|---|---|
| **Botón de paro de emergencia físico** | Siempre es la primera opción. |
| `v+ panic` | Detiene todos los robots de inmediato **sin apagar** la alta potencia *(según el manual)*. |
| `v+ estop` | Para de emergencia por software: detiene y **apaga** la alta potencia *(según el manual)*. |
| `v+ abort 0` | Termina el programa de la tarea 0. El robot se detiene al terminar el movimiento actual *(según el manual)*. |
| `Ctrl+C` en el CLI | Cierra el CLI, pero **no detiene** un movimiento que ya se mandó. |

> Mientras el CLI espera a que termine un movimiento, no lee el teclado. Por ahora **no hay un botón de "parar" en el software**. Usa el paro físico.

## Qué puede salir distinto que en el emulador

- Errores físicos: `-604 Robot power off`, `-605 Robot not calibrated`, `-607 No air pressure`, `-640 E-STOP from robot`, `-1007 Motor stalled`... Ver [Códigos de error](08-errores.md).
- El robot puede ser otro modelo, con otro espacio de trabajo y otro número de articulaciones. Revisa con `v+ id` qué robot es, y con `alcance` cuál es su espacio de trabajo.
- Si el controlador tiene varios robots: hoy `--robot N` solo cambia **de qué robot se lee la posición**. Los movimientos van al robot que tiene seleccionado el monitor (`SELECT`). Soportar varios robots está pendiente (ver [Próximos pasos](11-proximos-pasos.md)).

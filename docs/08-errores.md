# 8. Códigos de error de V+

Los errores de V+ son números negativos. Los mensajes de esta tabla salen del propio controlador (`link.GetErrorString(código)`). La columna "Qué hacer" es una guía propia.

Para ver el texto de cualquier código:

```python
r.link.GetErrorString(-610)    # 'Location out of range'
```

## Los que ya aparecieron en este proyecto

| Código | Mensaje | Qué significa | Qué hacer |
|---|---|---|---|
| **-601** | Robot not attached to this program | La tarea 0 no tiene el robot tomado. | `do attach`. `AceRobot()` lo hace al conectar. |
| **-311** | Invalid when program task active | Se mandó un `DO` mientras la tarea 0 seguía ocupada. | Esperar con `wait_idle()`. `do()` ya lo hace. |
| **-454** | Missing argument | Faltan parámetros en la expresión o se usó un tipo incorrecto. Por ejemplo, `INRANGE(#PPOINT(...))`. | Revisar la sintaxis en los `.chm`. |
| **-610** | Location out of range | El punto está fuera del espacio de trabajo con cualquier configuración del brazo. | Revisar con `alcance x y z`. Ver [i4-350L](09-robot-i4-350L.md). |
| **-1002** | Position out of range Jt *N* | La articulación *N* tendría que pasar su límite. Por ejemplo, Z negativo (J3) o un punto pegado a la base (J2). | Igual que -610. `AceRobot` agrega el número de articulación desde `ERROR(0,1)`. |

## Programas y tareas

| Código | Mensaje |
|---|---|
| -301 | No program specified |
| -311 | Invalid when program task active |
| -312 | Can't start while program running |
| -401 | Undefined value |
| -403 | Illegal assignment |
| -404 | Illegal array index |
| -406 | Undefined program or variable name |
| -407 | Invalid argument |
| -414 | Can't mix MC & program instructions |
| -416 | String variable overflow |
| -453 | Ambiguous name |
| -454 | Missing argument |

## Robot y movimiento

| Código | Mensaje | Nota |
|---|---|---|
| -425 | Calibration program not loaded | |
| -601 | Robot not attached to this program | Ver arriba. |
| -602 | Robot already attached to program | Otra tarea tiene el robot. |
| -603 | COMP mode disabled | El robot quedó en modo manual, por ejemplo después de un `JOG` o del pendant. |
| -604 | Robot power off | Encender la alta potencia. |
| -605 | Robot not calibrated | `calibrate`. |
| -607 | No air pressure | Solo en robots reales con neumática. |
| -608 | E-STOP 1 detected by CPU | Paro de emergencia. |
| -609 | Illegal joint number | |
| -610 | Location out of range | Ver arriba. |
| -611 | Must use straight-line motion | |
| -612 | Straight-line motion can't alter configuration | `MOVES` no puede cambiar entre *lefty* y *righty*. Usar `MOVE`. |
| -613 | Illegal motion from here | |
| -618 | Location too close | Demasiado cerca de la base. |
| -621 | Robot interlocked | El robot está en uso en otro modo; por ejemplo, `JOG` con el robot *attached*. |
| -623 | Stop-on-force triggered | |
| -624 | Force protect limit exceeded | |
| -633 | PANIC command | Alguien ejecutó `PANIC`. |
| -635 | Cartesian control of robot not possible | |
| -639 | Manual brake release | |
| -640 | E-STOP from robot | Paro de emergencia del robot. |

## Servo y hardware (-1000 a -1199)

En el rango -1000 a -1099, `ERROR(0, 1)` dice qué articulaciones o motores están involucrados.

| Código | Mensaje |
|---|---|
| -1001 | Invalid servo error |
| -1002 | Position out of range Jt |
| -1003 | Time-out nulling errors |
| -1004 | No zero index Mtr |
| -1006 | Soft envelope error |
| -1007 | Motor stalled |
| -1008 | Encoder quadrature error Mtr |
| -1009 | Timeout enabling amplifier |
| -1014 | [Fatal] Initialization failure |
| -1016 | Motor overheating |
| -1018 | Motor amplifier fault |
| -1021 | Duty-cycle exceeded |
| -1022 | Skew envelope error |
| -1025 | Encoder fault |
| -1027 | Hard envelope error |
| -1101 | [Fatal] Servo process dead |
| -1104 | [Fatal] Servo dead |
| -1105 | Motor startup failure |
| -1106 | Calibration sensor failure |
| -1111 | E-STOP from MMSP |

Los errores de hardware (motor, encoder, amplificador, envelope) **no deberían aparecer en el emulador**. En un robot real, anota el código y revisa el manual del robot antes de volver a encender.

## Cuando `GetErrorString` no conoce el código

En el emulador, `do openi` dejó `ERROR(0) = -2` y `GetErrorString(-2)` devolvió `Unknown error code`. Es probable que el emulador no tenga pinza configurada. Si aparece un código desconocido, prueba la misma instrucción en la *Monitor Window* de ACE: ahí a veces se ve un mensaje más completo.

# 6. API de Python (`omron_ace`)

## Uso básico

```python
from omron_ace import AceRobot, VPlusError

with AceRobot() as r:                         # emulador: 127.0.0.1, offset 2020
    print(r.where())                          # (x, y, z, yaw, pitch, roll)
    print(r.joints())                         # (j1, j2, j3, j4)
    r.speed(30)
    r.move(250, 0, 150)                       # movimiento articulado (MOVE)
    r.move(300, 50, 150, straight=True)       # línea recta (MOVES)
    r.move_joints(-44.4, 88.8, 92.5, 44.4)    # a ángulos articulares
    print(r.in_range(20, 10, 10))             # ['articulacion 2 en su limite', ...]
    try:
        r.move(2000, 0, 100)
    except VPlusError as e:
        print("no se pudo:", e)               # ... -610 Location out of range
```

Robot real:

```python
with AceRobot(ip="192.168.0.10", port_offset=0) as r:
    ...
```

## Referencia de `AceRobot`

| Método | Qué hace |
|---|---|
| `AceRobot(ip="127.0.0.1", port_offset=2020, robot=1)` | Abre la conexión ActiveV y ejecuta `do attach`. |
| `command(texto) -> str` | Manda un comando de monitor V+ y devuelve lo que imprime. Lanza `VPlusError` si el controlador lo rechaza (código de retorno negativo). |
| `eval(expr) -> float` | Evalúa una expresión numérica de V+ con `listr`, por ejemplo `r.eval("state(1)")`. |
| `do(instrucción, timeout=60)` | Ejecuta una instrucción de programa con `DO`, **espera** a que termine y lanza `VPlusError` si falló. Es la base de todos los movimientos. |
| `wait_idle(timeout=30)` | Espera a que la tarea 0 quede inactiva (`task(1,0) == 0`). |
| `where() -> tuple` | Posición cartesiana `(x, y, z, yaw, pitch, roll)`, en mm y grados. |
| `joints() -> tuple` | Posición articular. En un SCARA: J1, J2 y J4 en grados, J3 (eje Z) en mm. |
| `in_range(x, y, z, yaw=0, pitch=180, roll=180) -> list[str]` | Usa `INRANGE` para decir si el punto es alcanzable **sin moverse**. La lista vacía significa que sí. |
| `move(x, y, z, yaw=0, pitch=180, roll=180, straight=False)` | `MOVE` (o `MOVES` si `straight=True`) a `TRANS(...)`. Devuelve la posición final. |
| `move_joints(*j)` | `MOVE #PPOINT(j1, j2, ...)`. Devuelve las articulaciones finales. |
| `speed(pct)` | Velocidad del monitor (1–100). |
| `close()` | Cierra la conexión. Con `with` se llama sola. |

`VPlusError` trae el texto de la instrucción, el código y el mensaje del controlador. En errores de servo (-1000 a -1099) también incluye las articulaciones involucradas.

## Agregar una función nueva

Casi cualquier cosa que se pueda escribir en la *Monitor Window* de ACE se puede agregar en una o dos líneas:

```python
# Instrucción de programa (mueve, abre la pinza, etc.) -> self.do(...)
def approach(self, x, y, z, dist, yaw=0, pitch=180, roll=180):
    """Se acerca a un punto quedando 'dist' mm antes, sobre el eje Z de la herramienta."""
    self.do(f"appro trans({x},{y},{z},{yaw},{pitch},{roll}), {dist}")

def depart(self, dist):
    self.do(f"depart {dist}")

def open_gripper(self):
    self.do("openi")      # abre la pinza al terminar el movimiento actual

# Comando de monitor -> self.command(...)
def status(self):
    return self.command("status")

# Función numérica -> self.eval(...)
def power_on(self):
    return self.eval("switch(power)") != 0
```

Hay dos reglas:

1. Las **instrucciones de programa** (`MOVE`, `APPRO`, `OPEN`, `SIGNAL`, ...) van con `self.do(...)`, que espera y revisa errores. Si se mandan con `command("do ...")`, no se espera ni se detectan los errores.
2. Para cada comando nuevo, pruébalo primero a mano con `v+ ...` en el CLI o en la Monitor Window de ACE.

Las instrucciones disponibles están en [Referencia de V+](07-referencia-vplus.md).

## Otros métodos de `ActiveVLink`

`r.link` es el objeto `ActiveVLink` de la DLL. Además de lo que usa `AceRobot`, tiene muchos métodos más. Esta es una selección de la *ACE API Reference Manual* (`Ace.Communication.Services.Link.ActiveVLink`):

| Método | Descripción (según la referencia) | ¿Probado? |
|---|---|---|
| `SendString(cmd, "") -> (rc, salida)` | Manda un comando de monitor. | Sí |
| `WhereWorld(robot)`, `WhereJoint(robot)` | Posición actual. | Sí |
| `GetErrorString(código)` | Texto de un código de error. | Sí |
| `IsEmulator()` | `True` si es el emulador. | Sí |
| `Evaluate(expr)` | Evalúa una expresión V+ y devuelve texto. | No |
| `Status()` | Estado de las tareas como objetos `VPStatus`. | No |
| `Move(VpTransform)`, `Moves(...)`, `JMove(VpPrecisionPoint)` | Movimientos. Según la referencia, usan `SendString` por dentro y **no detectan errores**. Por eso se usa `do()`. | No |
| `Execute(programa, tarea, timeout)` | Ejecuta un programa V+ cargado en el controlador. | No |
| `Abort(...)`, `Kill(...)` | Detener o limpiar una tarea. | No |
| `Load(...)`, `SendProgram(...)` | Cargar programas V+ al controlador. | No |
| `SetL(...)`, `ListL(...)` | Escribir y leer variables de ubicación de V+. | No |
| `Signal(...)`, `IO(...)` | Entradas y salidas digitales. | No |
| `Calibrate()`, `Speed(...)`, `Id()` | Calibrar, velocidad e identificación. | No |
| `Jog(...)`, `JogTo(...)` | Mover en modo jog. | No |

Para ver las firmas exactas desde Python:

```python
for m in r.link.GetType().GetMethods():
    print(m)
```

O abre `ACE API Reference Manual.chm` y busca `ActiveVLink`.

## Detalles técnicos

- `pythonnet.load("netfx")` se tiene que llamar **antes** de `import clr`. ACE es .NET Framework, no .NET Core.
- pythonnet encuentra las DLL porque `omron_ace/robot.py` agrega las carpetas de ACE a `sys.path`. Importar `omron_ace` no carga pythonnet: se carga recién al pedir `AceRobot`.
- Los parámetros `out` de .NET vuelven como una tupla en Python: `rc, salida = link.SendString(cmd, "")`.
- **No uses PowerShell para cargar la DLL** con un manejador `AssemblyResolve` escrito en PowerShell. ActiveVLink dispara eventos en otros hilos y el proceso muere con `StackOverflowException` **(probado)**. Python con pythonnet no tiene ese problema.

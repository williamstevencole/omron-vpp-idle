# 10. Solución de problemas

## Al correr los scripts

### `bash: ..venvScriptspython.exe: command not found`

Estás en bash (Git Bash o MSYS2 UCRT64) y usaste barras invertidas. Usa `/`:

```bash
.venv/Scripts/vplus-idle.exe
```

Si el error muestra caracteres raros al inicio (como `$'\302\226...'`), se coló un carácter invisible al copiar y pegar. Escribe el comando a mano.

### `ModuleNotFoundError: No module named 'pythonnet'` / `'clr'`

No se está usando el venv, o falta instalar las dependencias:

```bash
.venv/Scripts/python.exe -m pip install -r requirements.txt
```

### `FileNotFoundException` / no encuentra `Ace.Communication`

No se encontró `Ace.Communication.dll` en ninguna instalación de ACE (`C:\Program Files\OMRON\ACE *\bin`). Instala Omron ACE o define la variable de entorno `ACE_BIN` con la carpeta `bin` de tu instalación.

## Al conectar

### No conecta al emulador o se queda esperando

1. ¿ACE está abierto y **online** con el controlador emulado (barra amarilla)?
2. ¿El *port offset* es el correcto? Puede cambiar. Ver [cómo encontrarlo](03-emulador.md#el-port-offset).
3. ¿Hay más de un emulador corriendo? Cada uno tiene su propio offset.
4. ¿Pasaron más de 2 horas sin licencia? Reinicia ACE.

### No conecta a un robot real

- Haz `ping <IP>` al controlador.
- La PC tiene que estar en la misma subred.
- Revisa el firewall: los puertos UDP 1992–1997 y TCP 1999 no deben estar bloqueados.
- El offset de un robot real es `0`. `/conectar` → `2` (o `/conectar real <IP>`) ya lo usa por defecto; en `robot_cli`, `--real` también.
- Si dice que ACE no está instalado: la conexión usa su DLL aunque ACE no esté abierto. Instálalo o define `ACE_BIN`.

## Al mover

### No se mueve y no da error

Esto pasaba con `SendString("do move ...")` directo: `SendString` devuelve éxito aunque el movimiento falle. Usa siempre `r.do(...)` o `r.move(...)`, que revisan `ERROR(0)`.

### `/conectar` tarda 15 s y dice que el controlador no respondió

Pasaba cuando un programa con `ATTACH` (por ejemplo, un ciclo `WHILE 1`) se detenía con `ABORT`: queda en la pila de la tarea 0, conserva el robot y el `do attach` de la conexión se queda esperando **(probado)**. Ahora `AceRobot` saca ese programa con `KILL 0` antes de tomar el robot, y la consola lo hace también al terminar cada `EXECUTE`. Si el robot lo tiene un programa que **sí** está corriendo (en ACE o en otra consola), la conexión falla en 5 s con un mensaje claro: revisa con `STATUS` y detenlo.

### `-601 Robot not attached to this program`

La tarea 0 no tiene el robot. `AceRobot()` ejecuta `do attach` al conectar. Si aparece después, puede que ACE u otro programa haya tomado el robot. Ejecuta `v+ status` para ver qué tareas están corriendo.

### `-311 Invalid when program task active`

Se mandó un `DO` mientras otro seguía en ejecución. `do()` espera automáticamente. Si usas `command("do ...")` directamente, llama a `wait_idle()` antes del siguiente.

### `-610` / `-1002 Position out of range Jt N`

El punto está fuera del alcance. Revísalo con `/alcance x y z` (o `alcance x y z` en `robot_cli`) y consulta el [espacio de trabajo](09-robot-i4-350L.md#espacio-de-trabajo-medido). Lo más común es usar un Z negativo, que en este robot debe estar entre 62.5 y 242.5, o un punto muy cerca de la base.

### `-605 Robot not calibrated` / `-604 Robot power off`

Solo en robots reales. Ver [Robot real](04-robot-real.md#2-estado-del-controlador-según-el-manual).

### `TimeoutError: el movimiento no termino a tiempo`

La tarea 0 siguió ejecutando más de 60 s. Puede ser una velocidad muy baja con un movimiento muy largo, o un `DO` que quedó esperando algo. Por ejemplo, un `do attach` cuando otra tarea tiene el robot. Revisa con `v+ status` y, si hace falta, ejecuta `v+ abort 0`.

## Al desarrollar

### `StackOverflowException` en PowerShell

Ocurre al cargar `Ace.Communication.dll` en PowerShell con un manejador `AssemblyResolve` escrito en PowerShell: la DLL dispara eventos en otros hilos. Usa Python con pythonnet, o escribe el manejador en C# (`Add-Type`).

### Llamar `Where()` sin argumentos tumba el proceso

En las pruebas, `link.Where()` sin parámetros terminó en `StackOverflowException`. Usa `WhereWorld(robot)` y `WhereJoint(robot)`.

# 3. Robot simulado (emulador de ACE)

## Qué es el emulador

ACE tiene un **modo de emulación** que corre un controlador eV+ virtual en la PC (`ACEEmulator.exe`), con su robot. El robot se ve en el *3D Visualizer* de ACE. Para el controlador, y para este proyecto, se comporta igual que uno real: mismos comandos, mismos errores y mismos límites del robot.

Datos del manual de ACE (sección 1-4-1) que conviene saber:

- **Sin licencia**, el modo emulación funciona completo durante **2 horas**. Después hay que reiniciar ACE.
- El sistema de archivos del controlador emulado es **temporal** y se borra al cerrar ACE. Cualquier programa V+ que se cargue ahí se pierde. Los puntos de este proyecto no se pierden, porque se guardan en la PC (`points_sim.json`).
- Las entradas digitales se simulan desde la ventana *Digital I/O* de ACE.

## Pasos para conectarse

1. Abre ACE y crea o abre un proyecto en **modo emulación**, con un controlador y un robot. En la pantalla de inicio, *Connect to Device* crea un *Auto Connect Project*.
2. Comprueba que ACE esté **online** con el controlador: aparece una barra amarilla bajo la barra de herramientas.
3. Corre el CLI:

   ```bash
   .venv/Scripts/python.exe -m robot_cli
   ```

   Equivale a `--sim --ip 127.0.0.1 --offset 2020`.

## El *port offset*

El emulador no usa los puertos estándar de un controlador. Usa esos mismos puertos **más un offset**, y `OpenEthernet` necesita saber cuál es. En la PC donde se desarrolló esto era **2020**, pero **puede cambiar** si ACE crea otro emulador o si hay varios a la vez.

Para ver el offset del emulador que está corriendo:

```powershell
(Get-CimInstance Win32_Process -Filter "Name='ACEEmulator.exe'").CommandLine
```

En la salida busca `portoffset=NNNN` y pásalo al CLI. En ACE 4.8 aparece sin guiones, por ejemplo `... ACEEmulator.exe silent=yes com=0 portoffset=1020 root=...`. En otra PC el offset fue **1020**, no 2020: no lo des por fijo. La consola `vplus_idle` lo detecta sola con `/ace` y `/conectar`.

```bash
.venv/Scripts/python.exe -m robot_cli --offset NNNN
```

Para ver qué puertos tiene abiertos:

```powershell
Get-NetTCPConnection -State Listen | Where-Object { (Get-Process -Id $_.OwningProcess).ProcessName -eq 'ACEEmulator' }
```

## ACE y Python al mismo tiempo

En el emulador, ACE y Python pueden estar conectados al mismo controlador a la vez sin problema **(probado)**. ACE tiene sus programas en las tareas 25 a 27, y Python usa la tarea 0. Los movimientos que manda Python se ven en el 3D Visualizer de ACE.

## Probar comandos a mano

ACE tiene una **Monitor Window** (sección 7-4 del manual de ACE). Es una terminal donde se escriben los mismos comandos que manda este proyecto (`where`, `status`, `do move ...`). Sirve para experimentar antes de agregar algo al código. Desde el CLI se puede hacer lo mismo con `v+ <comando>`.

## Diferencias con un robot real

- En el emulador, la alta potencia ya está encendida y el robot ya está calibrado. En uno real puede que no. Ver [Robot real](04-robot-real.md).
- No existen paros de emergencia, presión de aire ni sensores físicos, así que errores como `-607 No air pressure` o `-640 E-STOP from robot` no aparecen.
- El robot no choca con nada que no esté modelado en ACE.

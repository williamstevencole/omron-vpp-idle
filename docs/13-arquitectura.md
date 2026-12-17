# 13. Arquitectura

## Organización

```
omron-vpp-idle/
├── pyproject.toml            El paquete: dependencias y comandos (vplus-idle, robot-cli)
├── requirements.txt          Atajo: instala el paquete en modo editable con [ace]
├── src/
│   ├── omron_ace/            API: hablar con controladores eV+ por ACE (sin interfaz)
│   │   ├── robot.py          AceRobot: lo único que carga pythonnet y la DLL
│   │   ├── errores.py        VPlusError
│   │   ├── vplus.py          Constantes de V+: STATE(1), INRANGE, instrucciones
│   │   ├── programas.py      Texto de programas y módulos (MDIRECTORY, ListP, plantilla)
│   │   ├── posiciones.py     Posiciones guardadas (lee LISTL)
│   │   └── emulador.py       Detección de ACE y del port offset del emulador
│   ├── robot_cli/            CLI de puntos guardados
│   │   ├── __main__.py       Argumentos, conexión y bucle
│   │   ├── comandos.py       Lo que hace cada línea (guardar, ir, mover...)
│   │   └── puntos.py         Archivo JSON de puntos
│   └── vplus_idle/           Consola V+ IDLE
│       ├── __main__.py       Argumentos (--ace, --real, --version); comandos aceidle y vplus-idle
│       ├── actualizacion.py  Versiones nuevas en GitHub Releases: consultar, descargar, verificar SHA-256, instalar
│       ├── lenguaje.py       Palabras clave y colores de V+
│       ├── paleta.py         Todos los colores: pantalla, editor y Cubo (ningún otro archivo escribe un #rrggbb)
│       ├── vistas.py         El contrato Vista (jog, editor en el área de la pantalla) y EstadoBanda (lo que dice la franja)
│       ├── consola/          La interfaz
│       │   ├── app.py        El bucle: leer → decidir → mostrar
│       │   ├── formato.py    Cómo se ven la línea escrita y el resultado de V+ (números en ámbar, pinza)
│       │   ├── bienvenida.py El banner del arranque, con Cubo saludando
│       │   ├── comandos/     Los comandos /, un archivo por tema
│       │   │   ├── base.py       Registro con decorador (args y grupo de /ayuda) y ejecutar_comando
│       │   │   ├── ayuda.py      /ayuda, /limpiar
│       │   │   ├── conexion.py   /ace, /conectar, /desconectar
│       │   │   ├── robot.py      /robot, /estado, /alcance, /velocidad, /potencia, /parar, /panico
│       │   │   ├── programas.py  /programa, /cargar, /guardar, /correr
│       │   │   ├── movimiento.py /puntos, /aqui, /punto, /ir, /jog
│       │   │   └── actualizar.py /actualizar y el aviso de versión nueva al arrancar
│       │   ├── pantalla.py   Pantalla completa: franja, salida y prompt (70 %) y panel lateral (30 %); los comandos corren en un hilo
│       │   ├── salida.py     Búfer de lo impreso con rich: se vuelve a acomodar al ancho de la salida
│       │   ├── dialogos.py   Lo que el hilo de trabajo pide: elegir(), preguntar() y en_area(vista)
│       │   ├── recuadro.py   El recuadro del prompt y su texto gris
│       │   ├── banda.py      Franja fija de arriba: Cubo, qué está pasando y la torre de luces
│       │   ├── lateral.py    Panel lateral con el robot en vivo y sus articulaciones con límites
│       │   ├── ficha.py      Ficha del robot (/robot)
│       │   ├── articulaciones.py  Cómo se muestra una articulación (valor, límites, fuera de rango, regla): panel, jog y ficha
│       │   ├── jog/          Jog: mover el robot con el teclado (una vista del área)
│       │   │   ├── area.py       La vista Jog: arma las piezas y cumple el contrato Vista
│       │   │   ├── errores.py    Cómo se muestra un error del robot en el jog
│       │   │   ├── niveles.py    Sistema, modo y nivel (velocidad o paso) y cómo se cambian
│       │   │   ├── continuo.py   Jog continuo: la tecla apretada, el hilo de tick() y el candado
│       │   │   ├── pasos.py      Modo pasos: un movimiento corto por pulsación
│       │   │   ├── teclas.py     Qué hace cada tecla y los nombres de los ejes
│       │   │   ├── vista.py      El dibujo del área: selectores, estado y pie
│       │   │   └── filas.py      Una fila por articulación (con su regla) o por eje de mundo
│       │   ├── ejecucion.py  Correr V+ en un hilo, animación y Ctrl+C
│       │   ├── completado.py Autocompletado y menú de comandos al escribir /
│       │   ├── selector.py   Menú de opciones con flechas (Sí / No, a qué conectarse)
│       │   └── estilos.py    Estilos de la pantalla, el prompt, el menú y el jog (con los colores de paleta.py)
│       ├── editor/           Editor de programas a pantalla completa (/programa): editor.py la lógica, vista.py el dibujo
│       ├── backends/         A quién se mandan las líneas de V+
│       │   ├── base.py       Resultado, Capacidad, el contrato Backend y BackendBase (sus valores por defecto)
│       │   ├── fabrica.py    Cómo se arma cada backend (simulador, emulador, robot real)
│       │   ├── ace/          BackendAce: el controlador por omron_ace
│       │   │   ├── backend.py    Conexión, comandos, programas y posiciones
│       │   │   ├── conexion.py   Cargar la DLL y conectar sin colgarse
│       │   │   ├── lectura.py    Lo que se lee en segundo plano y la salud del enlace
│       │   │   └── jog.py        Jog continuo (idle.jog) y en pasos
│       │   └── simulador/    Intérprete local de V+ y sus expresiones
│       └── mascota/          Cubo
│           ├── sprites.py    Datos: ojos, ánimos, brazos, pinza
│           └── cubo.py       Arma el dibujo con esos datos
├── tests/                    pytest, con un robot falso (no necesita ACE)
├── ejemplos/                 demo_move.py, ejemplo.v2, prueba_real.v2
├── empaquetado/              Instalador de Windows (docs/16-instalador.md)
│   ├── construir.ps1         Pruebas → PyInstaller → Inno Setup, en un solo paso
│   ├── vplus-idle.spec       PyInstaller: la app en modo carpeta, con su Python
│   ├── vplus_idle_app.py     Punto de entrada del ejecutable (fuerza UTF-8)
│   ├── instalador.iss        Inno Setup: instalación por usuario, accesos directos, aviso si falta ACE
│   └── icono.py              Genera vplus-idle.ico (Cubo) con los colores de paleta.py
├── .github/workflows/        pruebas.yml (cada push) e instalador.yml (tag v* → Releases)
└── docs/
```

## Reglas

1. **Las dependencias van en una sola dirección:** `vplus_idle` → `omron_ace` ← `robot_cli`. `omron_ace` no importa nada de las interfaces. Así se puede escribir otra interfaz (gráfica, web) sin tocar la API.
2. **Solo `omron_ace/robot.py` carga pythonnet y la DLL.** El resto se importa sin ACE, para que el simulador y las pruebas funcionen en cualquier PC. Por eso `BackendAce` importa `omron_ace.robot` recién al conectar.
3. **La consola no sabe a quién le habla.** Todo backend cumple `backends.base.Backend` (lo más fácil: heredar de `BackendBase`) y la consola lo pide a `backends.fabrica`. Nunca pregunta de qué clase es: lo que un backend sabe hacer además de `ejecutar(linea) -> Resultado` lo dice en `capacidades` (`Capacidad.FONDO`, `Capacidad.PANICO`...). `estado_corto()` y `ficha()` se llaman varias veces por segundo para el panel lateral, así que no deben consultar al controlador: usan valores en caché.
4. **Un archivo, una responsabilidad.** Si un archivo pasa de ~300 líneas o mezcla dos temas, es momento de dividirlo.

## Cómo extender

| Quiero... | Dónde |
|---|---|
| Un comando `/` nuevo | Una función con `@comando(...)` en el archivo de su tema en `vplus_idle/consola/comandos/` (uno nuevo se importa en su `__init__.py`). La ayuda y el autocompletado se actualizan solos. |
| Otra función del robot | Un método en `omron_ace/robot.py` (ver [API de Python](06-api-python.md#agregar-una-función-nueva)) y, si hace falta, un método en `BackendAce`. |
| Otro destino para los comandos (otro controlador, un socket...) | Una clase en `vplus_idle/backends/` que herede de `BackendBase`, declare sus `capacidades` y se arme en `fabrica.py`. |
| Más V+ en el simulador | `backends/simulador/interprete.py` (`_despachar` para el monitor, `_instruccion` para programas). |
| Un ánimo o pose nueva de Cubo | `vplus_idle/mascota/sprites.py` (y su `Tono` en `vplus_idle/paleta.py`). |
| Otra vista en el área de la pantalla (como el jog o el editor) | Una clase que cumpla `vplus_idle/vistas.Vista` (su `banda()` devuelve un `EstadoBanda`); se abre con `idle.en_area(vista)`. |
| Un color | `vplus_idle/paleta.py`, con nombre; los demás archivos lo importan de ahí. |
| Otra interfaz (gráfica, web) | Un paquete nuevo en `src/` que use `omron_ace`. Leer la posición con un temporizador y mover en un hilo, como hace `BackendAce`. |
| Una constante o código de V+ | `omron_ace/vplus.py`. |

## Pruebas

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[ace,dev]"
.\.venv\Scripts\python.exe -m pytest
```

`tests/conftest.py` tiene `RobotFalso`, que imita a `AceRobot` según lo documentado del emulador (un `DO` fuera de alcance lanza `-610`, `state(1)` vale 4, etc.). Toda función nueva de la consola o de `BackendAce` debería tener su prueba ahí. Lo que solo se puede comprobar con ACE (por ejemplo, la DLL) se prueba a mano con el emulador y se marca **(probado)** en los docs.

## Flujo de trabajo con git

- **Se trabaja en `main`** con commits chicos; el push lo hace quien mantiene el repo. Para un cambio grande o experimental conviene una rama (`feat/...`, `fix/...`) y un pull request.
- **Commits chicos** que dejan el proyecto funcionando, con [Conventional Commits](https://www.conventionalcommits.org/es/) en español:

  | Tipo | Para |
  |---|---|
  | `feat` | Una función nueva |
  | `fix` | Un error corregido |
  | `refactor` | Reorganizar sin cambiar el comportamiento |
  | `test` | Pruebas |
  | `docs` | Documentación |
  | `build` / `chore` | Empaquetado, dependencias, configuración |

  Con un alcance opcional: `feat(consola): ...`, `fix(simulador): ...`, `refactor(api): ...`. El cuerpo explica **por qué**, no solo qué.
- **Antes de cada commit:** `pytest` en verde y, si se tocó la conexión, una prueba a mano con el emulador. GitHub Actions vuelve a correr las pruebas en cada push.
- **Una versión nueva:** subir `version` en `pyproject.toml`, commit, y un tag `vX.Y.Z` con la misma versión. GitHub Actions arma el instalador y lo publica en Releases ([Instalador de Windows](16-instalador.md#publicar-una-versión-github-releases)).
- **Si se agrega una dependencia o un módulo que se importa por nombre** (con `importlib`), revisar que el ejecutable lo incluya: `.\empaquetado\construir.ps1 -SinPruebas` y abrir `dist\vplus-idle\vplus-idle.exe`.

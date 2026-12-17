# Documentación

Documentación para controlar un robot Omron/Adept con controlador **eV+** desde Python, tanto en el **emulador de ACE** como en un **robot real**.

Está pensada para quien vaya a usar, modificar o ampliar el proyecto. Para el informe, el resumen del estado actual (qué se hizo, cómo se probó, hallazgos y pendientes) está en [Avance del proyecto](14-avance.md).

| # | Documento | Qué contiene |
|---|---|---|
| 1 | [Cómo funciona](01-como-funciona.md) | Arquitectura: Python → pythonnet → DLL de ACE → controlador eV+. Tareas, `DO` y `ATTACH`. |
| 2 | [Instalación](02-instalacion.md) | Instalador o código fuente: requisitos, entorno virtual y cómo correr los scripts en PowerShell o bash. |
| 3 | [Robot simulado (emulador)](03-emulador.md) | Cómo conectarse al emulador de ACE y cómo encontrar el *port offset*. |
| 4 | [Robot real](04-robot-real.md) | IP, encendido, calibración, modo Auto y lista de seguridad. |
| 5 | [Uso del CLI](05-cli.md) | `robot_cli`, el primer CLI: comandos, puntos guardados y opciones. |
| 6 | [API de Python](06-api-python.md) | La clase `AceRobot` y cómo agregarle funciones. |
| 7 | [Referencia de V+](07-referencia-vplus.md) | Comandos de monitor, instrucciones de movimiento y funciones de estado. |
| 8 | [Códigos de error](08-errores.md) | Los errores más comunes de V+, qué significan y qué hacer. |
| 9 | [Robot i4-350L](09-robot-i4-350L.md) | El robot del emulador y su espacio de trabajo medido. |
| 10 | [Solución de problemas](10-solucion-de-problemas.md) | Problemas que ya aparecieron y cómo se resolvieron. |
| 11 | [Próximos pasos](11-proximos-pasos.md) | Ideas para ampliar el proyecto. |
| 12 | [Consola V+ IDLE](12-consola.md) | **La herramienta principal**: comandos `/`, conexión (simulación o robot real), editor de programas, modo real. |
| 13 | [Arquitectura](13-arquitectura.md) | Organización de carpetas, cómo extender el proyecto y flujo de commits. |
| 14 | [Avance del proyecto](14-avance.md) | Estado actual para el informe: funcionalidades, pruebas, hallazgos sobre el controlador, decisiones y pendientes. |
| 15 | [Guion de prueba con el robot real](15-prueba-robot-real.md) | Lista paso a paso, de menos a más riesgo, para probar todas las funciones con hardware. |
| 16 | [Instalador de Windows](16-instalador.md) | Instalar la consola sin Python, qué instala y dónde, y cómo publicar una versión nueva (PyInstaller, Inno Setup, GitHub Actions). |

## Fuentes

Esta documentación resume, con palabras propias, los manuales que vienen con ACE 4.8 y lo que se comprobó en el emulador. Los manuales originales son de Omron y **no se incluyen en el repo**. Están en la PC donde se instaló ACE:

```
C:\Program Files\OMRON\ACE 4.8\Manuals and Resources\
├── ACE\ACE Version 4 Users Manual.pdf          (manual de ACE)
├── ACE\ACE API Reference Manual.chm            (API .NET de ACE)
└── VP Language\
    ├── v_langrg.chm                            (eV+ Language Reference: instrucciones y funciones)
    ├── v_osrg.chm                              (eV+ OS Reference: comandos de monitor)
    ├── V+ Keyword Reference Manual.pdf
    └── V+ Users Manual.pdf
```

Los `.chm` se abren con doble clic en Windows.

Para saber qué tan confiable es cada dato, la documentación usa dos marcas:

- **(probado)**: se ejecutó y comprobó en el emulador.
- **(según el manual, no probado)**: se tomó de la documentación de Omron, pero todavía no se ejecutó.

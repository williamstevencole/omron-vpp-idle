# Documentación

Documentación para controlar un robot Omron/Adept con controlador **eV+** desde Python, tanto en el **emulador de ACE** como en un **robot real**.

Está pensada para quien vaya a modificar o ampliar el proyecto, por ejemplo con un CLI nuevo, una interfaz gráfica o más comandos.

| # | Documento | Qué contiene |
|---|---|---|
| 1 | [Cómo funciona](01-como-funciona.md) | Arquitectura: Python → pythonnet → DLL de ACE → controlador eV+. Tareas, `DO` y `ATTACH`. |
| 2 | [Instalación](02-instalacion.md) | Requisitos, entorno virtual y cómo correr los scripts en PowerShell o bash. |
| 3 | [Robot simulado (emulador)](03-emulador.md) | Cómo conectarse al emulador de ACE y cómo encontrar el *port offset*. |
| 4 | [Robot real](04-robot-real.md) | IP, encendido, calibración, modo Auto y lista de seguridad. |
| 5 | [Uso del CLI](05-cli.md) | `robot_cli`: comandos, puntos guardados y opciones. |
| 6 | [API de Python](06-api-python.md) | La clase `AceRobot` y cómo agregarle funciones. |
| 7 | [Referencia de V+](07-referencia-vplus.md) | Comandos de monitor, instrucciones de movimiento y funciones de estado. |
| 8 | [Códigos de error](08-errores.md) | Los errores más comunes de V+, qué significan y qué hacer. |
| 9 | [Robot i4-350L](09-robot-i4-350L.md) | El robot del emulador y su espacio de trabajo medido. |
| 10 | [Solución de problemas](10-solucion-de-problemas.md) | Problemas que ya aparecieron y cómo se resolvieron. |
| 11 | [Próximos pasos](11-proximos-pasos.md) | Ideas para ampliar el proyecto. |
| 12 | [Consola V+ IDLE](12-consola.md) | La consola interactiva: comandos `/`, simulador y conexión con ACE. |
| 13 | [Arquitectura](13-arquitectura.md) | Organización de carpetas, cómo extender el proyecto y flujo de commits. |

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

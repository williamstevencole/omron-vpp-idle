# 9. Robot del emulador: Omron i4-350L

## Identificación

`v+ id` en el emulador devuelve ✅:

```
Controller:  3000-0000000
             Product Emulator
Robot 1:     5430-0 1000-0-0 6
             i4 350L 180mm Robot.
             6.102C9 (Build Date: Nov  5 2025)
```

Es un **SCARA de 4 ejes**: alcance de 350 mm y 180 mm de carrera en Z.

| Articulación | Tipo | Unidad | Qué mueve |
|---|---|---|---|
| J1 | Rotación | grados | Hombro (giro de la base) |
| J2 | Rotación | grados | Codo |
| J3 | Lineal | mm | Eje vertical. **J3 crece hacia abajo**: Z = 242.5 − J3 |
| J4 | Rotación | grados | Muñeca (giro de la herramienta; es el *yaw*) |

Comprobado ✅: con J3 = 10, Z = 232.5; con J3 = 92.5, Z = 150; con J3 = 142.5, Z = 100.

## Espacio de trabajo medido

Se midió con `INRANGE`, sin mover el robot, con la herramienta hacia abajo (`yaw=0, pitch=180, roll=180`) y el brazo en configuración *righty* ✅.

### Altura (Z)

**De 62.5 a 242.5 mm** (J3 de 180 a 0). Cualquier Z negativo o menor a 62.5 da `-1002 ... Jt 3`.

### Distancia al centro, a Z = 150

Radio = √(x² + y²). El ángulo se mide desde +X hacia +Y.

| Ángulo | Radio mínimo | Radio máximo |
|---|---|---|
| -180° (−X) | 235 | 250 |
| -150° | — | — (ninguno) |
| -120° | 340 | 350 |
| -90° (−Y) | 245 | 350 |
| -60° a 90° | 135 | 350 |
| 120° | 145 | 350 |
| 150° | 245 | 335 |
| 180° (−X) | 235 | 250 |

En resumen, la zona cómoda de trabajo es **hacia +X**, entre -60° y +120°, con un radio de **135 a 350 mm**. Hacia atrás (−X) casi no llega.

- **Menos de ~135 mm del centro:** demasiado cerca de la base. J2 no puede doblarse tanto (`-1002 Jt 2`).
- **Más de 350 mm:** demasiado lejos (`-610` o INRANGE bit 16384).
- **Hacia atrás:** lo limita el rango de J1 (`-1002 Jt 1`).

Las medidas se tomaron en pasos de 5 mm y 30°, así que los bordes son aproximados. Antes de moverte a un punto cerca del borde, revísalo con `alcance x y z`.

### Puntos de referencia útiles

| Punto | Para qué |
|---|---|
| `250 0 232.5` | Posición en la que arrancó el emulador (arriba, al frente). |
| `250 0 150` | Centro cómodo, a media altura. |
| `300 100 120` / `300 -100 120` | A los lados, abajo. |

## Configuraciones lefty / righty

El mismo punto se puede alcanzar con el codo hacia un lado o hacia el otro. En `(250, 100, 150)` ✅:

| Config. | J1 | J2 | J3 | J4 |
|---|---|---|---|---|
| `RIGHTY` | -17.9 | 79.4 | 92.5 | 61.5 |
| `LEFTY` | 61.5 | -79.4 | 92.5 | -17.9 |

El emulador arrancó en *righty* (J2 positivo). El espacio de trabajo medido arriba corresponde a *righty*. En *lefty*, la zona alcanzable cambia de lado.

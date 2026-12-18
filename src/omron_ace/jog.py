"""Jog continuo con un programa V+ que corre en el controlador.

El comando JOG de V+ no movió un Viper real desde la PC: respondía sin error, pero
el controlador seguía en control de programa (STATE(3) = 5). Este jog usa solo
instrucciones de movimiento normales, que sí funcionan: un programa pequeño
(idle.jog) corre en una tarea aparte y encadena movimientos cortos (DRIVE para una
articulación, MOVES para X Y Z). Con el camino continuo (CP), cada movimiento se
une con el siguiente sin detenerse, así que el robot se mueve de forma fluida.

Al soltar la tecla el robot frena YA, sin terminar el tramo en curso: el programa
no se queda esperando dentro de un DRIVE (pide el siguiente tramo recién cuando al
actual le quedan MARGEN segundos, con STATE(9)) y, mientras tanto, revisa cada
ciclo de trayectoria si tiene que parar. Si tiene que parar, usa BRAKE: aborta el
movimiento en curso y el que esté en cola. Antes, el robot terminaba el tramo en
curso y el siguiente (hasta 16° o 60 mm), y a poca velocidad eso tardaba segundos.

La PC le indica qué mover escribiendo variables globales con SetR de la DLL (sin DO:
varios DO seguidos chocan en la tarea 0):

    idle.jog.eje    1-6 articulación, 11/12/13 = X/Y/Z, 16 = giro; 0 = frenar
    idle.jog.paso   tamaño de cada movimiento corto, con signo (grados o mm)
    idle.jog.vel    velocidad, % de la velocidad del monitor
    idle.jog.vivo   la PC lo pone en 1 mientras la tecla está apretada
    idle.jog.plazo  ms sin noticias de la PC (vivo) antes de frenar solo
    idle.jog.margen s que le quedan al tramo actual cuando se pide el siguiente
    idle.jog.on     0 termina el programa

Hombre muerto: si la PC se cuelga o se corta la red, el programa frena solo a los
PLAZO_MS milisegundos (lo mide con TIMER(-2), el reloj en ms del controlador; no
usa los timers 1-15, que pueden ser de los programas del usuario).
"""

PROGRAMA = "idle.jog"
MODULO = "idle"
TAREA = 1
# Hombre muerto: la PC renueva idle.jog.vivo cada ~50 ms; sin noticias en este tiempo,
# el robot frena solo.
PLAZO_MS = 600
# El siguiente tramo se pide cuando al actual le quedan estos segundos (STATE(9)).
# Más: el camino continuo empalma mejor, pero al soltar puede quedar ese tiempo de
# movimiento ya pedido. Menos: el robot puede frenar un poco entre tramos.
MARGEN = 0.5
# Aceleración y deceleración (% del máximo) durante el jog. Con la de fábrica (100) el
# Viper arrancaba y frenaba cada tramo con demasiada fuerza. ACCEL queda en el robot
# aunque el programa termine: idle.jog guarda la original y la restablece al salir.
ACELERACION = 30

EJES = {"x": 11, "y": 12, "z": 13, "giro": 16}
# El reloj TIMER(-2) da los 24 bits bajos de los ms desde que arrancó el controlador:
# vuelve a 0 cada ~4,6 h.
_VUELTA_TIMER = 16777216


def _frenar(sangria):
    """BRAKE y esperar a que el robot quede quieto. Si arranca un movimiento que estaba
    en cola (BRAKE frena el actual y sigue con el siguiente), también lo frena. Como
    mucho ~10 s (600 ciclos), por si STATE(2) no cambiara."""
    s = " " * sangria
    return [
        f"{s}BRAKE",
        f"{s}quieto = 0",
        f"{s}n = 0",
        f"{s}WHILE (quieto < 3) AND (n < 600) DO",
        f"{s}    WAIT",
        f"{s}    n = n+1",
        f"{s}    m = STATE(2)",
        f"{s}    IF m == 1 THEN",
        f"{s}        BRAKE",
        f"{s}    END",
        f"{s}    IF (m == 1) OR (m == 5) THEN",
        f"{s}        quieto = 0",
        f"{s}    ELSE",
        f"{s}        quieto = quieto+1",
        f"{s}    END",
        f"{s}END",
        f"{s}ant = 0",
        f"{s}antp = 0",
    ]


LINEAS = [
    f".PROGRAM {PROGRAMA}()",
    "    ; Jog continuo de V+ IDLE. Lo carga y lo arranca la consola: no editar.",
    "    ; idle.jog.eje: 1-6 articulacion, 11-13 X Y Z, 16 giro; 0 = frenar.",
    "    ; Encadena tramos cortos (CP) mientras la PC renueva idle.jog.vivo. Frena con",
    "    ; BRAKE al soltar, al cambiar de eje o de sentido y sin noticias de la PC.",
    "    AUTO REAL ej, paso, vel, ant, antp, m, quieto, n, t0, dt",
    "    ATTACH",
    "    idle.jog.a1 = ACCEL(1)",
    "    idle.jog.a2 = ACCEL(2)",
    f"    ACCEL {ACELERACION}, {ACELERACION}",
    "    CPON ALWAYS",
    "    NONULL ALWAYS",
    "    ant = 0",
    "    antp = 0",
    "    t0 = TIMER(-2)",
    "    WHILE idle.jog.on DO",
    "        IF idle.jog.vivo THEN",
    "            idle.jog.vivo = 0",
    "            t0 = TIMER(-2)",
    "        END",
    "        dt = TIMER(-2)-t0",
    "        IF dt < 0 THEN",
    f"            dt = dt+{_VUELTA_TIMER}",
    "        END",
    "        ej = idle.jog.eje",
    "        paso = idle.jog.paso",
    "        IF (ej == 0) OR (dt > idle.jog.plazo) OR ((ant <> 0) AND ((ej <> ant) OR (paso*antp < 0))) THEN",
    "            IF ant <> 0 THEN",
    *_frenar(16),
    "            END",
    "            WAIT",
    "        ELSE",
    "            IF (STATE(2) <> 1) OR (STATE(9) <= idle.jog.margen) THEN",
    "                vel = idle.jog.vel",
    "                ; la PC pone eje en 0 antes de cambiar paso: si cambio, no mezclar",
    "                IF idle.jog.eje == ej THEN",
    "                    IF ej < 10 THEN",
    "                        DRIVE ej, paso, vel",
    "                    ELSE",
    "                        IF ant == 0 THEN",
    "                            BREAK",
    "                            HERE idle.jog.p",
    "                        END",
    "                        CASE ej OF",
    "                          VALUE 11:",
    "                            SET idle.jog.p = SHIFT(idle.jog.p BY paso, 0, 0)",
    "                          VALUE 12:",
    "                            SET idle.jog.p = SHIFT(idle.jog.p BY 0, paso, 0)",
    "                          VALUE 13:",
    "                            SET idle.jog.p = SHIFT(idle.jog.p BY 0, 0, paso)",
    "                          VALUE 16:",
    "                            SET idle.jog.p = idle.jog.p:RZ(paso)",
    "                        END",
    "                        SPEED vel",
    "                        MOVES idle.jog.p",
    "                    END",
    "                    ant = ej",
    "                    antp = paso",
    "                    WAIT",
    "                END",
    "            ELSE",
    "                WAIT",
    "            END",
    "        END",
    "    END",
    "    IF ant <> 0 THEN",
    *_frenar(8),
    "    END",
    "    BREAK",
    "    ACCEL idle.jog.a1, idle.jog.a2",
    "    DETACH",
    ".END",
]

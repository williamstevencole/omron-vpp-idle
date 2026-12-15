"""Jog continuo con un programa V+ que corre en el controlador.

El comando JOG de V+ no movió un Viper real desde la PC: respondía sin error, pero
el controlador seguía en control de programa (STATE(3) = 5). Este jog usa solo
instrucciones de movimiento normales, que sí funcionan: un programa pequeño
(idle.jog) corre en una tarea aparte y encadena movimientos cortos (DRIVE para una
articulación, MOVES para X Y Z). Con el camino continuo (CP), cada movimiento se
une con el siguiente sin detenerse, así que el robot se mueve de forma fluida.

La PC le indica qué mover escribiendo variables globales con SetR de la DLL (sin DO:
varios DO seguidos chocan en la tarea 0):

    idle.jog.eje   1-6 articulación, 11/12/13 = X/Y/Z, 16 = giro; 0 = quieto
    idle.jog.paso  tamaño de cada movimiento corto, con signo (grados o mm)
    idle.jog.vel   velocidad, % de la velocidad del monitor
    idle.jog.ttl   movimientos que puede hacer sin noticias de la PC
    idle.jog.on    0 termina el programa

Mientras la tecla está apretada, la PC renueva idle.jog.ttl. Si la PC se cuelga o
se corta la red, el programa hace como mucho TTL movimientos cortos y para solo.
"""

PROGRAMA = "idle.jog"
MODULO = "idle"
TAREA = 1
TTL = 3
# Aceleración y deceleración (% del máximo) durante el jog. Con la de fábrica (100) el
# Viper arrancaba y frenaba cada tramo con demasiada fuerza. ACCEL queda en el robot
# aunque el programa termine: idle.jog guarda la original y la restablece al salir.
ACELERACION = 30

EJES = {"x": 11, "y": 12, "z": 13, "giro": 16}

LINEAS = [
    f".PROGRAM {PROGRAMA}()",
    "    ; Jog continuo de V+ IDLE. Lo carga y lo arranca la consola: no editar.",
    "    ; Mientras idle.jog.ttl > 0 encadena movimientos cortos (CP) en idle.jog.eje:",
    "    ; 1-6 articulacion, 11-13 X Y Z, 16 giro; 0 = quieto.",
    "    AUTO REAL ej, paso, vel, ant",
    "    ATTACH",
    "    idle.jog.a1 = ACCEL(1)",
    "    idle.jog.a2 = ACCEL(2)",
    f"    ACCEL {ACELERACION}, {ACELERACION}",
    "    CPON ALWAYS",
    "    NONULL ALWAYS",
    "    ant = 0",
    "    WHILE idle.jog.on DO",
    "        ej = idle.jog.eje",
    "        IF (ej == 0) OR (idle.jog.ttl <= 0) THEN",
    "            WAIT",
    "        ELSE",
    "            idle.jog.ttl = idle.jog.ttl-1",
    "            paso = idle.jog.paso",
    "            vel = idle.jog.vel",
    "            IF ej < 10 THEN",
    "                DRIVE ej, paso, vel",
    "            ELSE",
    "                IF ant < 10 THEN",
    "                    BREAK",
    "                    HERE idle.jog.p",
    "                END",
    "                CASE ej OF",
    "                  VALUE 11:",
    "                    SET idle.jog.p = SHIFT(idle.jog.p BY paso, 0, 0)",
    "                  VALUE 12:",
    "                    SET idle.jog.p = SHIFT(idle.jog.p BY 0, paso, 0)",
    "                  VALUE 13:",
    "                    SET idle.jog.p = SHIFT(idle.jog.p BY 0, 0, paso)",
    "                  VALUE 16:",
    "                    SET idle.jog.p = idle.jog.p:RZ(paso)",
    "                END",
    "                SPEED vel",
    "                MOVES idle.jog.p",
    "            END",
    "            ant = ej",
    "        END",
    "    END",
    "    BREAK",
    "    ACCEL idle.jog.a1, idle.jog.a2",
    "    DETACH",
    ".END",
]

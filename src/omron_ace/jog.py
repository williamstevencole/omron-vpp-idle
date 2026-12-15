"""Jog continuo con un programa V+ que corre en el controlador.

El comando JOG de V+ no movió un Viper real desde la PC: respondía sin error, pero
el controlador seguía en control de programa (STATE(3) = 5). Este jog usa solo
instrucciones de movimiento normales, que sí funcionan: un programa pequeño
(idle.jog) corre en una tarea aparte y encadena movimientos cortos (DRIVE para una
articulación, MOVES para X Y Z). Con el camino continuo (CP), cada movimiento se
une con el siguiente sin detenerse, así que el robot se mueve de forma fluida.

La PC le indica qué mover escribiendo variables globales con DO (en la tarea 0, que
queda libre):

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

EJES = {"x": 11, "y": 12, "z": 13, "giro": 16}

LINEAS = [
    f".PROGRAM {PROGRAMA}()",
    "    ; Jog continuo de V+ IDLE. Lo carga y lo arranca la consola: no editar.",
    "    ; Mientras idle.jog.ttl > 0 encadena movimientos cortos (CP) en idle.jog.eje:",
    "    ; 1-6 articulacion, 11-13 X Y Z, 16 giro; 0 = quieto.",
    "    AUTO REAL e, d, v, ant",
    "    ATTACH",
    "    CPON ALWAYS",
    "    NONULL ALWAYS",
    "    ant = 0",
    "    WHILE idle.jog.on DO",
    "        e = idle.jog.eje",
    "        IF (e == 0) OR (idle.jog.ttl <= 0) THEN",
    "            WAIT",
    "        ELSE",
    "            idle.jog.ttl = idle.jog.ttl-1",
    "            d = idle.jog.paso",
    "            v = idle.jog.vel",
    "            IF e < 10 THEN",
    "                DRIVE e, d, v",
    "            ELSE",
    "                IF ant < 10 THEN",
    "                    BREAK",
    "                    HERE idle.jog.p",
    "                END",
    "                CASE e OF",
    "                  VALUE 11:",
    "                    SET idle.jog.p = SHIFT(idle.jog.p BY d, 0, 0)",
    "                  VALUE 12:",
    "                    SET idle.jog.p = SHIFT(idle.jog.p BY 0, d, 0)",
    "                  VALUE 13:",
    "                    SET idle.jog.p = SHIFT(idle.jog.p BY 0, 0, d)",
    "                  VALUE 16:",
    "                    SET idle.jog.p = idle.jog.p:RZ(d)",
    "                END",
    "                SPEED v",
    "                MOVES idle.jog.p",
    "            END",
    "            ant = e",
    "        END",
    "    END",
    "    BREAK",
    "    DETACH",
    ".END",
]

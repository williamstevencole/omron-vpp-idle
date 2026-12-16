"""Simulador: un mini intérprete de un subconjunto de V+ para practicar sin robot.

No es un emulador de eV+: los movimientos solo actualizan la pose (sin
cinemática ni colisiones). El único límite es el del jog articular: ±180° por articulación.
"""

import math
import re
import textwrap
import time
from dataclasses import dataclass, field

from omron_ace.identidad import articulaciones

from ..base import BackendBase, Capacidad, EstadoEnlace, FichaRobot, Resultado
from .expresiones import evaluar


INSTR_MOVIMIENTO = {"MOVE", "MOVES", "APPRO", "APPROS", "DEPART", "DEPARTS", "READY"}


@dataclass
class Simulador(BackendBase):
    nombre: str = "SIM"
    pose: list = field(default_factory=lambda: [0.0, 400.0, 300.0, 0.0, 180.0, 0.0])
    juntas: list = field(default_factory=lambda: [0.0, -90.0, 180.0, 0.0, 0.0, 0.0])  # sin cinemática
    variables: dict = field(default_factory=dict)
    ubicaciones: dict = field(default_factory=dict)
    programas: dict = field(default_factory=dict)
    velocidad: float = 50.0
    potencia: bool = False
    pinza_abierta: bool = True
    tiempo_real: bool = False  # si True, DELAY realmente espera

    capacidades = frozenset({
        Capacidad.PROGRAMAS, Capacidad.EXPORTAR, Capacidad.POSICIONES,
        Capacidad.JOG_MUNDO, Capacidad.JOG_ARTICULAR, Capacidad.JOG_CONTINUO,
    })
    _articulaciones = None     # las de articulaciones = [...]; si no, ±LIMITE_JUNTAS

    # -- utilidades ---------------------------------------------------------
    @staticmethod
    def _fmt_pose(p):
        etiquetas = ["X", "Y", "Z", "y", "p", "r"]
        return "  ".join(f"{e}={v:9.3f}" for e, v in zip(etiquetas, p))

    fmt_pose = _fmt_pose  # mismo nombre que en BackendAce

    def _ubicacion(self, nombre: str):
        nombre = nombre.strip().upper()
        m = re.match(r"TRANS\s*\((.*)\)$", nombre)
        if m:
            vals = [float(evaluar(x, self.variables)) for x in m.group(1).split(",")]
            return (vals + [0.0] * 6)[:6]
        if nombre not in self.ubicaciones:
            raise NameError(f"Ubicación no definida: {nombre} (usa HERE {nombre} o SET {nombre} = TRANS(...))")
        return list(self.ubicaciones[nombre])

    LIMITE_JUNTAS = 180.0   # ± en cada articulación: el jog articular no pasa de aquí

    def _limitar(self, i):
        self.juntas[i] = max(-self.LIMITE_JUNTAS, min(self.LIMITE_JUNTAS, self.juntas[i]))

    @property
    def estado_enlace(self) -> EstadoEnlace:
        """El simulador vive en memoria: sus datos siempre están al día."""
        return EstadoEnlace()

    @property
    def articulaciones(self) -> list:
        if self._articulaciones is not None:
            return self._articulaciones
        return articulaciones("", len(self.juntas), [(-self.LIMITE_JUNTAS, self.LIMITE_JUNTAS)] * len(self.juntas))

    @articulaciones.setter
    def articulaciones(self, valor):
        self._articulaciones = valor

    def nombres_conocidos(self) -> list:
        return list(self.ubicaciones) + list(self.programas) + list(self.variables)

    def poner_velocidad(self, pct):
        self.velocidad = float(pct)

    def poner_potencia(self, encender) -> str:
        r = self.ejecutar("ENABLE POWER" if encender else "DISABLE POWER")
        return r.texto

    def estado_corto(self) -> str:
        return f"SIM  pot:{'ON' if self.potencia else 'off'}  vel:{self.velocidad:g}%"

    def ficha(self) -> FichaRobot:
        return FichaRobot(
            conexion="Simulador",
            direccion="local",
            modelo="Robot simulado",
            tipo="6 ejes",
            controlador="intérprete local de V+ IDLE",
            estado="listo" if self.potencia else "potencia apagada",
            velocidad=self.velocidad,
            pose=tuple(self.pose),
            juntas=tuple(self.juntas),
            articulaciones=self.articulaciones,
            origen_limites="del simulador",
            nota="Sin cinemática: las articulaciones solo cambian con /jog articular, "
                 "no siguen a los MOVE.",
        )

    # -- entrada principal ---------------------------------------------------
    def ejecutar(self, linea: str) -> Resultado:
        if "\n" not in linea.strip():  # los bloques .PROGRAM quitan comentarios línea por línea
            linea = linea.split(";", 1)[0]
        linea = linea.strip()
        if not linea:
            return Resultado("")
        try:
            return self._despachar(linea)
        except (NameError, SyntaxError, ValueError, ZeroDivisionError, TypeError) as e:
            return Resultado(f"*{e}*", ok=False, tipo="error")

    def _despachar(self, linea: str) -> Resultado:
        partes = linea.split(None, 1)
        cmd = partes[0].upper()
        arg = partes[1].strip() if len(partes) > 1 else ""

        if linea.upper().startswith(".PROGRAM"):
            return self._definir_programa(linea)
        if cmd == "DO":
            return self._instruccion(arg)
        if cmd in INSTR_MOVIMIENTO or cmd in {"OPEN", "OPENI", "CLOSE", "CLOSEI", "DELAY", "SIGNAL", "PRINT"}:
            r = self._instruccion(linea)
            if r.ok and cmd in INSTR_MOVIMIENTO:
                r.texto += "\n(en el monitor real esto va con DO: DO " + linea + ")"
            return r

        if cmd == "WHERE":
            return Resultado(self._fmt_pose(self.pose))
        if cmd == "HERE":
            if not arg:
                raise SyntaxError("Uso: HERE nombre")
            self.ubicaciones[arg.upper()] = list(self.pose)
            return Resultado(f"{arg.upper()} = {self._fmt_pose(self.pose)}")
        if cmd == "SPEED":
            v = float(evaluar(arg, self.variables))
            if not 0 < v <= 100:
                raise ValueError("SPEED debe estar entre 0 y 100")
            self.velocidad = v
            return Resultado(f"Velocidad del monitor: {v:g}%")
        if cmd == "ENABLE" and arg.upper() == "POWER":
            self.potencia = True
            return Resultado("Potencia de alto voltaje HABILITADA (simulada)")
        if cmd == "DISABLE" and arg.upper() == "POWER":
            self.potencia = False
            return Resultado("Potencia deshabilitada")
        if cmd == "STATUS":
            return Resultado(
                f"Potencia: {'ON' if self.potencia else 'OFF'}\n"
                f"Velocidad: {self.velocidad:g}%\n"
                f"Pinza: {'abierta' if self.pinza_abierta else 'cerrada'}\n"
                f"Programas cargados: {len(self.programas)}"
            )
        if cmd == "LISTL":
            if not self.ubicaciones:
                return Resultado("(no hay ubicaciones)")
            return Resultado("\n".join(f"{k:<12} {self._fmt_pose(v)}" for k, v in sorted(self.ubicaciones.items())))
        if cmd == "LISTR":
            if not self.variables:
                return Resultado("(no hay variables reales)")
            return Resultado("\n".join(f"{k:<12} = {v:g}" for k, v in sorted(self.variables.items())))
        if cmd == "DIRECTORY":
            return Resultado("\n".join(f".PROGRAM {p}()" for p in sorted(self.programas)) or "(sin programas)")
        if cmd == "LISTP":
            p = arg.upper()
            if p not in self.programas:
                raise NameError(f"Programa no encontrado: {p}")
            cuerpo = "\n".join(f"  {i + 1:>3} {l}" for i, l in enumerate(self.programas[p]))
            return Resultado(f".PROGRAM {p}()\n{cuerpo}\n.END")
        if cmd == "EXECUTE":
            return self._ejecutar_programa(arg)
        if cmd in ("TYPE", "PRINT"):
            return Resultado(self._texto(arg))
        if cmd == "SET":
            return self._asignar(arg)
        if "=" in linea:
            return self._asignar(linea)

        raise SyntaxError(f"Comando desconocido: {cmd}")

    # -- piezas --------------------------------------------------------------
    def _texto(self, arg: str) -> str:
        salida = []
        for pieza in re.findall(r'"[^"]*"|[^,]+', arg):
            pieza = pieza.strip()
            if pieza.startswith('"'):
                salida.append(pieza.strip('"'))
            elif pieza:
                v = evaluar(pieza, self.variables)
                salida.append(f"{v:g}" if isinstance(v, (int, float)) else str(v))
        return " ".join(salida)

    def _asignar(self, texto: str) -> Resultado:
        nombre, expr = (s.strip() for s in texto.split("=", 1))
        nombre = nombre.upper()
        if expr.upper().startswith("TRANS") or expr.upper() in self.ubicaciones:
            self.ubicaciones[nombre] = self._ubicacion(expr)
            return Resultado(f"{nombre} = {self._fmt_pose(self.ubicaciones[nombre])}")
        self.variables[nombre] = evaluar(expr, self.variables)
        return Resultado("")

    def _instruccion(self, texto: str) -> Resultado:
        partes = texto.split(None, 1)
        cmd = partes[0].upper()
        arg = partes[1].strip() if len(partes) > 1 else ""

        if cmd in INSTR_MOVIMIENTO:
            if not self.potencia:
                raise ValueError("Potencia deshabilitada. Usa ENABLE POWER primero.")
            if cmd == "READY":
                destino = [0.0, 400.0, 300.0, 0.0, 180.0, 0.0]
            elif cmd in ("APPRO", "APPROS", "DEPART", "DEPARTS"):
                if cmd.startswith("APPRO"):
                    loc, dist = (s.strip() for s in arg.split(",", 1))
                    destino = self._ubicacion(loc)
                    destino[2] += float(evaluar(dist, self.variables))
                else:
                    destino = list(self.pose)
                    destino[2] += float(evaluar(arg, self.variables))
            else:
                destino = self._ubicacion(arg)
            dist = math.dist(self.pose[:3], destino[:3])
            self.pose = destino
            modo = "recto" if cmd.endswith("S") else "articular"
            return Resultado(f"{cmd} ({modo}, {dist:.1f} mm) -> {self._fmt_pose(destino)}", tipo="movimiento")
        if cmd in ("OPEN", "OPENI"):
            self.pinza_abierta = True
            return Resultado("Pinza abierta", tipo="movimiento")
        if cmd in ("CLOSE", "CLOSEI"):
            self.pinza_abierta = False
            return Resultado("Pinza cerrada", tipo="movimiento")
        if cmd == "SPEED":
            v = float(evaluar(arg.split(",")[0], self.variables))
            return Resultado(f"(velocidad de programa {v:g}%)")
        if cmd == "DELAY":
            seg = float(evaluar(arg, self.variables))
            if self.tiempo_real:
                time.sleep(seg)
            return Resultado(f"(espera {seg:g} s)")
        if cmd == "SIGNAL":
            return Resultado(f"Señal(es) {arg} activadas (simulado)")
        if cmd in ("PRINT", "TYPE"):
            return Resultado(self._texto(arg))
        if cmd == "SET":
            return self._asignar(arg)
        if "=" in texto:
            return self._asignar(texto)
        raise SyntaxError(f"Instrucción no soportada en el simulador: {cmd}")

    # -- programas -----------------------------------------------------------
    def _definir_programa(self, bloque: str) -> Resultado:
        lineas = [l.rstrip() for l in bloque.strip().splitlines()]
        m = re.match(r"\.PROGRAM\s+([\w.]+)", lineas[0], re.I)
        if not m:
            raise SyntaxError("Encabezado inválido. Uso: .PROGRAM nombre()")
        if lineas[-1].strip().upper() != ".END":
            raise SyntaxError("Falta .END al final del programa")
        nombre = m.group(1).upper()
        cuerpo = textwrap.dedent("\n".join(lineas[1:-1])).splitlines()
        while cuerpo and not cuerpo[-1].strip():  # las líneas en blanco del medio se conservan
            cuerpo.pop()
        self.programas[nombre] = cuerpo
        return Resultado(f"Programa {nombre} cargado ({len(self.programas[nombre])} líneas)")

    # -- posiciones (backends.base.ConPosiciones) ----------------------------
    def posiciones(self) -> list:
        from omron_ace.posiciones import Posicion
        return [Posicion(n.lower(), tuple(v)) for n, v in sorted(self.ubicaciones.items())]

    def alcance_de(self, nombre):
        """El simulador no tiene cinemática: no sabe si un punto es alcanzable."""
        return None

    def guardar_posicion(self, nombre):
        self.ubicaciones[nombre.upper()] = list(self.pose)

    def definir_posicion(self, nombre, valores):
        self.ubicaciones[nombre.upper()] = (list(valores) + [0.0, 180.0, 180.0])[:6]

    def mover_relativo(self, dx=0.0, dy=0.0, dz=0.0, droll=0.0):
        if not self.potencia:
            raise ValueError("Potencia deshabilitada. Usa ENABLE POWER primero.")
        for i, d in ((0, dx), (1, dy), (2, dz), (5, droll)):
            self.pose[i] += d
        return tuple(self.pose)

    # -- jog continuo (backends.base.ConJogContinuo) ------------------------
    JOG_MM_S = 2.5       # mm/s por cada 1 % de velocidad de jog (100 % = 250 mm/s)
    JOG_GRADOS_S = 1.0   # °/s por cada 1 %

    def jog_mover(self, eje, signo, velocidad):
        if not self.potencia:
            raise ValueError("Potencia deshabilitada. Usa ENABLE POWER primero.")
        ahora = time.monotonic()
        clave = (eje, signo, velocidad)
        if getattr(self, "_jog", None) == clave:
            dt = min(ahora - self._jog_t, 0.25)
            if eje.startswith("j"):
                i = int(eje[1:]) - 1
                self.juntas[i] += signo * velocidad * self.JOG_GRADOS_S * dt
                self._limitar(i)
            else:
                indice = {"dx": 0, "dy": 1, "dz": 2, "droll": 5}[eje]
                rapidez = self.JOG_GRADOS_S if eje == "droll" else self.JOG_MM_S
                self.pose[indice] += signo * velocidad * rapidez * dt
        self._jog, self._jog_t = clave, ahora
        return tuple(self.pose)

    def mover_articulacion(self, junta, cambio):
        if not self.potencia:
            raise ValueError("Potencia deshabilitada. Usa ENABLE POWER primero.")
        if not 1 <= junta <= len(self.juntas):
            raise ValueError(f"El robot no tiene la articulación {junta}")
        self.juntas[junta - 1] += cambio
        self._limitar(junta - 1)
        return tuple(self.juntas)

    def jog_detener(self):
        self._jog = None

    def jog_terminar(self):
        self._jog = None

    # -- programas (backends.base.ConProgramas) ------------------------------
    MODULO = "simulador"  # el simulador no tiene módulos: todos los programas van en uno

    def donde_programas(self, modulo=None) -> str:
        return "simulador"

    def titulo_programas(self) -> str:
        return "Programas del simulador"

    def exportar_programas(self) -> list:
        return [f".PROGRAM {nombre.lower()}()\n" + "\n".join("    " + l for l in lineas) + "\n.END\n"
                for nombre, lineas in sorted(self.programas.items())]

    def modulos(self) -> dict:
        return {self.MODULO: sorted(p.lower() for p in self.programas)} if self.programas else {}

    def leer_programa(self, nombre: str):
        cuerpo = self.programas.get(nombre.upper())
        if cuerpo is None:
            return None
        return [f".PROGRAM {nombre.lower()}()"] + [f"    {l}" if l.strip() else "" for l in cuerpo] + [".END"]

    def guardar_programa(self, lineas, modulo=None) -> list:
        r = self._definir_programa("\n".join(lineas))  # SyntaxError si falta el encabezado o .END
        if not r.ok:
            raise ValueError(r.texto)
        return []  # el simulador revisa la sintaxis recién al ejecutar

    def _ejecutar_programa(self, arg: str) -> Resultado:
        nombre = re.sub(r"\(.*\)", "", arg).strip().upper()
        if nombre not in self.programas:
            raise NameError(f"Programa no encontrado: {nombre}")
        salida = []
        self._pasos = 0  # cuenta TODA la ejecución, incluidas las vueltas de WHILE/FOR
        self._correr(self.programas[nombre], salida, profundidad=0)
        salida.append(f"Programa {nombre} terminado.")
        return Resultado("\n".join(salida), tipo="movimiento")

    def _bloque(self, lineas, i, cierres=("END",)):
        """Devuelve (cuerpo, cuerpo_else, índice_siguiente) para IF/WHILE/FOR."""
        cuerpo, otro, nivel = [], [], 0
        actual = cuerpo
        i += 1
        while i < len(lineas):
            l = lineas[i].upper().split(";", 1)[0]
            primera = l.split()[0] if l.split() else ""
            if primera in ("IF", "WHILE", "FOR"):
                nivel += 1
            elif primera == "END":
                if nivel == 0:
                    return cuerpo, otro, i + 1
                nivel -= 1
            elif primera == "ELSE" and nivel == 0:
                actual = otro
                i += 1
                continue
            actual.append(lineas[i])
            i += 1
        raise SyntaxError("Bloque sin END")

    MAX_PASOS = 10000

    def _contar_paso(self):
        self._pasos = getattr(self, "_pasos", 0) + 1
        if self._pasos > self.MAX_PASOS:
            raise ValueError(f"Programa detenido: más de {self.MAX_PASOS} pasos (¿ciclo infinito?)")

    def _correr(self, lineas, salida, profundidad):
        if profundidad > 20:
            raise ValueError("Demasiada anidación / recursión")
        i = 0
        while i < len(lineas):
            self._contar_paso()
            linea = lineas[i].split(";", 1)[0].strip()
            u = linea.upper()
            if not linea:
                i += 1
                continue
            if u.startswith("IF "):
                cond = re.match(r"IF\s+(.*?)\s+THEN\s*$", linea, re.I)
                if not cond:
                    raise SyntaxError(f"IF mal formado: {linea}")
                si, no, i = self._bloque(lineas, i)
                self._correr(si if evaluar(cond.group(1), self.variables) else no, salida, profundidad + 1)
                continue
            if u.startswith("WHILE "):
                cond = re.match(r"WHILE\s+(.*?)\s+DO\s*$", linea, re.I)
                if not cond:
                    raise SyntaxError(f"WHILE mal formado: {linea}")
                cuerpo, _, sig = self._bloque(lineas, i)
                while evaluar(cond.group(1), self.variables):
                    self._contar_paso()  # un WHILE con cuerpo vacío también debe cortarse
                    self._correr(cuerpo, salida, profundidad + 1)
                i = sig
                continue
            if u.startswith("FOR "):
                m = re.match(r"FOR\s+(\w+)\s*=\s*(.+?)\s+TO\s+(.+?)(?:\s+STEP\s+(.+))?$", linea, re.I)
                if not m:
                    raise SyntaxError(f"FOR mal formado: {linea}")
                var = m.group(1).upper()
                ini = evaluar(m.group(2), self.variables)
                fin = evaluar(m.group(3), self.variables)
                paso = evaluar(m.group(4), self.variables) if m.group(4) else 1
                cuerpo, _, sig = self._bloque(lineas, i)
                self.variables[var] = ini
                while (paso > 0 and self.variables[var] <= fin) or (paso < 0 and self.variables[var] >= fin):
                    self._correr(cuerpo, salida, profundidad + 1)
                    self.variables[var] += paso
                i = sig
                continue
            if u.startswith("CALL "):
                nombre = re.sub(r"\(.*\)", "", linea[5:]).strip().upper()
                if nombre not in self.programas:
                    raise NameError(f"Programa no encontrado: {nombre}")
                self._correr(self.programas[nombre], salida, profundidad + 1)
                i += 1
                continue
            if u == "RETURN":
                return
            r = self._instruccion(linea)
            if not r.ok:
                raise ValueError(r.texto)
            if r.texto:
                salida.append(r.texto)
            i += 1

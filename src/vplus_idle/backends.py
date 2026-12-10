"""Backends: a dónde se mandan los comandos.

- Simulador: un mini intérprete de un subconjunto de V+ para practicar sin robot.
- BackendAce (en ace.py): manda cada línea al controlador eV+ por ACE.

Ambos exponen la misma interfaz: ejecutar(linea) -> Resultado.
"""

import ast
import math
import operator
import re
import time
from dataclasses import dataclass, field


@dataclass
class Resultado:
    texto: str = ""
    ok: bool = True
    tipo: str = "info"  # info | movimiento | error


# ---------------------------------------------------------------------------
# Evaluador de expresiones seguro (sin eval de Python)
# ---------------------------------------------------------------------------
_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Pow: operator.pow, ast.USub: operator.neg,
    ast.UAdd: operator.pos, ast.Mod: operator.mod,
    ast.Gt: operator.gt, ast.Lt: operator.lt, ast.GtE: operator.ge,
    ast.LtE: operator.le, ast.Eq: operator.eq, ast.NotEq: operator.ne,
}
_FUNCS = {
    "SIN": lambda g: math.sin(math.radians(g)), "COS": lambda g: math.cos(math.radians(g)),
    "SQRT": math.sqrt, "ABS": abs, "INT": int,
}


def _a_python(expr: str) -> str:
    expr = expr.replace("^", "**").replace("<>", "!=")
    expr = re.sub(r"(?<![<>!=])=(?!=)", "==", expr)  # en condiciones, = es comparación
    expr = re.sub(r"\bAND\b", " and ", expr, flags=re.I)
    expr = re.sub(r"\bOR\b", " or ", expr, flags=re.I)
    expr = re.sub(r"\bNOT\b", " not ", expr, flags=re.I)
    return re.sub(r"(?<=[A-Za-z_])\.(?=[A-Za-z_])", "_DOT_", expr)  # nombres como part.count


def evaluar(expr: str, variables: dict):
    def _ev(n):
        if isinstance(n, ast.Expression):
            return _ev(n.body)
        if isinstance(n, ast.Constant):
            return n.value
        if isinstance(n, ast.Name):
            nombre = n.id.replace("_DOT_", ".").upper()
            if nombre not in variables:
                raise NameError(f"Variable no definida: {nombre}")
            return variables[nombre]
        if isinstance(n, ast.BinOp):
            return _OPS[type(n.op)](_ev(n.left), _ev(n.right))
        if isinstance(n, ast.UnaryOp):
            if isinstance(n.op, ast.Not):
                return not _ev(n.operand)
            return _OPS[type(n.op)](_ev(n.operand))
        if isinstance(n, ast.BoolOp):
            vals = [_ev(v) for v in n.values]
            return all(vals) if isinstance(n.op, ast.And) else any(vals)
        if isinstance(n, ast.Compare):
            izq = _ev(n.left)
            for op, der in zip(n.ops, n.comparators):
                d = _ev(der)
                if not _OPS[type(op)](izq, d):
                    return False
                izq = d
            return True
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            f = n.func.id.upper()
            if f in _FUNCS:
                return _FUNCS[f](*[_ev(a) for a in n.args])
            raise NameError(f"Función desconocida: {f}")
        raise SyntaxError("Expresión no soportada")

    return _ev(ast.parse(_a_python(expr.strip()), mode="eval"))


# ---------------------------------------------------------------------------
# Simulador
# ---------------------------------------------------------------------------
INSTR_MOVIMIENTO = {"MOVE", "MOVES", "APPRO", "APPROS", "DEPART", "DEPARTS", "READY"}


@dataclass
class Simulador:
    nombre: str = "SIM"
    pose: list = field(default_factory=lambda: [0.0, 400.0, 300.0, 0.0, 180.0, 0.0])
    variables: dict = field(default_factory=dict)
    ubicaciones: dict = field(default_factory=dict)
    programas: dict = field(default_factory=dict)
    velocidad: float = 50.0
    potencia: bool = False
    pinza_abierta: bool = True
    tiempo_real: bool = False  # si True, DELAY realmente espera

    # -- utilidades ---------------------------------------------------------
    @staticmethod
    def _fmt_pose(p):
        etiquetas = ["X", "Y", "Z", "y", "p", "r"]
        return "  ".join(f"{e}={v:9.3f}" for e, v in zip(etiquetas, p))

    def _ubicacion(self, nombre: str):
        nombre = nombre.strip().upper()
        m = re.match(r"TRANS\s*\((.*)\)$", nombre)
        if m:
            vals = [float(evaluar(x, self.variables)) for x in m.group(1).split(",")]
            return (vals + [0.0] * 6)[:6]
        if nombre not in self.ubicaciones:
            raise NameError(f"Ubicación no definida: {nombre} (usa HERE {nombre} o SET {nombre} = TRANS(...))")
        return list(self.ubicaciones[nombre])

    def estado_corto(self) -> str:
        return f"SIM  pot:{'ON' if self.potencia else 'off'}  vel:{self.velocidad:g}%"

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
        import textwrap
        cuerpo = textwrap.dedent("\n".join(lineas[1:-1])).splitlines()
        self.programas[nombre] = [l for l in cuerpo if l.strip()]
        return Resultado(f"Programa {nombre} cargado ({len(self.programas[nombre])} líneas)")

    def _ejecutar_programa(self, arg: str) -> Resultado:
        nombre = re.sub(r"\(.*\)", "", arg).strip().upper()
        if nombre not in self.programas:
            raise NameError(f"Programa no encontrado: {nombre}")
        salida = []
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

    def _correr(self, lineas, salida, profundidad):
        if profundidad > 20:
            raise ValueError("Demasiada anidación / recursión")
        i, pasos = 0, 0
        while i < len(lineas):
            pasos += 1
            if pasos > 10000:
                raise ValueError("Programa detenido: más de 10000 pasos (¿ciclo infinito?)")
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

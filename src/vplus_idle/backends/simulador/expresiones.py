"""Evaluador seguro de expresiones de V+ (sin eval de Python)."""

import ast
import math
import operator
import re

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

    # strip() después de convertir: "NOT x" queda como " not x" y ast lo toma como indentación
    return _ev(ast.parse(_a_python(expr.strip()).strip(), mode="eval"))

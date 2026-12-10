"""Palabras clave de V+ / eV+ y resaltado de sintaxis con Pygments."""

from pygments.lexer import RegexLexer, words
from pygments.token import Comment, Keyword, Name, Number, Operator, String, Text, Punctuation

COMANDOS_MONITOR = [
    "ABORT", "CALIBRATE", "CYCLE.END", "DIRECTORY", "DISABLE", "DO", "EDIT",
    "ENABLE", "EXECUTE", "HERE", "LISTL", "LISTP", "LISTR", "LISTS", "LOAD",
    "POWER", "PROCEED", "RETRY", "SPEED", "STATUS", "STORE", "TYPE", "WHERE",
    "ZERO", "KILL", "DELETEL", "DELETEP", "DELETER",
]

INSTRUCCIONES = [
    "APPRO", "APPROS", "BREAK", "CALL", "CLOSE", "CLOSEI", "DELAY", "DEPART",
    "DEPARTS", "DETACH", "ATTACH", "ELSE", "END", "FOR", "IF", "MOVE", "MOVES",
    "OPEN", "OPENI", "PAUSE", "PRINT", "READY", "RETURN", "SET", "SIGNAL",
    "STEP", "THEN", "TO", "UNTIL", "WAIT", "WHILE", "AND", "OR", "NOT",
    "PROGRAM",
]

FUNCIONES = ["TRANS", "SHIFT", "DX", "DY", "DZ", "SIN", "COS", "SQRT", "ABS", "INT", "SIG"]

TODAS = sorted(set(COMANDOS_MONITOR + INSTRUCCIONES + FUNCIONES))


class VPlusLexer(RegexLexer):
    name = "V+"
    flags = 2  # re.IGNORECASE
    tokens = {
        "root": [
            (r"^/[a-z]+", Name.Decorator),           # comandos del IDLE (/conectar...)
            (r";.*$", Comment.Single),
            (r"\.(PROGRAM|END)\b", Keyword.Declaration),
            (r'"[^"]*"', String),
            (words(COMANDOS_MONITOR, suffix=r"\b"), Keyword),
            (words(INSTRUCCIONES, suffix=r"\b"), Keyword.Reserved),
            (words(FUNCIONES, suffix=r"\b"), Name.Builtin),
            (r"#[A-Za-z_][\w.]*", Name.Constant),     # puntos de precisión
            (r"\$[A-Za-z_][\w.]*", Name.Variable),   # cadenas
            (r"-?\d+(\.\d+)?", Number),
            (r"[=<>+\-*/^]", Operator),
            (r"[(),]", Punctuation),
            (r"[A-Za-z_][\w.]*", Name),
            (r"\s+", Text),
        ]
    }

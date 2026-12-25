"""Шаг 1. Разрезает строку LaTeX на токены: числа, буквы, команды, знаки."""
import re
from dataclasses import dataclass

from .errors import FormulaError

MAX_LENGTH = 2000

GREEK = {
    "alpha", "beta", "gamma", "delta", "epsilon", "varepsilon", "zeta", "eta", "theta", "vartheta",
    "iota", "kappa", "lambda", "mu", "nu", "xi", "rho", "varrho", "sigma", "tau", "upsilon", "phi",
    "varphi", "chi", "psi", "omega", "Gamma", "Delta", "Theta", "Lambda", "Xi", "Pi", "Sigma",
    "Upsilon", "Phi", "Psi", "Omega",
}
_UNICODE = {
    "α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "ε": "varepsilon", "ϵ": "epsilon",
    "ζ": "zeta", "η": "eta", "θ": "theta", "ϑ": "vartheta", "ι": "iota", "κ": "kappa", "λ": "lambda",
    "μ": "mu", "µ": "mu", "ν": "nu", "ξ": "xi", "π": "pi", "ρ": "rho", "σ": "sigma", "τ": "tau",
    "υ": "upsilon", "φ": "varphi", "ϕ": "phi", "χ": "chi", "ψ": "psi", "ω": "omega", "Γ": "Gamma",
    "Δ": "Delta", "Θ": "Theta", "Λ": "Lambda", "Ξ": "Xi", "Π": "Pi", "Σ": "Sigma", "Υ": "Upsilon",
    "Φ": "Phi", "Ψ": "Psi", "Ω": "Omega",
}
_UNICODE_OPS = {"·": "*", "⋅": "*", "×": "*", "−": "-", "–": "-"}

_NUMBER = re.compile(r"\d+(?:\.\d*)?|\.\d+")
_SCIENTIFIC = re.compile(r"(?:\d+(?:\.\d*)?|\.\d+)[eE][+-]?\d")
_DECIMAL_COMMA = re.compile(r"\d+(?:,|\{,\})\d")
_COMMAND = re.compile(r"\\([A-Za-z]+)")
_SIZES = re.compile(r"(?:left|right|[bB]igg?[lrm]?)$")
_IGNORED = {"displaystyle", "textstyle", "quad", "qquad", "limits"}


@dataclass(frozen=True)
class Token:
    kind: str    # NUM, SYM (буква), CMD (команда), OP (знак), EOF
    value: str
    pos: int


def tokenize(text):
    if len(text) > MAX_LENGTH:
        raise FormulaError("too_long", MAX_LENGTH)
    tokens = []
    i, end = 0, len(text)

    def add(kind, value, pos):
        tokens.append(Token(kind, value, pos))

    while i < end:
        ch = text[i]
        if ch.isspace() or ch in "~$":
            i += 1
        elif ch.isascii() and ch.isdigit() or ch == ".":
            # в индексе запятая разрешена: \Omega_{1,0}
            in_index = _inside_index(tokens)
            if _SCIENTIFIC.match(text, i) and not in_index:
                raise FormulaError("sci", text=text, pos=i)
            if _DECIMAL_COMMA.match(text, i) and not in_index:
                raise FormulaError("decimal_comma", text=text, pos=i)
            m = _NUMBER.match(text, i)
            if not m:
                raise FormulaError("bad_char", ch, text=text, pos=i)
            add("NUM", m.group(), i)
            i = m.end()
        elif ch == "\\":
            i = _command(text, i, add)
        elif ch.isascii() and ch.isalpha():
            add("SYM", ch, i)
            i += 1
        elif ch in _UNICODE:
            name = _UNICODE[ch]
            add("CMD" if name == "pi" else "SYM", name, i)
            i += 1
        elif ch in _UNICODE_OPS:
            add("OP", _UNICODE_OPS[ch], i)
            i += 1
        elif ch in "+-*/^_(){}[]|,=":
            add("OP", ch, i)
            i += 1
        elif "\u0400" <= ch <= "\u04ff":
            raise FormulaError("cyrillic", ch, text=text, pos=i)
        else:
            raise FormulaError("bad_char", ch, text=text, pos=i)
    add("EOF", "", end)
    return tokens


def _command(text, i, add):
    """Читает то, что начинается с обратной косой черты; возвращает новую позицию."""
    following = text[i + 1:i + 2]
    if following and following in ",;:! ":
        return i + 2                                  # пробелы LaTeX
    if following and following in "{}|":
        add("OP", {"{": r"\{", "}": r"\}", "|": "|"}[following], i)
        return i + 2
    if following and following in "[]" and (i == 0 or not text[i + 2:].strip()):
        return i + 2                                  # \[ формула \]
    m = _COMMAND.match(text, i)
    if not m:
        raise FormulaError("bad_char", "\\" + following, text=text, pos=i)
    name = m.group(1)
    if _SIZES.match(name):                            # \left( , \bigr) - размер скобки не важен
        j = m.end()
        while text[j:j + 1].isspace():
            j += 1
        if not re.match(r"[()\[\]|]|\\[{}|]|\\[lr]vert(?![A-Za-z])", text[j:]):
            raise FormulaError("delimiter", name, text=text, pos=i)
    elif name in ("cdot", "times"):
        add("OP", "*", i)
    elif name in ("lvert", "rvert", "vert"):
        add("OP", "|", i)
    elif name in GREEK:
        add("SYM", name, i)
    elif name not in _IGNORED:
        add("CMD", {"dfrac": "frac", "tfrac": "frac", "cfrac": "frac"}.get(name, name), i)
    return m.end()


def _inside_index(tokens):
    """Находимся ли мы сейчас внутри _{ ... }."""
    depth = 0
    for k in range(len(tokens) - 1, -1, -1):
        t = tokens[k]
        if t.kind == "OP" and t.value == "}":
            depth += 1
        elif t.kind == "OP" and t.value == "{":
            if depth == 0:
                return k > 0 and tokens[k - 1].kind == "OP" and tokens[k - 1].value == "_"
            depth -= 1
    return False

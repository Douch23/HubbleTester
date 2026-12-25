"""Дерево формулы и три действия над ним.

    to_latex  - показать человеку, как программа поняла формулу;
    to_sympy  - получить выражение для быстрых вычислений и производных;
    evaluate  - посчитать напрямую в numpy и найти, где именно формула ломается.

to_sympy и evaluate написаны независимо: сравнение их ответов ловит ошибки в самой программе.
"""
from dataclasses import dataclass, field

import numpy as np
import sympy as sp

from .lambert import LambertW0, LambertWm1, w0, wm1


@dataclass(frozen=True)
class Node:
    pos: int = field(compare=False, kw_only=True, default=0)


@dataclass(frozen=True)
class Num(Node):
    text: str


@dataclass(frozen=True)
class Const(Node):
    name: str                  # "e" или "pi"


@dataclass(frozen=True)
class Var(Node):
    name: str                  # каноническое имя: "z", "Omega_m"


@dataclass(frozen=True)
class Neg(Node):
    arg: Node


@dataclass(frozen=True)
class Add(Node):
    terms: tuple


@dataclass(frozen=True)
class Mul(Node):
    factors: tuple


@dataclass(frozen=True)
class Div(Node):
    num: Node
    den: Node


@dataclass(frozen=True)
class Pow(Node):
    base: Node
    exp: Node


@dataclass(frozen=True)
class Root(Node):
    arg: Node
    index: Node


@dataclass(frozen=True)
class Func(Node):
    name: str
    arg: Node


@dataclass(frozen=True)
class Log(Node):
    base: Node
    arg: Node


@dataclass(frozen=True)
class Spec:
    """Описание функции: запись в LaTeX, sympy, numpy, область определения, код ошибки."""
    latex: str
    sympy: object
    numpy: object
    domain: object = None
    code: str = "overflow"


def _nonzero_sin(x):
    return np.sin(x) != 0


FUNCTIONS = {
    "exp": Spec(r"\exp", sp.exp, np.exp),
    "ln": Spec(r"\ln", sp.log, np.log, lambda x: x > 0, "dom_log"),
    "sin": Spec(r"\sin", sp.sin, np.sin),
    "cos": Spec(r"\cos", sp.cos, np.cos),
    "tan": Spec(r"\tan", sp.tan, np.tan),
    "cot": Spec(r"\cot", sp.cot, lambda x: 1 / np.tan(x), _nonzero_sin, "div_zero"),
    "sinh": Spec(r"\sinh", sp.sinh, np.sinh),
    "cosh": Spec(r"\cosh", sp.cosh, np.cosh),
    "tanh": Spec(r"\tanh", sp.tanh, np.tanh),
    "coth": Spec(r"\coth", sp.coth, lambda x: 1 / np.tanh(x), lambda x: x != 0, "div_zero"),
    "arcsin": Spec(r"\arcsin", sp.asin, np.arcsin, lambda x: abs(x) <= 1, "dom_arc"),
    "arccos": Spec(r"\arccos", sp.acos, np.arccos, lambda x: abs(x) <= 1, "dom_arc"),
    "arctan": Spec(r"\arctan", sp.atan, np.arctan),
    "arsinh": Spec(r"\operatorname{arsinh}", sp.asinh, np.arcsinh),
    "arcosh": Spec(r"\operatorname{arcosh}", sp.acosh, np.arccosh, lambda x: x >= 1, "dom_arc"),
    "artanh": Spec(r"\operatorname{artanh}", sp.atanh, np.arctanh, lambda x: abs(x) < 1, "dom_arc"),
    "abs": Spec("", sp.Abs, np.abs),
    "W0": Spec(r"\mathrm{W}_{0}", LambertW0, w0, lambda x: ~np.isnan(w0(x)), "dom_w0"),
    "Wm1": Spec(r"\mathrm{W}_{-1}", LambertWm1, wm1, lambda x: ~np.isnan(wm1(x)), "dom_wm1"),
}


def children(node):
    match node:
        case Neg(arg=a) | Func(arg=a):
            return (a,)
        case Add(terms=t):
            return t
        case Mul(factors=f):
            return f
        case Div(num=a, den=b) | Pow(base=a, exp=b) | Log(base=a, arg=b) | Root(arg=a, index=b):
            return (a, b)
    return ()


def variables(node):
    if isinstance(node, Var):
        return {node.name}
    return set().union(*(variables(c) for c in children(node)))


# --- запись для человека -----------------------------------------------------
def to_latex(node, names):
    """names: каноническое имя -> запись в LaTeX. Все умножения показаны явно."""
    def show(n):
        return to_latex(n, names)

    def wrap(n, kinds):
        return rf"\left({show(n)}\right)" if isinstance(n, kinds) else show(n)

    match node:
        case Num(text=t):
            return t
        case Const(name=name):
            return r"\pi" if name == "pi" else r"\mathrm{e}"
        case Var(name=name):
            return names[name]
        case Neg(arg=a):
            return "-" + wrap(a, (Add, Neg))
        case Add(terms=terms):
            out = wrap(terms[0], Add)
            for t in terms[1:]:
                minus = isinstance(t, Neg)
                out += " - " + wrap(t.arg, (Add, Neg)) if minus else " + " + wrap(t, Add)
            return out
        case Mul(factors=factors):
            return r" \cdot ".join(wrap(f, (Add, Neg, Mul)) for f in factors)
        case Div(num=a, den=b):
            return rf"\frac{{{show(a)}}}{{{show(b)}}}"
        case Pow(base=b, exp=e):
            simple = isinstance(b, (Num, Const, Var)) or isinstance(b, Func) and b.name == "abs"
            return (show(b) if simple else rf"\left({show(b)}\right)") + f"^{{{show(e)}}}"
        case Root(arg=a, index=i):
            return rf"\sqrt{{{show(a)}}}" if i == Num("2") else rf"\sqrt[{show(i)}]{{{show(a)}}}"
        case Log(base=b, arg=a):
            return rf"\log_{{{show(b)}}}\left({show(a)}\right)"
        case Func(name="abs", arg=a):
            return rf"\left|{show(a)}\right|"
        case Func(name=name, arg=a):
            return rf"{FUNCTIONS[name].latex}\left({show(a)}\right)"
    raise TypeError(node)


# --- sympy -------------------------------------------------------------------
def to_sympy(node, symbols):
    def go(n):
        return to_sympy(n, symbols)

    match node:
        case Num(text=t):
            return sp.Rational(t)
        case Const(name=name):
            return sp.pi if name == "pi" else sp.E
        case Var(name=name):
            return symbols[name]
        case Neg(arg=a):
            return -go(a)
        case Add(terms=terms):
            return sp.Add(*map(go, terms))
        case Mul(factors=factors):
            return sp.Mul(*map(go, factors))
        case Div(num=a, den=b):
            return go(a) / go(b)
        case Pow(base=b, exp=e):
            base, power = go(b), go(e)
            if base.is_Rational and power.is_Rational and abs(power) > 1000:
                base = sp.Float(base, 30)     # точная дробь содержала бы миллионы цифр
            return base ** power
        case Root(arg=a, index=i):
            return go(a) ** (1 / go(i))
        case Log(base=b, arg=a):
            return sp.log(go(a)) / sp.log(go(b))
        case Func(name=name, arg=a):
            return FUNCTIONS[name].sympy(go(a))
    raise TypeError(node)


# --- прямое вычисление с поиском проблем ----------------------------------------
@dataclass(frozen=True)
class Problem:
    """Где и почему формула не вычислилась. mask - в каких точках."""
    code: str
    pos: int
    mask: object


def evaluate(node, values, problems=None):
    """values: имя -> число или массив. Найденные проблемы дописываются в список problems."""
    problems = [] if problems is None else problems

    def go(n):
        return evaluate(n, values, problems)

    def checked(result, inputs, conditions):
        """conditions: пары (условие, код ошибки). Сообщаем только о месте, где сломалось впервые."""
        healthy = np.asarray(True)
        for x in inputs:
            healthy = healthy & np.isfinite(x)
        for ok, code in (*conditions, (np.isfinite(result), "overflow")):
            bad = healthy & ~np.asarray(ok)
            if np.any(bad):
                problems.append(Problem(code, node.pos, bad))
                healthy = healthy & ~bad
                result = np.where(bad, np.nan, result)
        return result

    with np.errstate(all="ignore"):
        match node:
            case Num(text=t):
                return checked(np.float64(t), (), ())
            case Const(name=name):
                return np.float64(np.pi if name == "pi" else np.e)
            case Var(name=name):
                return np.asarray(values[name], dtype=float)
            case Neg(arg=a):
                return -go(a)
            case Add(terms=terms):
                parts = [go(t) for t in terms]
                return checked(sum(parts[1:], parts[0]), parts, ())
            case Mul(factors=factors):
                parts = [go(f) for f in factors]
                result = parts[0]
                for p in parts[1:]:
                    result = result * p
                return checked(result, parts, ())
            case Div(num=a, den=b):
                x, y = go(a), go(b)
                return checked(np.divide(x, y), (x, y), ((y != 0, "div_zero"),))
            case Pow(base=b, exp=e):
                return _power(go(b), go(e), checked)
            case Root(arg=a, index=i):
                x, n = go(a), go(i)
                x = checked(x, (x, n), ((n != 0, "div_zero"), (x >= 0, "dom_pow")))
                return _power(x, np.divide(1.0, n), checked)
            case Log(base=b, arg=a):
                base, x = go(b), go(a)
                conditions = ((base > 0, "dom_log"), (x > 0, "dom_log"), (base != 1, "div_zero"))
                return checked(np.log(x) / np.log(base), (base, x), conditions)
            case Func(name=name, arg=a):
                x, spec = go(a), FUNCTIONS[name]
                conditions = ((spec.domain(x), spec.code),) if spec.domain else ()
                return checked(spec.numpy(x), (x,), conditions)
    raise TypeError(node)


def _power(x, p, checked):
    conditions = (((x != 0) | (p >= 0), "div_zero"),
                  ((x >= 0) | (p == np.floor(p)), "dom_pow"))
    return checked(np.power(x, p), (x, p), conditions)

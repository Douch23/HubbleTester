"""Шаг 3. Готовая формула H(z): проверки, вычисление, производные.

    from hubbletester.formula import parse_hubble
    f = parse_hubble(r"H_0\\sqrt{\\Omega_m(1+z)^3 + 1 - \\Omega_m}", ["H_0", r"\\Omega_m"])
    f(z, {"H_0": 70, "Omega_m": 0.3})
"""
from dataclasses import dataclass

import numpy as np
import sympy as sp

from . import nodes
from ..texts import say
from .errors import FormulaError
from .lambert import NUMPY_FUNCTIONS
from .parser import Parser, parameter_name


@dataclass(frozen=True)
class Issue:
    """Проблема при конкретных значениях параметров: что случилось, где в формуле и при каком z."""
    code: str
    pos: int
    z: float

    def message(self, lang=None):
        return say(f"formula.{self.code}", lang=lang) + " " + say("formula.first_at", f"{self.z:.4g}", lang=lang)


class HubbleFormula:
    """Результат parse_hubble.

    source     исходная строка
    name       название модели для графиков и отчета, может быть пустым
    params     {имя в программе: запись в LaTeX}, например {"Omega_m": "\\\\Omega_m"}
    readback   формула так, как ее поняла программа (LaTeX, все умножения видны)
    expr       выражение sympy
    """

    def __init__(self, source, tree, params, notes, name=""):
        self.source, self.tree, self.params, self.name = source, tree, params, name
        self._notes = notes
        self.readback = nodes.to_latex(tree, {"z": "z", **params})
        self.symbols = {name: sp.Symbol(name, real=True) for name in ("z", *params)}
        self.expr = nodes.to_sympy(tree, self.symbols)
        self._compiled = {}

    def notes(self, lang=None):
        """Замечания, которые стоит показать рядом с формулой."""
        return [say(f"formula.{code}", *args, lang=lang) for code, args in self._notes]

    def function(self, order=0):
        """Быстрая функция f(z, values) для H(z) или ее производной порядка order по z."""
        if order not in self._compiled:
            # вторая производная |x| содержит дельта-функцию: она равна нулю везде, кроме самой точки излома
            expr = sp.diff(self.expr, self.symbols["z"], order).replace(sp.DiracDelta, lambda *_: sp.Integer(0))
            raw = sp.lambdify(list(self.symbols.values()), expr, [NUMPY_FUNCTIONS, "numpy"], cse=True)
            self._compiled[order] = self._wrap(raw)
        return self._compiled[order]

    def _wrap(self, raw):
        def compute(z, values):
            z, numbers = self._inputs(z, values)
            with np.errstate(all="ignore"):
                result = np.asarray(raw(z, *numbers.values()))
            if np.iscomplexobj(result):
                result = np.where(result.imag == 0, result.real, np.nan)
            return np.array(np.broadcast_to(result, z.shape), dtype=float)[()]
        return compute

    def _inputs(self, z, values):
        missing = [name for name in self.params if name not in values]
        if missing:
            raise FormulaError("values", ", ".join(missing))
        # np.float64, а не float: у float отрицательное число в дробной степени стало бы комплексным
        return np.asarray(z, dtype=float), {n: np.float64(values[n]) for n in self.params}

    def __call__(self, z, values):
        """H(z). Там, где формула не определена, возвращается nan (а не ошибка)."""
        return self.function(0)(z, values)

    def check(self, z, values):
        """Список проблем (Issue) на сетке z; пустой список означает, что все в порядке."""
        z, numbers = self._inputs(z, values)
        z = np.atleast_1d(z)
        found = []
        h = np.broadcast_to(nodes.evaluate(self.tree, {"z": z, **numbers}, found), z.shape)
        with np.errstate(invalid="ignore"):
            if np.any(h <= 0):
                found.append(nodes.Problem("not_positive", self.tree.pos, h <= 0))
        issues = []
        for p in found:
            first = z[np.broadcast_to(p.mask, z.shape)].min()
            issue = Issue(p.code, p.pos, float(first))
            if issue not in issues:
                issues.append(issue)
        return issues


def parse_hubble(latex, params, name=""):
    """Разбирает формулу H(z) и проверяет ее. params - список имен параметров в LaTeX.

    name: название модели, например "wCDM". Его показывают графики и отчет.

    При любой ошибке бросает FormulaError с понятным текстом и местом в формуле.
    """
    names = {}
    for raw in params:
        name, shown = parameter_name(raw)
        if name in names:
            raise FormulaError("param_twice", shown)
        names[name] = shown

    parser = Parser(latex, names)
    tree = parser.formula()
    used = nodes.variables(tree)
    unused = [shown for name, shown in names.items() if name not in used]
    if unused:
        raise FormulaError("param_unused", ", ".join(unused))
    if "z" not in used:
        raise FormulaError("no_z")
    _check_constants(tree, latex)

    formula = HubbleFormula(latex, tree, names, parser.notes, name)
    if formula.expr.has(sp.zoo, sp.nan, sp.oo, -sp.oo):      # например, 1/(z - z)
        raise FormulaError("div_zero")
    if formula.expr.has(sp.I):
        raise FormulaError("dom_pow")
    _compare_two_ways(formula)
    return formula


def _check_constants(node, text):
    """Части формулы без букв должны вычисляться: ловит \\frac{1}{0}, \\sqrt{-1}, W_0(-1)."""
    if nodes.variables(node):
        for child in nodes.children(node):
            _check_constants(child, text)
        return
    problems = []
    nodes.evaluate(node, {}, problems)
    if problems:
        raise FormulaError(problems[0].code, text=text, pos=problems[0].pos)


def _compare_two_ways(formula, points=40):
    """Сравнивает sympy и прямое вычисление по дереву при случайных параметрах."""
    rng = np.random.default_rng(0)
    comparable = different = 0
    for _ in range(points):
        values = {name: rng.uniform(0.05, 1.5) for name in formula.params}
        z = rng.uniform(0.0, 3.0, 5)
        a = formula(z, values)
        b = np.broadcast_to(nodes.evaluate(formula.tree, {"z": z, **values}), z.shape)
        both = np.isfinite(a) & np.isfinite(b)
        comparable += both.sum()
        different += (np.abs(a - b)[both] > 1e-6 * np.maximum(np.abs(a), np.abs(b))[both]).sum()
    # одиночные расхождения бывают от вычитания почти равных чисел
    if different > comparable / 2:
        raise FormulaError("mismatch")

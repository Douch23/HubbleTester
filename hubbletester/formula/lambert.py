"""Функция Ламберта W: решение уравнения W * exp(W) = x.

Вещественных ветвей две:
    W_0(x)     при x >= -1/e       (значения W >= -1)
    W_{-1}(x)  при -1/e <= x < 0   (значения W <= -1)
Вне области возвращается nan. scipy там даёт комплексное число, и отбросить его мнимую
часть значило бы молча получить неверный ответ.
"""
import numpy as np
import sympy as sp
from scipy.special import lambertw

BRANCH_POINT = -np.exp(-1.0)
_ROUNDING = 1e-15          # -1/e, посчитанное с округлением, всё ещё считается точкой ветвления


def _real_branch(x, k):
    x = np.asarray(x, dtype=float)
    inside = x >= BRANCH_POINT - _ROUNDING
    if k == -1:
        inside = inside & (x < 0)
    safe = np.where(inside, np.maximum(x, BRANCH_POINT), np.nan)
    # у самой точки ветвления scipy может дать nan или крошечную мнимую часть
    at_branch = inside & (np.abs(x - BRANCH_POINT) <= _ROUNDING)
    value = np.where(at_branch, -1.0, lambertw(safe, k).real)
    return np.where(inside, value, np.nan)[()]


def w0(x):
    return _real_branch(x, 0)


def wm1(x):
    return _real_branch(x, -1)


class LambertW0(sp.Function):
    """Ветвь W_0 для sympy. Производная записана так, чтобы не было 0/0 при x = 0."""
    nargs = 1

    @classmethod
    def eval(cls, x):
        if x.is_zero:
            return sp.Integer(0)

    def fdiff(self, argindex=1):
        return sp.exp(-self) / (1 + self)


class LambertWm1(sp.Function):
    """Ветвь W_{-1} для sympy."""
    nargs = 1

    def fdiff(self, argindex=1):
        return sp.exp(-self) / (1 + self)


NUMPY_FUNCTIONS = {"LambertW0": w0, "LambertWm1": wm1}

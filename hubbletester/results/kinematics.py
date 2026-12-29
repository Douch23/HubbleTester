"""Как расширяется Вселенная в модели: q(z), j(z), ω_eff(z), Om(z) и переход к ускорению.

    q = -1 + (1+z) H'/H                                  параметр замедления
    j = 1 - 2(1+z) H'/H + (1+z)² (H'² + H·H'')/H²        параметр рывка, в ΛCDM равен 1
    ω_eff = -1 + (2/3)(1+z) H'/H = (2q - 1)/3            давление / плотность всей Вселенной вместе
    Om = (H²/H²(0) - 1) / ((1+z)³ - 1)                   в плоской ΛCDM постоянна и равна Ω_m

ω_eff описывает все содержимое плоской Вселенной, а не одну темную энергию. Производные H берутся точно, из
формулы, а не численно. При z = 0 в Om(z) получается 0/0, там берется предел 2(1 + q)/3. Диагностику Om(z) предложили
Sahni, Shafieloo, Starobinsky (2008), arXiv:0807.3548.
"""
import warnings
from dataclasses import dataclass

import numpy as np

from ..sampling.result import weighted_interval

Z_MAX, STEP = 2.5, 0.01
NAMES = ("q", "j", "w", "Om")


def quantities(formula, values, z):
    """{"q": ..., "j": ..., "w": ..., "Om": ...} при одних значениях параметров."""
    h, first, second = (formula.function(order)(z, values) for order in range(3))
    with np.errstate(all="ignore"):
        a, b = (1 + z) * first / h, (1 + z) ** 2 * second / h
        ratio = (h / formula(0.0, values)) ** 2
        om = np.where(z == 0, 2 / 3 * a, (ratio - 1) / ((1 + z) ** 3 - 1))
        return {"q": a - 1, "j": 1 - 2 * a + a**2 + b, "w": 2 / 3 * a - 1, "Om": om}


def transition_redshift(z, q):
    """z последнего перехода к ускорению: ближайшее к нам z, где q меняет знак с минуса на плюс. nan: его нет."""
    crossing = np.flatnonzero((q[:-1] < 0) & (q[1:] >= 0))
    if not len(crossing):
        return np.nan
    i = crossing[0]
    return z[i] - q[i] * (z[i + 1] - z[i]) / (q[i + 1] - q[i])


@dataclass(frozen=True)
class Kinematics:
    """Кривые для точек цепочки: curves["q"] и другие имеют размер (число точек, число z)."""
    z: np.ndarray
    curves: dict
    transitions: np.ndarray

    def band(self, name):
        """(нижняя граница 68%, медиана, верхняя граница) при каждом z."""
        with warnings.catch_warnings():         # при некоторых z формула может быть не определена нигде: там nan
            warnings.simplefilter("ignore", RuntimeWarning)
            return np.nanpercentile(self.curves[name], [15.865, 50, 84.135], axis=0)

    def at(self, name, z):
        """Значение при z: (медиана, ошибка вверх, ошибка вниз)."""
        return _interval(self.curves[name][:, self._column(z)])

    def now(self, name):
        return self.at(name, 0)

    def om_change(self, z=1):
        """Om(0) - Om(z) с ошибками; разность берется в каждой точке цепочки. В плоской ΛCDM это точный ноль."""
        om = self.curves["Om"]
        return _interval(np.round(om[:, 0] - om[:, self._column(z)], 10) + 0.0)      # без шума округления и без -0

    def _column(self, z):
        return int(np.argmin(np.abs(self.z - z)))

    @property
    def transition_share(self):
        """Доля точек цепочки, в которых переход к ускорению есть на 0 < z < Z_MAX."""
        return float(np.isfinite(self.transitions).mean())

    def transition(self):
        """z перехода: (медиана, ошибка вверх, ошибка вниз). None, если перехода нет в большинстве точек."""
        return _interval(self.transitions) if self.transition_share > 0.5 else None


def _interval(values):
    values = values[np.isfinite(values)]
    return tuple(map(float, weighted_interval(values, np.ones(len(values))))) if len(values) else None


def kinematics(fit, count=2000):
    """Считает q, j, ω_eff, Om и z перехода по count точкам цепочки."""
    z = np.linspace(0, Z_MAX, round(Z_MAX / STEP) + 1)
    rows = [quantities(fit.formula, dict(zip(fit.names, point)), z) for point in fit.draw(count)]
    curves = {name: np.array([row[name] for row in rows]) for name in NAMES}
    return Kinematics(z, curves, np.array([transition_redshift(z, q) for q in curves["q"]]))

"""Общий вид результата подгонки: одинаковый для пробного фита и для Cobaya."""
from dataclasses import dataclass

import numpy as np
from scipy.optimize import minimize

from .messages import SIDES, text


@dataclass(frozen=True)
class Fit:
    """Результат подгонки.

    samples   значения параметров, по строке на точку цепочки (порядок столбцов как в names)
    weights   вес каждой строки
    best      параметры с наименьшим chi2
    chi2      наименьший chi2, chi2_mean средний по цепочке (нужен для DIC)
    """
    formula: object
    priors: dict
    settings: object
    samples: np.ndarray
    weights: np.ndarray
    best: dict
    chi2: float
    chi2_mean: float
    n_data: int
    converged: bool

    @property
    def names(self):
        return list(self.priors)

    def interval(self, name):
        """(медиана, ошибка вверх, ошибка вниз): 68% вероятности вокруг медианы."""
        return weighted_interval(self.samples[:, self.names.index(name)], self.weights)

    def draw(self, count):
        """count точек цепочки, выбранных равномерно с учётом весов (для графиков)."""
        cumulative = np.cumsum(self.weights) / self.weights.sum()
        rows = np.searchsorted(cumulative, (np.arange(count) + 0.5) / count)
        return self.samples[np.minimum(rows, len(self.samples) - 1)]

    def warnings(self, lang="ru"):
        out = [] if self.converged else [text("not_converged", (), lang)]
        for name, (low, high) in self.priors.items():
            values = self.samples[:, self.names.index(name)]
            counts, _ = np.histogram(values, bins=20, range=(low, high), weights=self.weights)
            for side, count, bound in zip(SIDES[lang], (counts[0], counts[-1]), (low, high)):
                if count > 0.2 * counts.max():
                    out.append(text("edge", (name, side, bound), lang))
        return out

    def summary(self):
        """Строки под таблицей."""
        return [f"chi2 = {self.chi2:.2f}, точек {self.n_data}, параметров {len(self.names)}, "
                f"seed = {self.settings.seed}"]

    def table(self):
        """Текстовая таблица с результатом."""
        lines = [f"{'параметр':<12}{'медиана':>10}{'+1σ':>9}{'-1σ':>9}{'лучшая точка':>15}"]
        for name in self.names:
            middle, up, down = self.interval(name)
            lines.append(f"{name:<12}{middle:>10.4g}{up:>9.3g}{down:>9.3g}{self.best[name]:>15.4g}")
        return "\n".join([*lines, *self.summary(), *("Внимание: " + w for w in self.warnings())])


def weighted_interval(values, weights):
    """(медиана, ошибка вверх, ошибка вниз) для значений с весами."""
    order = np.argsort(values, kind="stable")
    weights = weights[order]
    position = (np.cumsum(weights) - weights / 2) / weights.sum()
    low, middle, high = np.interp([0.15865, 0.5, 0.84135], position, values[order])
    return middle, high - middle, middle - low


def compare(results):
    """Таблица с результатами рядом: строка на расчёт. results: {подпись: Fit}."""
    names = list(dict.fromkeys(name for fit in results.values() for name in fit.names))
    rows = [["данные", *names]]
    for label, fit in results.items():
        cells = ["{:.4g} +{:.2g} -{:.2g}".format(*fit.interval(name)) if name in fit.names else "нет"
                 for name in names]
        rows.append([label, *cells])
    widths = [max(map(len, column)) for column in zip(*rows)]
    return "\n".join("  ".join(cell.ljust(width) for cell, width in zip(row, widths)).rstrip() for row in rows)


def improve_best(log_posterior, start, scale):
    """Уточняет максимум, начиная с точки start. scale: характерный шаг по каждому параметру."""
    found = minimize(lambda t: -log_posterior(start + t * scale), np.zeros(len(start)), method="Nelder-Mead",
                     options={"xatol": 1e-6, "fatol": 1e-8, "maxiter": 2000 * len(start)})
    return start + found.x * scale if -found.fun >= log_posterior(start) else start

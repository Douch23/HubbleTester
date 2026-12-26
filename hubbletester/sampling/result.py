"""Общий вид результата подгонки: одинаковый для пробного фита и для Cobaya."""
from dataclasses import dataclass

import numpy as np
from scipy.optimize import minimize

from ..texts import say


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
        """count точек цепочки, выбранных равномерно с учетом весов (для графиков)."""
        cumulative = np.cumsum(self.weights) / self.weights.sum()
        rows = np.searchsorted(cumulative, (np.arange(count) + 0.5) / count)
        return self.samples[np.minimum(rows, len(self.samples) - 1)]

    def warnings(self, titles=None):
        """Чему в результате не стоит доверять. titles: {имя параметра: как его показать}."""
        out = [] if self.converged else [say("fit.not_converged")]
        for name, (low, high) in self.priors.items():
            values = self.samples[:, self.names.index(name)]
            counts, _ = np.histogram(values, bins=20, range=(low, high), weights=self.weights)
            for side, count, bound in (("low", counts[0], low), ("high", counts[-1], high)):
                if count > 0.2 * counts.max():
                    out.append(say(f"fit.edge_{side}", (titles or {}).get(name, name), f"{bound:g}".replace("-", "−")))
        return out

    def summary(self):
        """Строки под таблицей."""
        return [say("summary.fit", chi2=f"{self.chi2:.2f}", points=self.n_data, parameters=len(self.names),
                    seed=self.settings.seed)]

    def table(self):
        """Текстовая таблица с результатом."""
        lines = [f"{say('common.parameter'):<12}{say('summary.median'):>10}{'+1σ':>9}{'-1σ':>9}"
                 f"{say('summary.best'):>17}"]
        for name in self.names:
            middle, up, down = self.interval(name)
            lines.append(f"{name:<12}{middle:>10.4g}{up:>9.3g}{down:>9.3g}{self.best[name]:>17.4g}")
        return "\n".join([*lines, *self.summary(), *(say("summary.attention", w) for w in self.warnings())])


def weighted_interval(values, weights):
    """(медиана, ошибка вверх, ошибка вниз) для значений с весами."""
    order = np.argsort(values, kind="stable")
    weights = weights[order]
    position = (np.cumsum(weights) - weights / 2) / weights.sum()
    low, middle, high = np.interp([0.15865, 0.5, 0.84135], position, values[order])
    return middle, high - middle, middle - low


def compare(results):
    """Таблица с результатами рядом: строка на расчет. results: {подпись: Fit}."""
    names = list(dict.fromkeys(name for fit in results.values() for name in fit.names))
    rows = [[say("common.data"), *names]]
    for label, fit in results.items():
        cells = ["{:.4g} +{:.2g} -{:.2g}".format(*fit.interval(name)) if name in fit.names else say("common.none")
                 for name in names]
        rows.append([label, *cells])
    widths = [max(map(len, column)) for column in zip(*rows)]
    return "\n".join("  ".join(cell.ljust(width) for cell, width in zip(row, widths)).rstrip() for row in rows)


def improve_best(log_posterior, start, scale):
    """Уточняет максимум, начиная с точки start. scale: характерный шаг по каждому параметру."""
    found = minimize(lambda t: -log_posterior(start + t * scale), np.zeros(len(start)), method="Nelder-Mead",
                     options={"xatol": 1e-6, "fatol": 1e-8, "maxiter": 2000 * len(start)})
    return start + found.x * scale if -found.fun >= log_posterior(start) else start

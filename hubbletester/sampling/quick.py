"""Быстрый пробный фит (emcee): за секунды показывает, подходит ли модель данным.

    result = quick_fit(formula, {"H_0": (50, 90), "Omega_m": (0.1, 0.5)}, [likelihood])
    print(result.table())

Окончательные числа для статьи считает Cobaya, этот фит нужен до неё.
"""
from dataclasses import dataclass

import emcee
import numpy as np
from scipy.optimize import minimize

MESSAGES = {
    "no_prior": ("Не заданы приоры: {0}.", "Priors are missing: {0}."),
    "extra_prior": ("Приоры заданы для параметров, которых нет в формуле: {0}. В формуле есть: {1}.",
                    "Priors are given for parameters not in the formula: {0}. The formula has: {1}."),
    "bad_prior": ("Приор {0}: нижняя граница должна быть меньше верхней.",
                  "Prior of {0}: the lower bound must be below the upper one."),
    "undefined": ("Во всей области приоров H(z) не определена или не положительна в точках данных. "
                  "Проверьте формулу и приоры.",
                  "H(z) is undefined or not positive at the data points everywhere within the priors. "
                  "Check the formula and the priors."),
    "seed": ("Seed должен быть целым числом от 0 до 4294967295.",
             "The seed must be an integer from 0 to 4294967295."),
    "not_converged": ("Цепочка не успела сойтись: увеличьте max_steps. Числам пока не доверяйте.",
                      "The chain has not converged: increase max_steps. Do not trust the numbers yet."),
    "edge": ("{0}: распределение упирается в {1} границу приора ({2:g}). Интервал зависит от приора.",
             "{0}: the distribution reaches the {1} prior bound ({2:g}). The interval depends on the prior."),
}
SIDES = {"ru": ("нижнюю", "верхнюю"), "en": ("lower", "upper")}


def _text(code, args, lang):
    ru, en = MESSAGES[code]
    return (en if lang == "en" else ru).format(*args)


class FitError(ValueError):
    """Ошибка в настройках подгонки."""

    def __init__(self, code, *args):
        self.code, self.fmt_args = code, args
        super().__init__(self.message("ru"))

    def message(self, lang="ru"):
        return _text(self.code, self.fmt_args, lang)


@dataclass(frozen=True)
class FitSettings:
    """Настройки пробного фита. Одинаковые настройки и seed дают одинаковый результат."""
    seed: int = 89889
    min_steps: int = 2000
    max_steps: int = 20000

    def __post_init__(self):
        if not (isinstance(self.seed, (int, np.integer)) and 0 <= self.seed < 2**32):
            raise FitError("seed")


@dataclass(frozen=True)
class QuickFit:
    """Результат quick_fit.

    samples   значения параметров, по строке на точку цепочки (порядок столбцов как в names)
    best      параметры с наименьшим chi2
    """
    formula: object
    priors: dict
    settings: FitSettings
    samples: np.ndarray
    best: dict
    chi2: float
    n_data: int
    converged: bool

    @property
    def names(self):
        return list(self.priors)

    def interval(self, name):
        """(медиана, ошибка вверх, ошибка вниз): 68% вероятности вокруг медианы."""
        low, middle, high = np.percentile(self.samples[:, self.names.index(name)], [15.865, 50, 84.135])
        return middle, high - middle, middle - low

    def warnings(self, lang="ru"):
        out = [] if self.converged else [_text("not_converged", (), lang)]
        for name, (low, high) in self.priors.items():
            values = self.samples[:, self.names.index(name)]
            counts, _ = np.histogram(values, bins=20, range=(low, high))
            for side, count, bound in zip(SIDES[lang], (counts[0], counts[-1]), (low, high)):
                if count > 0.2 * counts.max():
                    out.append(_text("edge", (name, side, bound), lang))
        return out

    def table(self):
        """Текстовая таблица с результатом."""
        lines = [f"{'параметр':<12}{'медиана':>10}{'+1σ':>9}{'-1σ':>9}{'лучшая точка':>15}"]
        for name in self.names:
            middle, up, down = self.interval(name)
            lines.append(f"{name:<12}{middle:>10.4g}{up:>9.3g}{down:>9.3g}{self.best[name]:>15.4g}")
        lines.append(f"chi2 = {self.chi2:.2f}, точек {self.n_data}, параметров {len(self.names)}, "
                     f"seed = {self.settings.seed}")
        return "\n".join(lines + ["Внимание: " + text for text in self.warnings()])


def quick_fit(formula, priors, likelihoods, settings=FitSettings()):
    """Подгоняет параметры формулы под данные. priors: {имя из formula.params: (от, до)}."""
    missing = [name for name in formula.params if name not in priors]
    extra = [name for name in priors if name not in formula.params]
    if extra:
        raise FitError("extra_prior", ", ".join(extra), ", ".join(formula.params))
    if missing:
        raise FitError("no_prior", ", ".join(missing))
    priors = {name: (float(priors[name][0]), float(priors[name][1])) for name in formula.params}
    for name, (low, high) in priors.items():
        if not (np.isfinite([low, high]).all() and low < high):
            raise FitError("bad_prior", name)

    names = list(priors)
    low, high = np.array(list(priors.values())).T
    hubble = formula.function(0)

    def log_posterior(point):
        if (point < low).any() or (point > high).any():
            return -np.inf
        values = dict(zip(names, point))
        return -0.5 * sum(data.chi2(lambda z: hubble(z, values)) for data in likelihoods)

    # старт: лучшие из случайных точек внутри приоров
    walkers = max(32, 4 * len(names))
    rng = np.random.default_rng(settings.seed)
    trial = rng.uniform(low, high, (100 * walkers, len(names)))
    score = np.array([log_posterior(point) for point in trial])
    if np.isfinite(score).sum() < walkers:
        raise FitError("undefined")
    start = trial[np.argsort(-score, kind="stable")[:walkers]]

    sampler = emcee.EnsembleSampler(walkers, len(names), log_posterior)
    sampler.random_state = np.random.RandomState(settings.seed).get_state()
    state, converged, tau = start, False, 1
    while not converged and sampler.iteration < settings.max_steps:
        steps = min(settings.min_steps, settings.max_steps - sampler.iteration)
        state = sampler.run_mcmc(state, steps)
        tau = np.max(sampler.get_autocorr_time(tol=0))      # через сколько шагов цепочка «забывает» прошлое
        converged = bool(sampler.iteration > 50 * tau)
    burn = int(min(5 * tau, sampler.iteration // 2)) if np.isfinite(tau) else sampler.iteration // 2
    samples = sampler.get_chain(discard=burn, flat=True)

    # лучшая точка: уточняем максимум, начиная с лучшей точки цепочки
    chain, log_prob = sampler.get_chain(flat=True), sampler.get_log_prob(flat=True)
    top, scale = chain[log_prob.argmax()], samples.std(axis=0)
    polished = minimize(lambda t: -log_posterior(top + t * scale), np.zeros(len(names)), method="Nelder-Mead",
                        options={"xatol": 1e-6, "fatol": 1e-8, "maxiter": 2000 * len(names)})
    if -polished.fun >= log_prob.max():
        top = top + polished.x * scale
    return QuickFit(formula, priors, settings, samples, dict(zip(names, map(float, top))),
                    float(-2 * log_posterior(top)), sum(data.size for data in likelihoods), converged)

"""Быстрый пробный фит (emcee): за секунды показывает, подходит ли модель данным.

    result = quick_fit(formula, {"H_0": (50, 90), "Omega_m": (0.1, 0.5)}, [likelihood])
    print(result.table())

Окончательные числа для статьи считает Cobaya, этот фит нужен до неё.
"""
from dataclasses import dataclass

import emcee
import numpy as np

from .messages import FitError, check_priors, check_seed
from .result import Fit, improve_best


@dataclass(frozen=True)
class FitSettings:
    """Настройки пробного фита. Одинаковые настройки и seed дают одинаковый результат."""
    seed: int = 89889
    min_steps: int = 2000
    max_steps: int = 20000

    def __post_init__(self):
        check_seed(self.seed)


def quick_fit(formula, priors, likelihoods, settings=FitSettings()):
    """Подгоняет параметры формулы под данные. priors: {имя из formula.params: (от, до)}."""
    priors = check_priors(formula, priors)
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
    kept = sampler.get_log_prob(discard=burn, flat=True)

    # лучшая точка: уточняем максимум, начиная с лучшей точки цепочки
    chain, log_prob = sampler.get_chain(flat=True), sampler.get_log_prob(flat=True)
    top = improve_best(log_posterior, chain[log_prob.argmax()], samples.std(axis=0))
    return Fit(formula, priors, settings, samples, np.ones(len(samples)), dict(zip(names, map(float, top))),
               float(-2 * log_posterior(top)), float(-2 * kept.mean()), sum(data.size for data in likelihoods), converged)

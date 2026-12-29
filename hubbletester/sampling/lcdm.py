"""Плоская ΛCDM: с ней сравнивается модель пользователя.

    reference = run_lcdm(priors, ["CC", "SN"], "runs/lcdm", settings)
"""
import numpy as np

from ..formula import parse_hubble
from .cobaya_run import RunSettings, run_cobaya

FORMULA = r"H_0\sqrt{\Omega_m(1+z)^3 + 1 - \Omega_m}"
# как эти же параметры могут называться в формуле пользователя, и приоры, если их там нет
NAMES = {"H_0": ("H_0", "H0"), "Omega_m": ("Omega_m", "Omega_m0", "Omega_0m", "Omega_M", "Omega_M0")}
PRIORS = {"H_0": (50, 90), "Omega_m": (0.1, 0.5)}


def standard_names(names):
    """{параметр ΛCDM: его имя в формуле пользователя}, только найденные."""
    return {ours: alias for ours, aliases in NAMES.items() for alias in aliases if alias in names}


def lcdm_priors(priors):
    """Приоры H_0 и Omega_m: те же, что у пользователя, иначе LogZ двух моделей нельзя сравнивать."""
    match = standard_names(priors)
    return {name: priors[match[name]] if name in match else default for name, default in PRIORS.items()}


def is_lcdm(formula):
    """Формула пользователя сама является плоской ΛCDM?"""
    match = standard_names(formula.params)
    if len(match) != 2 or len(formula.params) != 2:
        return False
    lcdm, z = parse_hubble(FORMULA, ["H_0", r"\Omega_m"]), np.linspace(0, 3, 31)
    points = [{"H_0": h, "Omega_m": m} for h, m in ((70, 0.3), (55, 0.15), (85, 0.8))]
    return all(np.allclose(lcdm(z, p), formula(z, {match[name]: value for name, value in p.items()}), rtol=1e-9)
               for p in points)


def run_lcdm(priors, datasets, folder, settings=RunSettings(), overwrite=False, nuisance=None):
    """То же, что run_cobaya, но для ΛCDM. priors: приоры модели пользователя, общие параметры берутся из них."""
    formula = parse_hubble(FORMULA, ["H_0", r"\Omega_m"])
    return run_cobaya(formula, lcdm_priors(priors), datasets, folder, settings, overwrite, nuisance)

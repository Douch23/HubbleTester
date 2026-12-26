"""Части HubbleTester, которые Cobaya загружает сама по имени из файла run.yaml.

HubbleTheory по формуле пользователя даёт H(z) и расстояния всем правдоподобиям, которые их попросят. Имена
величин и единицы те же, что у стандартных данных Cobaya, поэтому сверхновые и BAO работают с этой формулой.
Вселенная считается плоской.
"""
import numpy as np
from cobaya.likelihood import Likelihood
from cobaya.theory import Theory
from scipy.constants import c

from ..data import chronometers_33
from ..formula import parse_hubble
from ..likelihoods import ChronometerLikelihood

UNITS = {"km/s/Mpc": 1.0, "1/Mpc": 1e3 / c}
STEP = 0.02                                                 # наибольший шаг интегрирования по z
NODES, WEIGHTS = np.polynomial.legendre.leggauss(3)         # квадратура Гаусса на отрезке [-1, 1]


class HubbleTheory(Theory):
    formula: str        # H(z) в LaTeX
    parameters: list    # имена параметров в LaTeX

    def initialize(self):
        parsed = parse_hubble(self.formula, self.parameters)
        self.names, self.hubble = list(parsed.params), parsed.function(0)
        self.z = self.edges = self.inside = np.array([])

    def get_requirements(self):
        return dict.fromkeys(self.names)

    def must_provide(self, **requirements):
        super().must_provide(**requirements)
        if "Hubble" in requirements:
            self.z = np.union1d(self.z, requirements["Hubble"]["z"])
        if "angular_diameter_distance" in requirements:
            # границы отрезков интегрирования: все нужные z и равномерная сетка между ними
            edges = np.union1d(self.edges, requirements["angular_diameter_distance"]["z"])
            self.edges = np.union1d(edges, np.linspace(0, edges[-1], int(np.ceil(edges[-1] / STEP)) + 1))
            self.half = np.diff(self.edges) / 2
            self.inside = ((self.edges[1:] + self.edges[:-1])[:, None] / 2 + self.half[:, None] * NODES).ravel()

    def get_can_provide(self):
        return ["Hubble", "angular_diameter_distance"]

    def calculate(self, state, want_derived=True, **params):
        hubble = self.hubble(np.concatenate([self.z, self.inside]), params)
        if not (np.isfinite(hubble).all() and (hubble > 0).all()):
            return False                            # Cobaya отбрасывает такую точку
        state["Hubble"], inside = np.split(hubble, [len(self.z)])
        if len(inside):
            # сопутствующее расстояние c∫dz/H в Мпк от 0 до каждой границы
            pieces = c / 1e3 * self.half * ((1 / inside).reshape(-1, len(NODES)) @ WEIGHTS)
            state["distance"] = np.concatenate([[0], np.cumsum(pieces)])

    def get_Hubble(self, z, units="km/s/Mpc"):
        return self.current_state["Hubble"][np.searchsorted(self.z, np.atleast_1d(z))] * UNITS[units]

    def get_angular_diameter_distance(self, z):
        z = np.atleast_1d(z)
        return self.current_state["distance"][np.searchsorted(self.edges, z)] / (1 + z)


def comoving_distance(formula, values, z):
    """Сопутствующее расстояние в Мпк для готовой формулы: тот же интеграл, что и в расчёте (для графиков)."""
    theory = HubbleTheory({"formula": formula.source, "parameters": list(formula.params.values())})
    theory.must_provide(angular_diameter_distance={"z": z})
    state = {}
    if theory.calculate(state, **values) is False:
        return np.full(len(z), np.nan)
    return state["distance"][np.searchsorted(theory.edges, z)]


class Chronometers(Likelihood):
    def initialize(self):
        self.data = ChronometerLikelihood(chronometers_33())

    def get_requirements(self):
        return {"Hubble": {"z": self.data.data.z}}

    def logp(self, **params):
        return -0.5 * self.data.chi2(self.provider.get_Hubble)

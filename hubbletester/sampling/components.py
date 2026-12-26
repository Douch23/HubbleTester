"""Части HubbleTester, которые Cobaya загружает сама по имени из файла run.yaml.

HubbleTheory по формуле пользователя даёт H(z) всем правдоподобиям, которые её попросят. Имя величины
("Hubble") и единицы те же, что у стандартных данных Cobaya, поэтому они смогут работать с этой формулой.
"""
import numpy as np
from cobaya.likelihood import Likelihood
from cobaya.theory import Theory
from scipy.constants import c

from ..data import chronometers_33
from ..formula import parse_hubble
from ..likelihoods import ChronometerLikelihood

UNITS = {"km/s/Mpc": 1.0, "1/Mpc": 1e3 / c}


class HubbleTheory(Theory):
    formula: str        # H(z) в LaTeX
    parameters: list    # имена параметров в LaTeX

    def initialize(self):
        parsed = parse_hubble(self.formula, self.parameters)
        self.names, self.hubble, self.z = list(parsed.params), parsed.function(0), np.array([])

    def get_requirements(self):
        return dict.fromkeys(self.names)

    def must_provide(self, **requirements):
        super().must_provide(**requirements)
        if "Hubble" in requirements:
            self.z = np.union1d(self.z, requirements["Hubble"]["z"])

    def get_can_provide(self):
        return ["Hubble"]

    def calculate(self, state, want_derived=True, **params):
        hubble = self.hubble(self.z, params)
        if not (np.isfinite(hubble).all() and (hubble > 0).all()):
            return False                            # Cobaya отбрасывает такую точку
        state["Hubble"] = hubble

    def get_Hubble(self, z, units="km/s/Mpc"):
        return self.current_state["Hubble"][np.searchsorted(self.z, z)] * UNITS[units]


class Chronometers(Likelihood):
    def initialize(self):
        self.data = ChronometerLikelihood(chronometers_33())

    def get_requirements(self):
        return {"Hubble": {"z": self.data.data.z}}

    def logp(self, **params):
        return -0.5 * self.data.chi2(self.provider.get_Hubble)

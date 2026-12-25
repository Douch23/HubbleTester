"""Гауссово правдоподобие космических хронометров с полной ковариацией."""
import numpy as np


class ChronometerLikelihood:
    name = "CC"

    def __init__(self, data):
        self.data = data
        self.size = len(data)
        # C = L Lᵀ, поэтому chi2 = |L⁻¹ (H_data - H_model)|²
        self._whiten = np.linalg.inv(np.linalg.cholesky(data.cov))

    def chi2(self, hubble):
        """chi2 модели; inf, если H(z) не определена или не положительна хотя бы в одной точке."""
        model = hubble(self.data.z)
        if not (np.isfinite(model).all() and (model > 0).all()):
            return np.inf
        residual = self._whiten @ (self.data.h - model)
        return float(residual @ residual)

"""Информационные критерии и их толкование.

    AIC = chi2_min + 2k,   BIC = chi2_min + k ln N,   DIC = chi2_min + 2 p_D,   p_D = <chi2> - chi2_min

k: число всех параметров вместе с Mb и rdrag, N: число точек, <chi2>: среднее по цепочке. p_D показывает, сколько
параметров данные действительно определяют.

В DIC за точечную оценку взята лучшая точка, а не средние параметры: при плоских приорах это мода апостериорного
распределения, такой выбор допускают и авторы DIC, Spiegelhalter et al. (2002), раздел 2.6. Средние не годятся для одних BAO: H_0 и r_d там
лежат на гиперболе, и их средние на нее не попадают.
"""
from dataclasses import dataclass

import numpy as np

from ..texts import say

# |разность| меньше порога -> имя вывода (verdict...) в texts/report.txt; последнее для всего, что больше
SCALE_IC = ((2, "none"), (6, "moderate"), (10, "strong"), (np.inf, "very_strong"))
SCALE_LOG_Z = ((1, "none"), (2.5, "weak"), (5, "moderate"), (np.inf, "strong"))


@dataclass(frozen=True)
class Criteria:
    k: int
    n: int
    chi2: float
    p_d: float
    log_z: float | None = None
    log_z_error: float | None = None

    @property
    def chi2_per_dof(self):
        return self.chi2 / (self.n - self.k) if self.n > self.k else np.nan

    @property
    def aic(self):
        return self.chi2 + 2 * self.k

    @property
    def bic(self):
        return self.chi2 + self.k * np.log(self.n)

    @property
    def dic(self):
        return self.chi2 + 2 * self.p_d


def criteria(fit):
    return Criteria(len(fit.names), fit.n_data, fit.chi2, fit.chi2_mean - fit.chi2,
                    getattr(fit, "log_z", None), getattr(fit, "log_z_error", None))


@dataclass(frozen=True)
class Difference:
    """Модель минус точка отсчета (reference, обычно ΛCDM) по одному критерию. error есть только у LogZ."""
    name: str
    value: float
    error: float | None = None
    reference: str = "ΛCDM"

    @property
    def for_model(self):
        """Критерий на стороне модели? У LogZ лучше больше, у остальных лучше меньше."""
        return self.value > 0 if self.name == "LogZ" else self.value < 0

    def verdict(self):
        scale = SCALE_LOG_Z if self.name == "LogZ" else SCALE_IC
        strength = next(word for limit, word in scale if abs(self.value) < limit)
        side = "" if strength == "none" else ".model" if self.for_model else ".reference"
        return say(f"verdict.{strength}{side}", reference=self.reference)


def differences(fit, reference, name="ΛCDM"):
    """Список Difference: AIC, BIC, DIC и LogZ, если его считали для обеих моделей. name: название reference."""
    if set(fit.chi2_parts) != set(reference.chi2_parts):
        raise ValueError(say("notebook.same_data"))
    model, lcdm = criteria(fit), criteria(reference)
    out = [Difference(kind.upper(), getattr(model, kind) - getattr(lcdm, kind), reference=name)
           for kind in ("aic", "bic", "dic")]
    if model.log_z is not None and lcdm.log_z is not None:
        out.append(Difference("LogZ", model.log_z - lcdm.log_z,
                              float(np.hypot(model.log_z_error, lcdm.log_z_error)), name))
    return out

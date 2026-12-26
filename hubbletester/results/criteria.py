"""Информационные критерии и их толкование.

    AIC = chi2_min + 2k,   BIC = chi2_min + k ln N,   DIC = chi2_min + 2 p_D,   p_D = <chi2> - chi2_min

k: число всех параметров вместе с Mb и rdrag, N: число точек, <chi2>: среднее по цепочке. p_D показывает, сколько
параметров данные действительно определяют.

В DIC за точечную оценку взята лучшая точка, а не средние параметры: при плоских приорах это мода апостериорного
распределения, такой выбор допускают и авторы DIC, Spiegelhalter et al. (2002), раздел 2.6. Средние не годятся для одних BAO: H_0 и r_d там
лежат на гиперболе, и их средние на неё не попадают.
"""
from dataclasses import dataclass

import numpy as np

# |разность| меньше порога -> слово; последнее слово для всего, что больше
SCALE_IC = ((2, "различие несущественно"), (6, "умеренное"), (10, "сильное"), (np.inf, "очень сильное"))
SCALE_LOG_Z = ((1, "различие несущественно"), (2.5, "слабое"), (5, "умеренное"), (np.inf, "сильное"))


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
    """Модель минус ΛCDM по одному критерию. error есть только у LogZ."""
    name: str
    value: float
    error: float | None = None

    @property
    def for_model(self):
        """Критерий на стороне модели? У LogZ лучше больше, у остальных лучше меньше."""
        return self.value > 0 if self.name == "LogZ" else self.value < 0

    def verdict(self):
        scale = SCALE_LOG_Z if self.name == "LogZ" else SCALE_IC
        index = next(i for i, (limit, _) in enumerate(scale) if abs(self.value) < limit)
        word = scale[index][1]
        if index:
            word += " преимущество " + ("модели" if self.for_model else "ΛCDM")
        return word


def differences(fit, reference):
    """Список Difference: AIC, BIC, DIC и LogZ, если его считали для обеих моделей."""
    if set(fit.chi2_parts) != set(reference.chi2_parts):
        raise ValueError("Сравнивать можно только расчёты на одних и тех же данных.")
    model, lcdm = criteria(fit), criteria(reference)
    out = [Difference(name.upper(), getattr(model, name) - getattr(lcdm, name)) for name in ("aic", "bic", "dic")]
    if model.log_z is not None and lcdm.log_z is not None:
        out.append(Difference("LogZ", model.log_z - lcdm.log_z, float(np.hypot(model.log_z_error, lcdm.log_z_error))))
    return out

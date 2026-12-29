"""Числа и названия для графиков и отчета."""
import math

from ..sampling.cobaya_run import DATASETS
from ..texts import say

NUISANCE = {name: latex for dataset in DATASETS.values() for name, (latex, _) in dataset.nuisance.items()}


def exact(value):
    """Величина не зависит от параметров, например j = 1 в ΛCDM: ошибка это только шум округления."""
    middle, up, down = value
    return max(up, down) <= 1e-9 * max(1, abs(middle))


def rounded(value):
    """(медиана, +, -) строками; знаков столько, чтобы у меньшей ошибки остались две значащие цифры."""
    middle, up, down = value
    if exact(value):
        return f"{middle:.4g}", "0", "0"
    smallest = min(error for error in (up, down) if error > 0)
    digits = max(0, 1 - math.floor(math.log10(smallest)))
    return tuple(f"{x:.{digits}f}" for x in (middle, up, down))


def latex_number(value):
    """Для графиков: 73.5 \\pm 1.0 или 0.33^{+0.07}_{-0.06}."""
    middle, up, down = rounded(value)
    return rf"{middle} \pm {up}" if up == down else rf"{middle}^{{+{up}}}_{{-{down}}}"


def plain_number(value):
    """Для текста в терминале."""
    return _number(value, "{} +{} −{}")


def table_number(value):
    """Для таблиц: ошибки верхним и нижним индексом друг над другом, как в статьях."""
    return _number(value, '{}<span class="errors"><super>+{}</super><sub>−{}</sub></span>')


def _number(value, form):
    if value is None:
        return say("common.none")
    middle, up, down = (x.replace("-", "−") for x in rounded(value))
    if exact(value):
        return f"{middle} ({say('common.exact')})"
    return f"{middle} ± {up}" if up == down else form.format(middle, up, down)


def model_name(fit, default="common.model"):
    """Название, которое дал модели человек, или просто слово «модель»."""
    return fit.formula.name or say(default)


def latex_name(fit, name):
    return fit.formula.params.get(name) or NUISANCE[name]

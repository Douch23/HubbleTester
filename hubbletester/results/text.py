"""Числа и названия для графиков и отчёта."""
import math
import re
import unicodedata

from ..sampling.cobaya_run import DATASETS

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
    """Для таблиц отчёта."""
    if value is None:
        return "нет"
    middle, up, down = (x.replace("-", "−") for x in rounded(value))
    if exact(value):
        return f"{middle} (точно)"
    return f"{middle} ± {up}" if up == down else f"{middle} +{up} −{down}"


def latex_name(fit, name):
    return fit.formula.params.get(name) or NUISANCE[name]


def markup_name(latex):
    r"""\Omega_{m0} -> Ω<sub>m0</sub>: разметка reportlab."""
    latex = re.sub(r"\\(?:mathrm|text|mathit|mathbf|operatorname|rm)\b", "", latex)
    latex = re.sub(r"\\([A-Za-z]+)", lambda m: _greek(m[1]), latex)
    latex = re.sub(r"[{}\s\\$]", "", latex)
    base, _, index = latex.partition("_")
    return f"{base}<sub>{index.replace('_', '')}</sub>" if index else base


def _greek(word):
    word = word.removeprefix("var")
    case = "CAPITAL" if word[:1].isupper() else "SMALL"
    try:
        return unicodedata.lookup(f"GREEK {case} LETTER {'LAMDA' if word.lower() == 'lambda' else word.upper()}")
    except KeyError:
        return word

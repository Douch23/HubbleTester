"""Ошибки в настройках подгонки и проверка настроек. Тексты лежат в texts/messages.txt, имена начинаются с fit."""
from ..texts import TextError

PACKAGES = "sudo apt install -y build-essential gfortran python3-dev openmpi-bin libopenmpi-dev"
INSTALL = "python -m hubbletester.install"


def command(line):
    """Команда отдельной строкой, чтобы ее было легко скопировать."""
    return f"\n    {line}"


class FitError(TextError):
    """Ошибка в настройках подгонки или при ее запуске."""
    section = "fit"


def check_priors(formula, priors, nuisance=None):
    """Проверяет приоры и возвращает их в порядке параметров формулы; в конце nuisance: {имя: (от, до)}."""
    missing = [name for name in formula.params if name not in priors]
    extra = [name for name in priors if name not in formula.params]
    if extra:
        raise FitError("extra_prior", ", ".join(extra), ", ".join(formula.params))
    if missing:
        raise FitError("no_prior", ", ".join(missing))
    priors = {**{name: priors[name] for name in formula.params}, **(nuisance or {})}
    priors = {name: (float(low), float(high)) for name, (low, high) in priors.items()}
    for name, (low, high) in priors.items():
        if not (abs(low) < float("inf") and abs(high) < float("inf") and low < high):
            raise FitError("bad_prior", name)
    return priors


def check_seed(seed, largest=2**32 - 1):
    if isinstance(seed, bool) or not (hasattr(seed, "__index__") and 0 <= seed <= largest):
        raise FitError("seed", largest)

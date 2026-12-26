"""Тексты сообщений подгонки, русский и английский."""

PACKAGES = "sudo apt install -y build-essential gfortran python3-dev openmpi-bin libopenmpi-dev"

MESSAGES = {
    "no_prior": ("Не заданы приоры: {0}.", "Priors are missing: {0}."),
    "extra_prior": ("Приоры заданы для параметров, которых нет в формуле: {0}. В формуле есть: {1}.",
                    "Priors are given for parameters not in the formula: {0}. The formula has: {1}."),
    "bad_prior": ("Приор {0}: нижняя граница должна быть меньше верхней.",
                  "Prior of {0}: the lower bound must be below the upper one."),
    "positive_prior": ("Приор {0}: границы должны быть больше нуля.", "Prior of {0}: the bounds must be positive."),
    "undefined": ("Во всей области приоров H(z) не определена или не положительна на красных смещениях данных. "
                  "Проверьте формулу и приоры.",
                  "H(z) is undefined or not positive at the data redshifts everywhere within the priors. "
                  "Check the formula and the priors."),
    "seed": ("Seed должен быть целым числом от 0 до {0}.",
             "The seed must be an integer from 0 to {0}."),
    "not_converged": ("Цепочка не успела сойтись: увеличьте max_steps. Числам пока не доверяйте.",
                      "The chain has not converged: increase max_steps. Do not trust the numbers yet."),
    "edge": ("{0}: распределение упирается в {1} границу приора ({2:g}). Интервал зависит от приора.",
             "{0}: the distribution reaches the {1} prior bound ({2:g}). The interval depends on the prior."),
    "sampler": ("Неизвестный сэмплер {0}. Есть: mcmc, polychord.",
                "Unknown sampler {0}. Available: mcmc, polychord."),
    "processes": ("Число процессов должно быть целым и не меньше 1.",
                  "The number of processes must be an integer of at least 1."),
    "dataset": ("Неизвестный набор данных: {0}. Есть: {1}.", "Unknown dataset: {0}. Available: {1}."),
    "nuisance": ("Неизвестный дополнительный параметр: {0}. Есть: {1}.",
                 "Unknown nuisance parameter: {0}. Available: {1}."),
    "no_data": ("Не скачаны данные: {0}. Выполните\n    python -m hubbletester.install",
                "The data are not downloaded: {0}. Run\n    python -m hubbletester.install"),
    "no_mpi": ("Не найдена программа mpirun, без неё расчёт идёт только на одном ядре. "
               "Установите её командой\n    " + PACKAGES + "\nили укажите processes=1.",
               "mpirun is not found, and without it only one core can be used. Install it with\n    "
               + PACKAGES + "\nor set processes=1."),
    "no_polychord": ("PolyChord не установлен. Выполните\n    python -m hubbletester.install",
                     "PolyChord is not installed. Run\n    python -m hubbletester.install"),
    "exists": ("В папке {0} уже есть результат. Укажите другую папку или overwrite=True, чтобы заменить его.",
               "Folder {0} already has a result. Choose another folder or set overwrite=True to replace it."),
    "failed": ("Расчёт Cobaya остановился с ошибкой. Весь вывод в файле {0}, последние строки:\n{1}",
               "The Cobaya run failed. Full output is in {0}, the last lines are:\n{1}"),
}
SIDES = {"ru": ("нижнюю", "верхнюю"), "en": ("lower", "upper")}


def text(code, args, lang):
    ru, en = MESSAGES[code]
    return (en if lang == "en" else ru).format(*args)


class FitError(ValueError):
    """Ошибка в настройках подгонки или при её запуске."""

    def __init__(self, code, *args):
        self.code, self.fmt_args = code, args
        super().__init__(self.message("ru"))

    def message(self, lang="ru"):
        return text(self.code, self.fmt_args, lang)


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

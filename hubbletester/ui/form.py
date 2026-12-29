"""Проверка того, что человек заполнил на странице. На каждую ошибку приходится поле, рядом с которым ее показать."""
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..formula import FormulaError, parse_hubble
from ..formula.parser import parameter_name
from ..results.comparison import LCDM
from ..results.figures import safe_name
from ..sampling import FitError, RunSettings, count_cores, is_lcdm
from ..sampling.cobaya_run import DATASETS, check_ready
from ..texts import TextError, say
from . import desktop

MAX_MODELS = 5
NUISANCE = {name: item for dataset in DATASETS.values() for name, item in dataset.nuisance.items()}


class InputError(TextError):
    """Ошибка заполнения. Тексты лежат в texts/interface.txt, имена начинаются с ui.error."""
    section = "ui.error"


class FormError(Exception):
    """Все ошибки страницы сразу: [(поле, TextError)]."""

    def __init__(self, problems):
        super().__init__(problems)
        self.problems = problems


@dataclass(frozen=True)
class Form:
    """Готовые настройки: ими можно запускать расчет.

    models      [(формула, приоры)], название модели лежит в formula.name
    lcdm        посчитать еще и ΛCDM
    reference   название модели, которая сама является плоской ΛCDM; пустое, если такой нет
    """
    models: list
    runs: list          # [["CC"], ["SN"], ["CC", "SN"]]
    settings: RunSettings
    nuisance: dict
    lcdm: bool
    reference: str
    folder: Path
    language: str


def number(value):
    """Число из поля ввода; запятая и длинный минус тоже годятся."""
    text = str("" if value is None else value).strip()
    if not text:
        raise InputError("empty")
    try:
        found = float(text.replace(",", ".").replace("−", "-").replace("–", "-").replace(" ", ""))
    except ValueError:
        found = np.nan
    if not np.isfinite(found):
        raise InputError("number", text)
    return found


def whole(value, error):
    found = number(value)
    if found != int(found):
        raise error
    return int(found)


class _Reader:
    """Собирает ошибки, чтобы показать их все, а не по одной."""

    def __init__(self):
        self.problems = []

    def __call__(self, field, function, *args):
        try:
            return function(*args)
        except TextError as error:
            self.problems.append((field, error))

    def limits(self, field, low, high):
        low, high = self(f"{field}:low", number, low), self(f"{field}:high", number, high)
        if low is not None and high is not None:
            if low < high:
                return low, high
            self.problems.append((f"{field}:high", InputError("low_high")))


def _model_name(text):
    if re.search(r"[$\\{}\x00-\x1f]", text):       # эти знаки сломали бы надписи на графиках и подписи в LaTeX
        raise InputError("model_name")
    if len(text.strip()) > 60:
        raise InputError("model_name_long", 60)
    return text.strip()


def _parameter(name):
    if not name.strip():
        raise InputError("empty")
    found, shown = parameter_name(name)
    if found in NUISANCE or found == "inverse_rdrag":
        raise InputError("name_taken", shown)
    return found


def read_formula(data, read, place=""):
    """(формула или None, приоры). Приоры есть только у правильно заполненных строк. place: начало имен полей."""
    rows = [(i, row) for i, row in enumerate(data.get("parameters", []))
            if any(str(row.get(key) or "").strip() for key in ("name", "low", "high"))]
    names, priors = [], {}
    for i, row in rows:
        name = read(f"{place}parameter:{i}:name", _parameter, str(row.get("name") or ""))
        names.append(name)
        limits = read.limits(f"{place}parameter:{i}", row.get("low"), row.get("high"))
        if name and limits:
            priors[name] = limits
    if not rows:
        read.problems.append((f"{place}parameters", InputError("no_parameters")))
    formula = None
    if None not in names:
        formula = read(f"{place}formula", parse_hubble, str(data.get("formula") or ""), [row["name"] for _, row in rows])
    return formula, priors


def _folder(text):
    if not text.strip():
        raise InputError("empty")
    folder = desktop.local_path(text)
    try:
        if not folder.is_absolute():
            raise OSError
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=folder):
            pass
    except OSError:
        raise InputError("folder", text) from None
    return folder


def _runs(data):
    chosen = [name for name in DATASETS if name in data.get("datasets", [])]
    if not chosen:
        raise InputError("no_datasets")
    runs = [[name] for name in chosen] if data.get("separate") or len(chosen) == 1 else []
    if data.get("joint") and len(chosen) > 1:
        runs.append(chosen)
    if not runs:
        raise InputError("no_runs")
    return runs


def _models(data, read):
    """[(формула или None, приоры)]. Если моделей несколько, у каждой должно быть свое название."""
    found, names = [], set()
    models = data.get("models") or [{}]
    if len(models) > MAX_MODELS:
        read.problems.append(("add_model", InputError("too_many_models", MAX_MODELS)))
    for i, item in enumerate(models[:MAX_MODELS]):
        place = f"model:{i}:"
        formula, priors = read_formula(item, read, place)
        name = read(f"{place}name", _model_name, str(item.get("model") or ""))
        if name is not None and len(models) > 1:
            key = safe_name(name).casefold()
            if not key:
                read.problems.append((f"{place}name", InputError("name_needed")))
            elif key in names:
                read.problems.append((f"{place}name", InputError("same_names", name)))
            names.add(key)
        if formula:
            formula.name = name or ""
            if name and safe_name(name) == LCDM and not is_lcdm(formula):
                read.problems.append((f"{place}name", InputError("not_lcdm")))
        found.append((formula, priors))
    return found


def read_form(data):
    """Настройки со страницы -> Form. При ошибках бросает FormError со всем списком."""
    read = _Reader()
    models = _models(data, read)
    runs = read("datasets", _runs, data)
    used = {name for run in runs or [] for name in run}
    nuisance = {}
    for name in (name for dataset in DATASETS if dataset in used for name in DATASETS[dataset].nuisance):
        if limits := read.limits(f"nuisance:{name}", *(data.get("nuisance", {}).get(name) or (None, None))):
            nuisance[name] = limits
            if name == "rdrag" and limits[0] <= 0:
                read.problems.append((f"nuisance:{name}:low", FitError("positive_prior", "r_d")))
    sampler, cores = data.get("sampler"), count_cores()
    seed = read("seed", whole, data.get("seed"), FitError("seed", 2**31 - 1))
    processes = read("processes", whole, data.get("processes") or cores, InputError("cores", cores))
    if processes is not None and not 1 <= processes <= cores:
        read.problems.append(("processes", InputError("cores", cores)))
        processes = None
    settings = None
    if seed is not None:
        settings = read("seed", lambda: RunSettings.accurate(data.get("accuracy"), sampler=sampler, seed=seed,
                                                             processes=processes))
    if settings and runs:
        read("start", check_ready, sorted(used), settings)
    folder = read("folder", _folder, str(data.get("folder") or ""))
    if read.problems:
        raise FormError(read.problems)
    reference = next((formula.name for formula, _ in models if len(models) > 1 and is_lcdm(formula)), "")
    lcdm = bool(data.get("lcdm")) and not reference and not (len(models) == 1 and is_lcdm(models[0][0]))
    return Form(models, runs, settings, nuisance, lcdm, reference, folder, data.get("language", "RU"))


def describe_formula(data, language):
    """Что показать под формулой, пока человек ее пишет."""
    read = _Reader()
    formula, priors = read_formula(data, read)
    if formula is None:
        error = next((error for field, error in read.problems if field == "formula"), None)
        if error is None:           # ошибка в имени параметра, ее видно в его строке
            return {"errors": errors(read.problems, language, "name")}
        place = {"text": error.text, "position": error.pos} if isinstance(error, FormulaError) and error.text else {}
        symbol = error.fmt_args[0] if error.code == "unknown_symbol" else None
        return {"error": error.message(language), "symbol": symbol, **place}
    out = {"formula": formula, "notes": formula.notes(language), "is_lcdm": is_lcdm(formula)}
    if len(priors) == len(formula.params):
        middle = {name: (low + high) / 2 for name, (low, high) in priors.items()}
        if issues := formula.check(np.linspace(0, 2.5, 251), middle):
            out["notes"].append(say("ui.middle_problem", issues[0].message(language), lang=language))
        else:
            out["at_zero"] = f"{float(formula(0.0, middle)):.4g}"
    return out


def errors(problems, language, only=""):
    return [{"field": field, "message": error.message(language)} for field, error in problems if field.endswith(only)]

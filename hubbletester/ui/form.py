"""Проверка того, что человек заполнил на странице. На каждую ошибку приходится поле, рядом с которым ее показать."""
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..formula import FormulaError, parse_hubble
from ..formula.parser import parameter_name
from ..sampling import FitError, RunSettings, count_cores, is_lcdm
from ..sampling.cobaya_run import DATASETS, check_ready
from ..texts import TextError, say
from . import desktop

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
    """Готовые настройки: ими можно запускать расчет."""
    formula: object
    priors: dict
    runs: list          # [["CC"], ["SN"], ["CC", "SN"]]
    settings: RunSettings
    nuisance: dict
    lcdm: bool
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


def read_formula(data, read):
    """(формула или None, приоры). Приоры есть только у правильно заполненных строк."""
    rows = [(i, row) for i, row in enumerate(data.get("parameters", []))
            if any(str(row.get(key) or "").strip() for key in ("name", "low", "high"))]
    names, priors = [], {}
    for i, row in rows:
        name = read(f"parameter:{i}:name", _parameter, str(row.get("name") or ""))
        names.append(name)
        limits = read.limits(f"parameter:{i}", row.get("low"), row.get("high"))
        if name and limits:
            priors[name] = limits
    if not rows:
        read.problems.append(("parameters", InputError("no_parameters")))
    formula = None
    if None not in names:
        formula = read("formula", parse_hubble, str(data.get("formula") or ""), [row["name"] for _, row in rows])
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


def read_form(data):
    """Настройки со страницы -> Form. При ошибках бросает FormError со всем списком."""
    read = _Reader()
    formula, priors = read_formula(data, read)
    name = read("model", _model_name, str(data.get("model") or ""))
    if formula:
        formula.name = name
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
    return Form(formula, priors, runs, settings, nuisance, bool(data.get("lcdm")) and not is_lcdm(formula), folder,
                data.get("language", "RU"))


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

"""Полный расчет через Cobaya: MCMC или PolyChord, на нескольких ядрах через MPI.

    result = run_cobaya(formula, {"H_0": (50, 90), "Omega_m": (0.1, 0.5)}, ["CC", "SN", "BAO"], "runs/lcdm",
                        RunSettings(sampler="polychord"))
    print(result.table())

В папке расчета остаются run.yaml (все настройки), log.txt (вывод Cobaya) и цепочки chain.*.
"""
import logging
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import psutil
import yaml

from ..texts import plain, say
from .messages import INSTALL, PACKAGES, FitError, check_priors, check_seed, command
from .result import Fit, improve_best

CODE = Path(__file__).resolve().parents[2]              # папка, в которой лежит пакет hubbletester
PACKAGES_PATH = Path(sys.prefix) / "cobaya_packages"    # сюда Cobaya ставит PolyChord и скачивает данные


@dataclass(frozen=True)
class Dataset:
    """Набор данных.

    component   имя правдоподобия в Cobaya
    cite        главные статьи набора; полный список в REFERENCES.md
    size        функция: загруженное правдоподобие -> число точек
    folder      папка, в которую Cobaya скачивает данные; None: данные лежат в самой программе
    nuisance    дополнительные параметры: {имя в Cobaya: (запись в LaTeX, приор по умолчанию)}
    """
    component: str
    cite: str
    size: object
    folder: str | None = None
    options: dict = field(default_factory=dict)
    nuisance: dict = field(default_factory=dict)


DATASETS = {
    # космические хронометры
    "CC": Dataset("hubbletester.sampling.components.Chronometers", "arXiv:2307.09501, arXiv:2003.07362",
                  lambda like: like.data.size),
    # Pantheon+ с цефеидами SH0ES; Mb это абсолютная звездная величина сверхновых
    "SN": Dataset("sn.pantheonplusshoes", "arXiv:2202.04077, arXiv:2112.03863, arXiv:2112.04510",
                  lambda like: len(like.mag), "sn_data",
                  {"use_abs_mag": True}, {"Mb": ("M_B", (-20, -18))}),
    # DESI DR2, все объекты; rdrag это звуковой горизонт r_d в Мпк
    "BAO": Dataset("bao.desi_dr2.desi_bao_all", "arXiv:2503.14738, arXiv:2503.14739",
                   lambda like: len(like.data), "bao_data",
                   {}, {"rdrag": ("r_d", (100, 200))}),
}


def count_cores():
    """Число физических ядер, доступных программе."""
    available = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count()
    return max(1, min(available, psutil.cpu_count(logical=False) or available))


# уровни точности для RunSettings.accurate: R-1 Гелмана-Рубина для MCMC, живых точек на параметр для PolyChord
ACCURACY = {
    "high": {"precision": 0.003, "live": 100},
    "medium": {"precision": 0.01, "live": 50},
    "low": {"precision": 0.03, "live": 25},
}


@dataclass(frozen=True)
class RunSettings:
    """Настройки расчета. Готовые уровни точности: RunSettings.accurate("medium", sampler="polychord").

    processes   сколько ядер занять; None: определить автоматически
    precision   mcmc: на каком R-1 остановиться (меньше: точнее и дольше)
    live        polychord: число живых точек на параметр (больше: точнее и дольше)
    """
    sampler: str = "mcmc"
    seed: int = 89889
    processes: int | None = None
    precision: float = 0.003
    live: int = 100

    def __post_init__(self):
        if self.sampler not in ("mcmc", "polychord"):
            raise FitError("sampler", self.sampler)
        check_seed(self.seed, 2**32 - 1 if self.sampler == "mcmc" else 2**31 - 1)
        if self.processes is not None and not (isinstance(self.processes, int) and self.processes >= 1):
            raise FitError("processes")

    @classmethod
    def accurate(cls, level, **settings):
        """level: "high", "medium" или "low" из ACCURACY; остальные настройки как обычно."""
        return cls(**{**ACCURACY[level], **settings})

    def for_cobaya(self):
        # measure_speeds: иначе ход расчета зависел бы от того, насколько занят компьютер
        common = {"seed": int(self.seed), "measure_speeds": False}
        if self.sampler == "mcmc":
            return {"mcmc": {**common, "Rminus1_stop": self.precision, "Rminus1_cl_stop": 10 * self.precision,
                             "max_tries": "1000d"}}
        return {"polychord": {**common, "nlive": f"{self.live}d", "num_repeats": "5d"}}


@dataclass(frozen=True)
class CobayaFit(Fit):
    """Результат run_cobaya.

    chi2_parts            chi2 каждого набора данных в лучшей точке
    likelihoods           правдоподобия Cobaya с загруженными данными (для графиков)
    log_z, log_z_error    есть только у PolyChord
    """
    chi2_parts: dict
    likelihoods: dict
    folder: Path
    processes: int
    log_z: float | None = None
    log_z_error: float | None = None

    def hubble_rdrag(self, count=4000):
        """H(0)·r_d в км/с: (медиана, ошибка вверх, ошибка вниз). Это произведение BAO измеряют напрямую."""
        rows = (dict(zip(self.names, point)) for point in self.draw(count))
        low, middle, high = np.percentile([float(self.formula(0.0, row)) * row["rdrag"] for row in rows],
                                          [15.865, 50, 84.135])
        return float(middle), float(high - middle), float(middle - low)

    def summary(self):
        lines = super().summary()
        if len(self.chi2_parts) > 1:
            lines.append(say("summary.parts") + ": " + ", ".join(f"{k} {v:.2f}" for k, v in self.chi2_parts.items()))
        if "rdrag" in self.names:
            lines.append(plain(say("report.hubble_rdrag")) + ": {:.0f} +{:.0f} -{:.0f}".format(*self.hubble_rdrag()))
        if self.log_z is not None:
            lines.append(f"LogZ = {self.log_z:.2f} ± {self.log_z_error:.2f}")
        lines.append(say("summary.run", sampler=self.settings.sampler, processes=self.processes, folder=self.folder))
        lines += [say("summary.source", name=name, papers=DATASETS[name].cite) for name in self.chi2_parts]
        return [*lines, say("summary.all_sources")]


def check_ready(datasets, settings):
    """Все ли установлено для такого расчета: данные, MPI, PolyChord."""
    absent = [name for name in datasets
              if DATASETS[name].folder and not (PACKAGES_PATH / "data" / DATASETS[name].folder).is_dir()]
    if absent:
        raise FitError("no_data", ", ".join(absent), command(INSTALL))
    if (settings.processes or count_cores()) > 1 and not shutil.which("mpirun"):
        raise FitError("no_mpi", command(PACKAGES))
    if settings.sampler == "polychord" and not (PACKAGES_PATH / "code" / "PolyChordLite").is_dir():
        raise FitError("no_polychord", command(INSTALL))


def run_cobaya(formula, priors, datasets, folder, settings=RunSettings(), overwrite=False, nuisance=None):
    """Считает апостериорное распределение: по одному набору данных или по нескольким вместе.

    datasets    имена из DATASETS, например ["SN"] или ["CC", "SN", "BAO"]
    folder      куда все сохранить
    nuisance    свои приоры для Mb и rdrag, например {"rdrag": (140, 150)}
    """
    datasets = list(dict.fromkeys(datasets))
    unknown = [name for name in datasets if name not in DATASETS]
    if unknown or not datasets:
        raise FitError("dataset", ", ".join(unknown) or "-", ", ".join(DATASETS))
    known = {name: item for dataset in DATASETS.values() for name, item in dataset.nuisance.items()}
    wrong = [name for name in nuisance or {} if name not in known]
    if wrong:
        raise FitError("nuisance", ", ".join(wrong), ", ".join(known))
    extra = {name: (nuisance or {}).get(name, default)
             for dataset in datasets for name, (_, default) in DATASETS[dataset].nuisance.items()}
    priors = check_priors(formula, priors, extra)
    latex = {**formula.params, **{name: known[name][0] for name in extra}}
    check_ready(datasets, settings)
    processes = settings.processes or count_cores()
    folder = Path(folder).resolve()
    if (folder / "run.yaml").exists() and not overwrite:
        raise FitError("exists", folder)

    info = {
        "output": "chain",
        "likelihood": {name: {"class": DATASETS[name].component, **DATASETS[name].options} for name in datasets},
        "theory": {"H": {"class": "hubbletester.sampling.components.HubbleTheory",
                         "formula": formula.source, "parameters": list(formula.params.values())}},
        "params": _parameters(priors, latex),
        "sampler": settings.for_cobaya(),
    }
    model = _model(info)
    _check_defined(model, priors, settings.seed)
    folder.mkdir(parents=True, exist_ok=True)
    _remove_old_chains(folder)
    (folder / "run.yaml").write_text(yaml.safe_dump(info, allow_unicode=True, sort_keys=False), encoding="utf-8")
    _launch(folder, processes)
    return _read(formula, priors, settings, folder, processes, model)


def _parameters(priors, latex):
    """Описание параметров для Cobaya: у всех плоский приор.

    BAO измеряют произведение H(0)·r_d, поэтому H_0 и r_d связаны гиперболой, вдоль которой MCMC почти не
    сходится. Зависимость H_0 от 1/r_d прямая, поэтому сэмплер ходит по 1/r_d. Приор 1/x² на 1/r_d это в точности
    плоский приор на r_d.
    """
    info = {name: {"prior": {"min": low, "max": high}, "latex": latex[name]} for name, (low, high) in priors.items()}
    if "rdrag" in priors:
        low, high = priors["rdrag"]
        if low <= 0:
            raise FitError("positive_prior", "rdrag")
        info["inverse_rdrag"] = {"latex": "1/r_d", "drop": True, "prior": {
            "dist": "truncpareto", "b": 1, "c": high / low, "loc": 0, "scale": 1 / high}}
        info["rdrag"] = {"value": "lambda inverse_rdrag: 1 / inverse_rdrag", "latex": latex["rdrag"]}
    return info


def _sampled(values):
    """Те же значения в параметрах, по которым ходит сэмплер (см. _parameters)."""
    values = dict(values)
    if "rdrag" in values:
        values["inverse_rdrag"] = 1 / values.pop("rdrag")
    return values


def _model(info):
    """Модель Cobaya внутри этого процесса. MPI здесь выключен: им пользуется только сам расчет."""
    from cobaya import mpi
    from cobaya.model import get_model
    mpi.set_mpi_disabled()
    return get_model({key: info[key] for key in ("likelihood", "theory", "params")},
                     packages_path=str(PACKAGES_PATH), debug=logging.ERROR)


def _log_likelihood(model, priors):
    """Функция: точка -> логарифм правдоподобия; -inf вне приоров и там, где H(z) не определена."""
    low, high = np.array(list(priors.values())).T

    def compute(point):
        if (point <= low).any() or (point >= high).any():
            return -np.inf
        return model.logposterior(_sampled(zip(priors, map(float, point)))).loglike
    return compute


def _check_defined(model, priors, seed, points=2000):
    low, high = np.array(list(priors.values())).T
    log_likelihood = _log_likelihood(model, priors)
    trial = np.random.default_rng(seed).uniform(low, high, (points, len(priors)))
    if not any(np.isfinite(log_likelihood(point)) for point in trial):
        raise FitError("undefined")


def _remove_old_chains(folder):
    """Удаляет только файлы Cobaya (chain...), чтобы результаты разных запусков не смешались."""
    for path in [*folder.glob("chain.*"), *folder.glob("chain_*")]:
        shutil.rmtree(path) if path.is_dir() else path.unlink()


def _launch(folder, processes):
    command = [sys.executable, "-m", "cobaya", "run", "run.yaml", "--packages-path", str(PACKAGES_PATH)]
    if processes > 1:
        command = ["mpirun", "-n", str(processes), *command]
    paths = [str(CODE), *filter(None, [os.environ.get("PYTHONPATH")])]
    environment = {
        **os.environ,
        "PYTHONPATH": os.pathsep.join(paths),
        "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",    # каждому процессу одно ядро
        "OMPI_MCA_rmaps_base_oversubscribe": "1",               # разрешить процессов больше, чем ядер
    }
    log = folder / "log.txt"
    with open(log, "w", encoding="utf-8") as output:
        process = subprocess.Popen(command, cwd=folder, env=environment, stdin=subprocess.DEVNULL,
                                   stdout=output, stderr=subprocess.STDOUT)
        try:
            code = process.wait()
        except BaseException:           # остановили из блокнота или Ctrl+C: завершить и все процессы MPI
            process.terminate()
            process.wait()
            raise
    if code:
        tail = log.read_text(encoding="utf-8", errors="replace").splitlines()[-15:]
        raise FitError("failed", log, "\n" + "\n".join(tail))


def _read(formula, priors, settings, folder, processes, model):
    from cobaya.output import load_samples
    names = list(priors)
    nested = settings.sampler == "polychord"
    # начало цепочки MCMC это путь к максимуму; Cobaya проверяет сходимость по второй половине, ее и берем.
    # у PolyChord такого пути нет
    chains = load_samples(str(folder / "chain"), skip=0 if nested else 0.5)
    samples = np.concatenate([chain[names].to_numpy(dtype=float) for chain in chains])
    weights = np.concatenate([chain["weight"].to_numpy(dtype=float) for chain in chains])
    chi2 = np.concatenate([chain["chi2"].to_numpy(dtype=float) for chain in chains])
    chi2_mean = float(np.average(chi2, weights=weights))

    top = improve_best(_log_likelihood(model, priors), samples[chi2.argmin()], samples.std(axis=0))
    best = dict(zip(names, map(float, top)))
    log_z = log_z_error = None
    if nested:
        evidence = yaml.safe_load((folder / "chain.logZ").read_text(encoding="utf-8"))
        log_z, log_z_error = evidence["logZ"], evidence["logZstd"]
    chi2 = {name: float(-2 * value) for name, value in model.loglikes(_sampled(best), as_dict=True)[0].items()}
    size = sum(DATASETS[name].size(likelihood) for name, likelihood in model.likelihood.items())
    return CobayaFit(formula, priors, settings, samples, weights, best, sum(chi2.values()), chi2_mean,
                     size, True, chi2, dict(model.likelihood), folder, processes, log_z, log_z_error)

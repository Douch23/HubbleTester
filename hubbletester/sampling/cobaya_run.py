"""Полный расчёт через Cobaya: MCMC или PolyChord, на нескольких ядрах через MPI.

    result = run_cobaya(formula, {"H_0": (50, 90), "Omega_m": (0.1, 0.5)}, ["CC"], "runs/lcdm",
                        RunSettings(sampler="polychord"))
    print(result.table())

В папке расчёта остаются run.yaml (все настройки), log.txt (вывод Cobaya) и цепочки chain.*.
"""
import logging
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import psutil
import yaml

from ..data import chronometers_33
from .messages import FitError, check_priors, check_seed
from .result import Fit, improve_best

CODE = Path(__file__).resolve().parents[2]              # папка, в которой лежит пакет hubbletester
PACKAGES_PATH = Path(sys.prefix) / "cobaya_packages"    # сюда Cobaya ставит PolyChord и скачивает данные

# имя набора: (класс правдоподобия, функция, которая возвращает его данные)
DATASETS = {"CC": ("hubbletester.sampling.components.Chronometers", chronometers_33)}


def count_cores():
    """Число физических ядер, доступных программе."""
    available = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count()
    return max(1, min(available, psutil.cpu_count(logical=False) or available))


@dataclass(frozen=True)
class RunSettings:
    """Настройки расчёта.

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

    def for_cobaya(self):
        # measure_speeds: иначе ход расчёта зависел бы от того, насколько занят компьютер
        common = {"seed": int(self.seed), "measure_speeds": False}
        if self.sampler == "mcmc":
            return {"mcmc": {**common, "Rminus1_stop": self.precision, "Rminus1_cl_stop": 10 * self.precision,
                             "max_tries": "1000d"}}
        return {"polychord": {**common, "nlive": f"{self.live}d", "num_repeats": "5d"}}


@dataclass(frozen=True)
class CobayaFit(Fit):
    """Результат run_cobaya. log_z и log_z_error есть только у PolyChord."""
    folder: Path
    processes: int
    log_z: float | None = None
    log_z_error: float | None = None

    def summary(self):
        lines = super().summary()
        if self.log_z is not None:
            lines.append(f"LogZ = {self.log_z:.2f} ± {self.log_z_error:.2f}")
        return [*lines, f"Cobaya {self.settings.sampler}, ядер: {self.processes}, папка: {self.folder}"]


def run_cobaya(formula, priors, datasets, folder, settings=RunSettings(), overwrite=False):
    """Считает апостериорное распределение. datasets: имена из DATASETS, folder: куда всё сохранить."""
    priors = check_priors(formula, priors)
    unknown = [name for name in datasets if name not in DATASETS]
    if unknown or not datasets:
        raise FitError("dataset", ", ".join(unknown) or "-", ", ".join(DATASETS))
    processes = settings.processes or count_cores()
    if processes > 1 and not shutil.which("mpirun"):
        raise FitError("no_mpi")
    if settings.sampler == "polychord" and not (PACKAGES_PATH / "code" / "PolyChordLite").is_dir():
        raise FitError("no_polychord")
    folder = Path(folder).resolve()
    if (folder / "run.yaml").exists() and not overwrite:
        raise FitError("exists", folder)

    info = {
        "output": "chain",
        "likelihood": {name: {"class": DATASETS[name][0]} for name in datasets},
        "theory": {"H": {"class": "hubbletester.sampling.components.HubbleTheory",
                         "formula": formula.source, "parameters": list(formula.params.values())}},
        "params": {name: {"prior": {"min": low, "max": high}, "latex": formula.params[name]}
                   for name, (low, high) in priors.items()},
        "sampler": settings.for_cobaya(),
    }
    model = _model(info)
    _check_defined(model, priors, settings.seed)
    folder.mkdir(parents=True, exist_ok=True)
    _remove_old_chains(folder)
    (folder / "run.yaml").write_text(yaml.safe_dump(info, allow_unicode=True, sort_keys=False), encoding="utf-8")
    _launch(folder, processes)
    return _read(formula, priors, datasets, settings, folder, processes, model)


def _model(info):
    """Модель Cobaya внутри этого процесса. MPI здесь выключен: им пользуется только сам расчёт."""
    from cobaya import mpi
    from cobaya.model import get_model
    mpi.set_mpi_disabled()
    return get_model({key: info[key] for key in ("likelihood", "theory", "params")},
                     packages_path=str(PACKAGES_PATH), debug=logging.ERROR)


def _log_posterior(model, names):
    return lambda point: model.logposterior(dict(zip(names, map(float, point)))).logpost


def _check_defined(model, priors, seed, points=2000):
    low, high = np.array(list(priors.values())).T
    log_posterior = _log_posterior(model, list(priors))
    trial = np.random.default_rng(seed).uniform(low, high, (points, len(priors)))
    if not any(np.isfinite(log_posterior(point)) for point in trial):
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
        raise FitError("failed", log, "\n".join(tail))


def _read(formula, priors, datasets, settings, folder, processes, model):
    from cobaya.output import load_samples
    names = list(priors)
    nested = settings.sampler == "polychord"
    # у MCMC первые 30% каждой цепочки это путь к максимуму, их отбрасывают; у PolyChord такого пути нет
    chains = load_samples(str(folder / "chain"), skip=0 if nested else 0.3)
    samples = np.concatenate([chain[names].to_numpy(dtype=float) for chain in chains])
    weights = np.concatenate([chain["weight"].to_numpy(dtype=float) for chain in chains])
    log_post = -np.concatenate([chain["minuslogpost"].to_numpy(dtype=float) for chain in chains])

    log_posterior = _log_posterior(model, names)
    top = improve_best(log_posterior, samples[log_post.argmax()], samples.std(axis=0))
    best = dict(zip(names, map(float, top)))
    log_z = log_z_error = None
    if nested:
        evidence = yaml.safe_load((folder / "chain.logZ").read_text(encoding="utf-8"))
        log_z, log_z_error = evidence["logZ"], evidence["logZstd"]
    return CobayaFit(formula, priors, settings, samples, weights, best,
                     float(-2 * model.logposterior(best).loglike), sum(len(DATASETS[d][1]()) for d in datasets),
                     True, folder, processes, log_z, log_z_error)

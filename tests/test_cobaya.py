"""Полный расчет через Cobaya на настоящих хронометрах.

Эталон для MCMC и PolyChord это прямое суммирование по сетке параметров, без случайных чисел.
"""
import shutil

import numpy as np
import pytest

from hubbletester.data import chronometers_33
from hubbletester.formula import parse_hubble
from hubbletester.likelihoods import ChronometerLikelihood
from hubbletester.sampling import FitError, RunSettings, count_cores, quick_fit, run_cobaya
from hubbletester.sampling.cobaya_run import PACKAGES_PATH

LCDM = parse_hubble(r"H_0\sqrt{\Omega_m(1+z)^3 + 1 - \Omega_m}", ["H_0", r"\Omega_m"])
PRIORS = {"H_0": (50, 90), "Omega_m": (0.1, 0.5)}

needs_mpi = pytest.mark.skipif(not shutil.which("mpirun"), reason="не установлен MPI")
needs_polychord = pytest.mark.skipif(not (PACKAGES_PATH / "code" / "PolyChordLite").is_dir(),
                                     reason="не установлен PolyChord: python -m hubbletester.install")


def grid_log_z(formula, priors, points=121):
    """LogZ: логарифм среднего правдоподобия по приору (середины клеток сетки)."""
    likelihood = ChronometerLikelihood(chronometers_33())
    (a, b) = (low + (np.arange(points) + 0.5) / points * (high - low) for low, high in priors.values())
    first, second = priors
    chi2 = [likelihood.chi2(lambda z: formula(z, {first: x, second: y})) for x in a for y in b]
    return np.log(np.mean(np.exp(-0.5 * np.array(chi2))))


def assert_same_fit(result, reference):
    for name in reference.names:
        sigma = reference.interval(name)[1]
        assert result.interval(name) == pytest.approx(reference.interval(name), abs=0.2 * sigma)
    assert result.chi2 == pytest.approx(reference.chi2, abs=0.01)


@pytest.fixture(scope="module")
def quick():
    return quick_fit(LCDM, PRIORS, [ChronometerLikelihood(chronometers_33())])


@needs_mpi
def test_mcmc_with_mpi_equals_quick_fit(quick, tmp_path):
    result = run_cobaya(LCDM, PRIORS, ["CC"], tmp_path, RunSettings(processes=2))
    assert_same_fit(result, quick)
    assert (tmp_path / "chain.2.txt").exists() and result.log_z is None


@needs_polychord
def test_polychord_equals_quick_fit_and_grid(quick, tmp_path):
    result = run_cobaya(LCDM, PRIORS, ["CC"], tmp_path, RunSettings("polychord"))
    assert_same_fit(result, quick)
    assert result.log_z == pytest.approx(grid_log_z(LCDM, PRIORS), abs=4 * result.log_z_error)
    assert "LogZ" in result.table()


@needs_polychord
def test_log_z_when_formula_is_undefined_in_part_of_the_prior(tmp_path):
    formula = parse_hubble(r"H_0\sqrt{1 + a((1+z)^3 - 1)}", ["H_0", "a"])
    priors = {"H_0": (50, 90), "a": (-0.5, 0.5)}
    result = run_cobaya(formula, priors, ["CC"], tmp_path, RunSettings("polychord"))
    assert result.log_z == pytest.approx(grid_log_z(formula, priors), abs=4 * result.log_z_error)


@pytest.mark.parametrize("sampler", ["mcmc", pytest.param("polychord", marks=needs_polychord)])
def test_seed_repeats_the_run_on_one_core(sampler, tmp_path):
    a, b, c = (run_cobaya(LCDM, PRIORS, ["CC"], tmp_path / str(i),
                          RunSettings(sampler, seed, processes=1, precision=0.05, live=20))
               for i, seed in enumerate((89889, 89889, 1)))
    assert np.array_equal(a.samples, b.samples) and np.array_equal(a.weights, b.weights)
    assert a.best == b.best and a.log_z == b.log_z
    assert not np.array_equal(a.samples, c.samples)


def test_existing_result_is_kept_unless_asked(tmp_path):
    settings = RunSettings(processes=1, precision=0.05)
    run_cobaya(LCDM, PRIORS, ["CC"], tmp_path, settings)
    (tmp_path / "chain.9.txt").write_text("остаток старого расчета")
    (tmp_path / "notes.txt").write_text("мое")
    with pytest.raises(FitError) as error:
        run_cobaya(LCDM, PRIORS, ["CC"], tmp_path, settings)
    assert error.value.code == "exists"
    run_cobaya(LCDM, PRIORS, ["CC"], tmp_path, settings, overwrite=True)
    assert not (tmp_path / "chain.9.txt").exists() and (tmp_path / "notes.txt").exists()


@pytest.mark.parametrize("code, change", [
    ("dataset", {"datasets": ["XX"]}),
    ("dataset", {"datasets": []}),
    ("no_prior", {"priors": {"H_0": (50, 90)}}),
    ("undefined", {"priors": {**PRIORS, "H_0": (-90, -50)}}),
])
def test_bad_run(code, change, tmp_path):
    arguments = {"priors": PRIORS, "datasets": ["CC"], "settings": RunSettings(processes=1), **change}
    with pytest.raises(FitError) as error:
        run_cobaya(LCDM, folder=tmp_path / "run", **arguments)
    assert error.value.code == code and error.value.message("EN")
    assert not (tmp_path / "run").exists()


@pytest.mark.parametrize("code, settings", [
    ("sampler", {"sampler": "emcee"}),
    ("processes", {"processes": 0}),
    ("seed", {"seed": 2**32}),
    ("seed", {"seed": 2**31, "sampler": "polychord"}),
])
def test_bad_settings(code, settings):
    with pytest.raises(FitError) as error:
        RunSettings(**settings)
    assert error.value.code == code


def test_cobaya_error_is_shown(tmp_path, monkeypatch):
    monkeypatch.setattr(RunSettings, "for_cobaya", lambda self: {"mcmc": {"no_such_option": 1}})
    with pytest.raises(FitError, match="no_such_option"):
        run_cobaya(LCDM, PRIORS, ["CC"], tmp_path, RunSettings(processes=1))


def test_count_cores():
    assert count_cores() >= 1

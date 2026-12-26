"""Данные хронометров, правдоподобие и пробный фит.

Большинство тестов работают на выдуманных данных, последние два на настоящих из папки data.
"""
from pathlib import Path

import numpy as np
import pytest

from hubbletester.data import Chronometers, DataError, load_chronometers
from hubbletester.formula import parse_hubble
from hubbletester.likelihoods import ChronometerLikelihood
from hubbletester.sampling import FitError, FitSettings, quick_fit

LCDM = parse_hubble(r"H_0\sqrt{\Omega_m(1+z)^3 + 1 - \Omega_m}", ["H_0", r"\Omega_m"])
PRIORS = {"H_0": (50, 90), "Omega_m": (0.1, 0.5)}
REAL = [Path(__file__).parents[1] / "data" / name for name in ("cc33.csv", "cc33_cov.txt")]


def fake_data(h0=70, om=0.3):
    z = np.linspace(0.1, 2, 12)
    h = LCDM(z, {"H_0": h0, "Omega_m": om})
    return Chronometers(z, h, np.diag((0.05 * h) ** 2) + np.outer(0.03 * h, 0.03 * h), ("test",) * 12)


def write(folder, table=None, cov=None):
    table = table or "z,H,sigma_total,reference\n0.1,70,2,A\n0.5,90,3,B\n"
    (folder / "t.csv").write_text(table, encoding="utf-8")
    np.savetxt(folder / "c.txt", [[4, 1], [1, 9]] if cov is None else cov)
    return folder / "t.csv", folder / "c.txt"


def test_load(tmp_path):
    data = load_chronometers(*write(tmp_path))
    assert data.z.tolist() == [0.1, 0.5] and data.h.tolist() == [70, 90]
    assert data.sigma == pytest.approx([2, 3]) and data.references == ("A", "B")


@pytest.mark.parametrize("code, table, cov", [
    ("columns", "z,H\n0.1,70\n", None),
    ("bad_row", "z,H,sigma_total,reference\n0.1,семьдесят,2,A\n", None),
    ("values", "z,H,sigma_total,reference\n0.1,-70,2,A\n", None),
    ("values", "z,H,sigma_total,reference\n", None),
    ("cov_shape", None, np.eye(3)),
    ("cov_symmetric", None, [[4, 1], [2, 9]]),
    ("cov_positive", None, [[4, 7], [7, 9]]),
    ("cov_diagonal", None, [[9, 1], [1, 4]]),
])
def test_bad_files(tmp_path, code, table, cov):
    with pytest.raises(DataError) as error:
        load_chronometers(*write(tmp_path, table, cov))
    assert error.value.code == code and error.value.message("EN")


def test_missing_file(tmp_path):
    with pytest.raises(DataError, match="Не найден"):
        load_chronometers(tmp_path / "a.csv", tmp_path / "b.txt")


def test_chi2_matches_definition():
    data = fake_data()
    model = np.full(len(data), 100.0)
    residual = data.h - model
    expected = residual @ np.linalg.inv(data.cov) @ residual
    assert ChronometerLikelihood(data).chi2(lambda z: model) == pytest.approx(expected)


@pytest.mark.parametrize("bad", [np.nan, np.inf, 0, -5])
def test_chi2_rejects_bad_model(bad):
    assert ChronometerLikelihood(fake_data()).chi2(lambda z: np.where(z > 1, bad, 70.0)) == np.inf


def grid_posterior(data, priors, points=401):
    """Независимая проверка: апостериорное распределение ΛCDM на сетке, без случайных чисел."""
    h0, om = (np.linspace(*priors[name], points) for name in ("H_0", "Omega_m"))
    shape = np.sqrt(om[:, None] * (1 + data.z) ** 3 + 1 - om[:, None])
    inverse = np.linalg.inv(data.cov)
    a, b = np.einsum("ij,jk,ik->i", shape, inverse, shape), shape @ inverse @ data.h
    chi2 = data.h @ inverse @ data.h - 2 * np.outer(b, h0) + np.outer(a, h0**2)
    density = np.exp(-0.5 * (chi2 - chi2.min()))
    intervals = []
    for x, p in ((h0, density.sum(0)), (om, density.sum(1))):
        low, middle, high = np.interp([0.15865, 0.5, 0.84135], (np.cumsum(p) - p / 2) / p.sum(), x)
        intervals.append((middle, high - middle, middle - low))
    return intervals, chi2.min()


def assert_fit_equals_grid(result, data):
    intervals, chi2 = grid_posterior(data, result.priors)
    for name, expected in zip(("H_0", "Omega_m"), intervals):
        sigma = expected[1]
        assert result.interval(name) == pytest.approx(expected, abs=0.07 * sigma)
    assert result.chi2 == pytest.approx(chi2, abs=0.01) and result.converged


def test_fit_recovers_truth():
    data = fake_data()
    result = quick_fit(LCDM, PRIORS, [ChronometerLikelihood(data)])
    assert result.best == pytest.approx({"H_0": 70, "Omega_m": 0.3}, rel=1e-3)
    assert result.chi2 == pytest.approx(0, abs=1e-4)
    assert_fit_equals_grid(result, data)


def test_seed_repeats_the_fit():
    likelihood = [ChronometerLikelihood(fake_data())]
    a, b, c = (quick_fit(LCDM, PRIORS, likelihood, FitSettings(seed=s, min_steps=200, max_steps=200))
               for s in (89889, 89889, 1))
    assert np.array_equal(a.samples, b.samples) and a.best == b.best
    assert not np.array_equal(a.samples, c.samples)
    assert not a.converged and "max_steps" in a.warnings()[0]


def test_seed_ignores_global_random_state():
    likelihood = [ChronometerLikelihood(fake_data())]
    settings = FitSettings(min_steps=50, max_steps=50)
    np.random.seed(1)
    a = quick_fit(LCDM, PRIORS, likelihood, settings)
    np.random.seed(2)
    assert np.array_equal(a.samples, quick_fit(LCDM, PRIORS, likelihood, settings).samples)


def test_likelihoods_add_up():
    one = ChronometerLikelihood(fake_data())
    settings = FitSettings(min_steps=2000, max_steps=2000)
    single = quick_fit(LCDM, PRIORS, [one], settings)
    double = quick_fit(LCDM, PRIORS, [one, one], settings)
    assert double.n_data == 24
    assert double.interval("H_0")[1] < 0.85 * single.interval("H_0")[1]


def test_warns_when_prior_cuts_the_result():
    result = quick_fit(LCDM, {"H_0": (50, 90), "Omega_m": (0.1, 0.3)}, [ChronometerLikelihood(fake_data())])
    assert any("Omega_m" in text and "верхнюю" in text for text in result.warnings())
    assert "Внимание" in result.table()


@pytest.mark.parametrize("code, priors", [
    ("no_prior", {"H_0": (50, 90)}),
    ("extra_prior", {**PRIORS, "w": (-2, 0)}),
    ("bad_prior", {**PRIORS, "H_0": (90, 50)}),
    ("undefined", {**PRIORS, "H_0": (-90, -50)}),
])
def test_bad_settings(code, priors):
    with pytest.raises(FitError) as error:
        quick_fit(LCDM, priors, [ChronometerLikelihood(fake_data())])
    assert error.value.code == code and error.value.message("EN")


@pytest.mark.parametrize("seed", [-1, 2**32, 1.5])
def test_bad_seed(seed):
    with pytest.raises(FitError):
        FitSettings(seed=seed)


# --- настоящие данные -----------------------------------------------------------------
def test_real_fit_equals_grid():
    data = load_chronometers(*REAL)
    assert len(data) == 33
    assert_fit_equals_grid(quick_fit(LCDM, PRIORS, [ChronometerLikelihood(data)]), data)


def test_agrees_with_paper():
    """arXiv:2307.09501, таблица 1.2: H0 = 66.7 ± 5.3, Omega_m = 0.33 +0.08 -0.06."""
    data = load_chronometers(*REAL)
    result = quick_fit(LCDM, {"H_0": (20, 120), "Omega_m": (0.01, 0.99)}, [ChronometerLikelihood(data)])
    assert result.interval("H_0") == pytest.approx((66.7, 5.3, 5.3), abs=0.4)
    assert result.interval("Omega_m") == pytest.approx((0.33, 0.08, 0.06), abs=0.01)

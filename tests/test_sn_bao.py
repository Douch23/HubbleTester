"""Pantheon+SH0ES и DESI DR2 из Cobaya: расстояния, chi2 и совпадение с опубликованными числами."""
import shutil

import numpy as np
import pytest
from scipy.constants import c
from scipy.integrate import quad

from hubbletester.formula import parse_hubble
from hubbletester.results import criteria
from hubbletester.sampling import FitError, RunSettings, cobaya_run, compare, run_cobaya

LCDM = parse_hubble(r"H_0\sqrt{\Omega_m(1+z)^3 + 1 - \Omega_m}", ["H_0", r"\Omega_m"])
PRIORS = {"H_0": (50, 90), "Omega_m": (0.1, 0.5)}
POINT = {"H_0": 71.0, "Omega_m": 0.31, "Mb": -19.3, "rdrag": 143.0}
DATA = cobaya_run.PACKAGES_PATH / "data"

needs_data = pytest.mark.skipif(not all((DATA / name).is_dir() for name in ("sn_data", "bao_data")),
                                reason="не скачаны данные: python -m hubbletester.install")
needs_polychord = pytest.mark.skipif(not (cobaya_run.PACKAGES_PATH / "code" / "PolyChordLite").is_dir(),
                                     reason="не установлен PolyChord: python -m hubbletester.install")
needs_mpi = pytest.mark.skipif(not shutil.which("mpirun"), reason="не установлен MPI")


def distance(z):
    """Сопутствующее расстояние в Мпк, посчитанное независимо от программы."""
    return quad(lambda x: c / 1e3 / LCDM(x, POINT), 0, z, epsabs=0, epsrel=1e-11)[0]


def chi2_sn():
    folder = DATA / "sn_data" / "PantheonPlus"
    table = np.genfromtxt(folder / "Pantheon+SH0ES.dat", names=True, dtype=None, encoding=None)
    cov = np.loadtxt(folder / "Pantheon+SH0ES_STAT+SYS.cov", skiprows=1).reshape(len(table), -1)
    cepheid = table["IS_CALIBRATOR"] == 1
    used = cepheid | (table["zHD"] > 0.01)
    mu = np.array([5 * np.log10((1 + row["zHEL"]) * distance(row["zHD"])) + 25 for row in table])
    residual = (table["m_b_corr"] - POINT["Mb"] - np.where(cepheid, table["CEPH_DIST"], mu))[used]
    return residual @ np.linalg.solve(cov[np.ix_(used, used)], residual), used.sum()


def chi2_bao():
    name = str(DATA / "bao_data" / "desi_bao_dr2" / "desi_gaussian_bao_ALL_GCcomb_{}.txt")
    rows = [line.split() for line in open(name.format("mean")) if not line.startswith("#")]
    residual = []
    for z, value, kind in rows:
        z = float(z)
        across, along = distance(z), c / 1e3 / LCDM(z, POINT)
        model = {"DM": across, "DH": along, "DV": (z * across**2 * along) ** (1 / 3)}[kind[:2]]
        residual.append(model / POINT["rdrag"] - float(value))
    return residual @ np.linalg.solve(np.loadtxt(name.format("cov")), residual), len(rows)


def cobaya_model(datasets, tmp_path, monkeypatch, formula=LCDM, priors=PRIORS):
    """Модель, которую run_cobaya передает сэмплеру; сам расчет не запускается."""
    monkeypatch.setattr(cobaya_run, "_launch", lambda *_: None)
    monkeypatch.setattr(cobaya_run, "_read", lambda *arguments: arguments[-1])
    return run_cobaya(formula, priors, datasets, tmp_path, RunSettings(processes=1))


@needs_data
def test_chi2_equals_independent_calculation(tmp_path, monkeypatch):
    model = cobaya_model(["CC", "SN", "BAO"], tmp_path, monkeypatch)
    chi2 = {name: -2 * value for name, value in model.loglikes(cobaya_run._sampled(POINT), as_dict=True)[0].items()}
    (sn, sn_size), (bao, bao_size) = chi2_sn(), chi2_bao()
    assert chi2["SN"] == pytest.approx(sn, abs=1e-3) and chi2["BAO"] == pytest.approx(bao, abs=1e-4)
    assert (sn_size, bao_size) == (1657, 13)
    assert model.logposterior(cobaya_run._sampled(POINT)).loglike == pytest.approx(-0.5 * sum(chi2.values()))


@needs_data
def test_formula_undefined_between_data_points_is_rejected(tmp_path, monkeypatch):
    """При z < 0.06 нет ни одной точки BAO, но через эти z проходит интеграл расстояния."""
    formula = parse_hubble(r"H_0\sqrt{(z - a)(z - b) + z}", ["H_0", "a", "b"])
    model = cobaya_model(["BAO"], tmp_path, monkeypatch, formula, {"H_0": (50, 90), "a": (-1, 1), "b": (-1, 1)})
    for a, b, defined in ((0.6, 0.6, True), (0.2, -0.4, False)):
        point = cobaya_run._sampled({"H_0": 70, "a": a, "b": b, "rdrag": 147})
        assert np.isfinite(model.logposterior(point).logpost) == defined


@needs_data
def test_nuisance_prior_and_unused_one(tmp_path, monkeypatch):
    monkeypatch.setattr(cobaya_run, "_launch", lambda *_: None)
    monkeypatch.setattr(cobaya_run, "_read", lambda formula, priors, *_: priors)
    nuisance = {"rdrag": (140, 150), "Mb": (-19.5, -19)}
    priors = run_cobaya(LCDM, PRIORS, ["BAO"], tmp_path, RunSettings(processes=1), nuisance=nuisance)
    assert priors == {**PRIORS, "rdrag": (140, 150)}


@needs_data
def test_rdrag_prior_is_flat(tmp_path, monkeypatch):
    """Сэмплер ходит по 1/r_d, но приор на r_d должен остаться плоским."""
    model = cobaya_model(["BAO"], tmp_path, monkeypatch)
    inverse = model.prior.sample(20000, random_state=np.random.default_rng(1))[
        :, list(model.parameterization.sampled_params()).index("inverse_rdrag")]
    counts, _ = np.histogram(1 / inverse, bins=10, range=(100, 200))
    assert counts.sum() == 20000 and counts == pytest.approx(2000, abs=200)


def test_rdrag_prior_must_be_positive(tmp_path):
    with pytest.raises(FitError) as error:
        run_cobaya(LCDM, PRIORS, ["BAO"], tmp_path, RunSettings(processes=1), nuisance={"rdrag": (0, 200)})
    assert error.value.code in ("positive_prior", "no_data") and error.value.message("EN")


def test_unknown_nuisance(tmp_path):
    with pytest.raises(FitError) as error:
        run_cobaya(LCDM, PRIORS, ["CC"], tmp_path, nuisance={"r_d": (140, 150)})
    assert error.value.code == "nuisance" and "rdrag" in error.value.message("EN")


def test_missing_data_message(tmp_path, monkeypatch):
    monkeypatch.setattr(cobaya_run, "PACKAGES_PATH", tmp_path)
    with pytest.raises(FitError, match="hubbletester.install") as error:
        run_cobaya(LCDM, PRIORS, ["CC", "SN"], tmp_path / "run", RunSettings(processes=1))
    assert error.value.code == "no_data" and "SN" in error.value.message("EN")


@needs_data
@needs_mpi
def test_supernovae_agree_with_paper(tmp_path):
    """arXiv:2202.04077, плоская ΛCDM: H0 = 73.6 ± 1.1, Omega_m = 0.334 ± 0.018."""
    result = run_cobaya(LCDM, PRIORS, ["SN"], tmp_path, RunSettings(precision=0.02))
    assert result.interval("H_0") == pytest.approx((73.6, 1.1, 1.1), abs=0.3)
    assert result.interval("Omega_m") == pytest.approx((0.334, 0.018, 0.018), abs=0.006)
    assert "arXiv:2202.04077" in result.table()


@needs_data
@needs_polychord
def test_bao_agree_with_paper(tmp_path):
    """arXiv:2503.14738, плоская ΛCDM: Omega_m = 0.2975 ± 0.0086, h r_d = 101.54 ± 0.73 Мпк."""
    result = run_cobaya(LCDM, PRIORS, ["BAO"], tmp_path, RunSettings("polychord", live=50))
    assert result.interval("Omega_m") == pytest.approx((0.2975, 0.0086, 0.0086), abs=0.003)
    assert result.hubble_rdrag() == pytest.approx((10154, 73, 73), abs=25)
    assert criteria(result).p_d == pytest.approx(2, abs=0.3)      # параметров 3, но определяются Omega_m и H_0·r_d
    table = compare({"первый": result, "второй": result}).splitlines()
    assert len(table) == 3 and "rdrag" in table[0]

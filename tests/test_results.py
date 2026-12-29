"""Кинематика, информационные критерии, графики и отчет."""
import re

import matplotlib
import numpy as np
import pytest
from PIL import Image
from scipy.constants import c
from scipy.integrate import quad

from hubbletester.data import chronometers_33
from hubbletester.formula import parse_hubble
from hubbletester.likelihoods import ChronometerLikelihood
from hubbletester.results import criteria, differences, kinematics, make_comparison, make_report, overview, references
from hubbletester.results import plots, tables
from hubbletester.results.comparison import Comparison, build_comparison
from hubbletester.results.criteria import Difference
from hubbletester.results.kinematics import quantities, transition_redshift
from hubbletester.results.plots import binned
from hubbletester.results.report import formula_picture
from hubbletester.results.text import latex_number, plain_number, table_number
from hubbletester.sampling import CobayaFit, Fit, RunSettings, cobaya_run, is_lcdm, run_cobaya, run_lcdm
from hubbletester.sampling.components import comoving_distance
from hubbletester.sampling.lcdm import lcdm_priors

matplotlib.use("Agg")
LCDM = parse_hubble(r"H_0\sqrt{\Omega_m(1+z)^3 + 1 - \Omega_m}", ["H_0", r"\Omega_m"])
WCDM = parse_hubble(r"H_0\sqrt{\Omega_{m0}(1+z)^3 + (1 - \Omega_{m0})(1+z)^{3(1+w)}}", ["H_0", r"\Omega_{m0}", "w"])
PRIORS = {"H_0": (50, 90), "Omega_m": (0.1, 0.5)}
W_PRIORS = {"H_0": (50, 90), "Omega_m0": (0.1, 0.5), "w": (-2, 0)}
Z = np.linspace(0, 2.5, 251)
DATA = cobaya_run.PACKAGES_PATH / "data"
needs_data = pytest.mark.skipif(not all((DATA / name).is_dir() for name in ("sn_data", "bao_data")),
                                reason="не скачаны данные: python -m hubbletester.install")


def fake_fit(formula=LCDM, priors=PRIORS, center=(70, 0.3), sigma=(1, 0.02), count=4000):
    samples = np.random.default_rng(0).normal(center, sigma, (count, len(center)))
    return Fit(formula, priors, RunSettings(), samples, np.ones(count), dict(zip(priors, center)), 10.0, 12.0, 33, True)


def onset(omega):
    """z, при котором q = 0 в ΛCDM: Ω_m (1+z)³ = 2 (1 - Ω_m)."""
    return np.cbrt(2 * (1 - omega) / omega) - 1


# --- кинематика ---------------------------------------------------------------
def test_lcdm_kinematics_equals_analytic():
    got = quantities(LCDM, {"H_0": 70, "Omega_m": 0.3}, Z)
    matter = 0.3 * (1 + Z) ** 3 / (0.3 * (1 + Z) ** 3 + 0.7)
    np.testing.assert_allclose(got["q"], 1.5 * matter - 1, atol=1e-12)
    np.testing.assert_allclose(got["w"], matter - 1, atol=1e-12)
    np.testing.assert_allclose(got["j"], 1, atol=1e-12)


def test_wcdm_kinematics_equals_analytic():
    omega, w = 0.3, -0.8
    got = quantities(WCDM, {"H_0": 70, "Omega_m0": omega, "w": w}, Z)
    dark = (1 - omega) * (1 + Z) ** (3 * w) / (omega + (1 - omega) * (1 + Z) ** (3 * w))
    np.testing.assert_allclose(got["q"], 0.5 * (1 + 3 * w * dark), atol=1e-12)
    np.testing.assert_allclose(got["j"], 1 + 4.5 * w * (1 + w) * dark, atol=1e-12)


def test_om_diagnostic():
    """В ΛCDM постоянна; при w > -1 падает с z, при w < -1 растет; без материи в формуле тоже определена."""
    np.testing.assert_allclose(quantities(LCDM, {"H_0": 70, "Omega_m": 0.3}, Z)["Om"], 0.3, atol=1e-12)
    for w, sign in ((-0.8, -1), (-1.2, 1)):
        om = quantities(WCDM, {"H_0": 70, "Omega_m0": 0.3, "w": w}, Z)["Om"]
        x = 1 + Z[1:]
        np.testing.assert_allclose(om[1:], 0.3 + 0.7 * (x ** (3 * (1 + w)) - 1) / (x**3 - 1), atol=1e-12)
        assert om[0] == pytest.approx(0.3 + 0.7 * (1 + w)) and (sign * np.diff(om) > 0).all()
    power = quantities(parse_hubble(r"A(1+z)^n", ["A", "n"]), {"A": 70, "n": 1.0}, Z)["Om"]
    assert power[0] == pytest.approx(2 / 3) and power[100] == pytest.approx(3 / 7)


def test_om_difference():
    item = kinematics(fake_fit())
    assert table_number(item.om_change()) == "0 (точно)" and item.now("Om") == pytest.approx((0.3, 0.02, 0.02), abs=2e-3)
    item = kinematics(fake_fit(WCDM, W_PRIORS, (70, 0.3, -0.8), (1, 1e-6, 1e-6)))
    assert item.om_change()[0] == pytest.approx(0.7 * 0.2 - 0.7 * (2**0.6 - 1) / 7, abs=1e-5)
    assert tables.om({"CC": item})[0][1:] == ["Om(0)", "Om(1)", "Om(0) − Om(1)"]


def test_transition_redshift():
    q = quantities(LCDM, {"H_0": 70, "Omega_m": 0.3}, Z)["q"]
    assert transition_redshift(Z, q) == pytest.approx(onset(0.3), abs=1e-4)
    assert np.isnan(transition_redshift(Z, np.full_like(Z, 0.5)))       # всегда замедление
    assert np.isnan(transition_redshift(Z, np.full_like(Z, -0.5)))      # всегда ускорение
    assert transition_redshift(Z, -np.cos(3 * Z)) == pytest.approx(np.pi / 6, abs=1e-3)      # ближайший из двух
    assert transition_redshift(Z, np.cos(3 * Z)) == pytest.approx(np.pi / 2, abs=1e-3)       # сейчас замедление


def test_transition_interval():
    fit = fake_fit()
    middle, up, down = fit.interval("Omega_m")
    z, z_up, z_down = kinematics(fit).transition()
    expected = onset(middle), onset(middle - down) - onset(middle), onset(middle) - onset(middle + up)
    assert (z, z_up, z_down) == pytest.approx(expected, abs=2e-3)


def test_no_transition():
    item = kinematics(fake_fit(parse_hubble(r"H_0(1+z)^a", ["H_0", "a"]), {"H_0": (50, 90), "a": (0, 3)}, (70, 2)))
    assert item.transition() is None and item.transition_share == 0
    assert item.now("q") == pytest.approx((1, 0.02, 0.02), abs=2e-3)


def test_second_derivative_of_modulus():
    formula = parse_hubble(r"H_0(3 + \left|a z - 1\right|)", ["H_0", "a"])
    np.testing.assert_array_equal(formula.function(2)(Z, {"H_0": 70, "a": 0.7}), 0)


# --- критерии -----------------------------------------------------------------
def test_criteria_values():
    got = criteria(fake_fit())
    assert (got.aic, got.dic, got.p_d) == (14, 14, 2)
    assert got.bic == pytest.approx(10 + 2 * np.log(33)) and got.chi2_per_dof == pytest.approx(10 / 31)


@pytest.mark.parametrize("name, value, verdict", [
    ("AIC", 1.9, "различие несущественно"), ("AIC", -3, "умеренное преимущество модели"),
    ("BIC", 7, "сильное преимущество ΛCDM"), ("DIC", -11, "очень сильное преимущество модели"),
    ("LogZ", -0.9, "различие несущественно"), ("LogZ", 2, "слабое преимущество модели"),
    ("LogZ", -3, "умеренное преимущество ΛCDM"), ("LogZ", 6, "сильное преимущество модели"),
])
def test_verdict(name, value, verdict):
    assert Difference(name, value).verdict() == verdict


def test_reference_model():
    renamed = parse_hubble(r"h\sqrt{\Omega_m(1+z)^3 + 1 - \Omega_m}", ["h", r"\Omega_m"])
    same = parse_hubble(r"H^2(z) = H_0^2(\Omega_{m0}(1+z)^3 + 1 - \Omega_{m0})", ["H_0", r"\Omega_{m0}"])
    assert is_lcdm(LCDM) and is_lcdm(same)
    assert not is_lcdm(WCDM) and not is_lcdm(renamed)
    assert not is_lcdm(parse_hubble(r"H_0\sqrt{\Omega_m(1+z)^3 + 1}", ["H_0", r"\Omega_m"]))
    assert lcdm_priors({"H_0": (60, 80), "Omega_m0": (0.2, 0.4), "w": (-2, 0)}) == {"H_0": (60, 80), "Omega_m": (0.2, 0.4)}
    assert lcdm_priors({"w": (-2, 0)}) == PRIORS


# --- числа и названия -----------------------------------------------------------
def test_numbers():
    assert plain_number((73.52, 0.99, 0.95)) == "73.52 +0.99 −0.95"
    assert table_number((73.52, 0.99, 0.95)) == '73.52<span class="errors"><super>+0.99</super><sub>−0.95</sub></span>'
    assert plain_number((-0.5, 0.1, 0.1)) == "−0.50 ± 0.10"
    assert plain_number((1.0, 2e-16, 0.0)) == "1 (точно)" and plain_number(None) == "нет"
    assert latex_number((0.33, 0.07, 0.06)) == r"0.330^{+0.070}_{-0.060}"


@pytest.mark.parametrize("latex", [r"H_0 \operatorname{arsinh}(1+z)", r"H_0 \mathrm{W}_{-1}(-\frac{0.1}{1+z})",
                                   r"H_0 \sqrt[3]{\left|1 + z\right|} \log_{10}(3+z)"])
def testformula_picture(latex):
    assert len(formula_picture(parse_hubble(latex, ["H_0"])).getvalue()) > 1000


# --- графики и отчет ------------------------------------------------------------
def test_distance_equals_quad():
    values, z = {"H_0": 71.0, "Omega_m": 0.31}, np.array([0.01, 0.5, 2.3])
    expected = [quad(lambda x: c / 1e3 / LCDM(x, values), 0, end, epsrel=1e-11)[0] for end in z]
    np.testing.assert_allclose(comoving_distance(LCDM, values, z), expected, rtol=1e-9)


def test_binned_mean():
    residual, sigma, groups = np.array([1.0, 3.0, 5.0]), np.array([1.0, 1.0, 2.0]), np.array([0, 0, 1])
    mean, error = binned(residual, np.diag(1 / sigma**2), groups)
    assert mean == pytest.approx([2, 5]) and error == pytest.approx([np.sqrt(0.5), 2])


@pytest.mark.parametrize("sampler, absent", [("mcmc", "1502.01856"), ("polychord", "1304.4473")])
def test_references_cover_the_data(sampler, absent):
    for name, dataset in cobaya_run.DATASETS.items():
        text = str(references.used({name}, sampler))
        assert all(paper in text for paper in re.findall(r"\d{4}\.\d{5}", dataset.cite))
        assert "2005.05290" in text and "1910.13970" in text and absent not in text
    assert "0412269" in str(references.used({"CC"}, sampler)) and "0412269" not in str(references.used({"SN"}, sampler))


def test_report_on_chronometers(tmp_path):
    settings = RunSettings(processes=1, precision=0.05)
    fits = {"CC": run_cobaya(WCDM, W_PRIORS, ["CC"], tmp_path / "w", settings)}
    reference = {"CC": run_lcdm(W_PRIORS, ["CC"], tmp_path / "lcdm", settings)}
    assert [d.name for d in differences(fits["CC"], reference["CC"])] == ["AIC", "BIC", "DIC"]
    assert fits["CC"].chi2 <= reference["CC"].chi2 + 1e-3       # ΛCDM это частный случай, w = -1
    assert criteria(reference["CC"]).p_d == pytest.approx(2, abs=0.5)

    folder = make_report(fits, tmp_path / "reports", reference)
    names = {"triangle_CC", "hubble_CC", "q", "j", "w_eff", "Om"}
    assert {path.name for path in folder.iterdir()} == {"report.pdf", "captions.txt", "captions.tex", "figures"}
    assert {path.name for path in (folder / "figures").iterdir()} == {f"{n}.{kind}" for n in names for kind in ("png", "pdf")}
    assert (folder / "report.pdf").read_bytes().startswith(b"%PDF")
    with Image.open(folder / "figures" / "hubble_CC.png") as picture:
        assert picture.width > 3000             # около 5.8 дюйма при 600 точках на дюйм
    captions = (folder / "captions.txt").read_text(encoding="utf-8")
    assert "Рисунок 1." in captions and "Moresco" in captions and "$" not in captions
    assert "переход к ускорению" in overview(fits, reference) and "BIC" in overview(fits, reference)


def full_fit(formula, priors, folder, monkeypatch):
    """Результат по всем данным с выдуманной цепочкой: сам расчет не запускается."""
    monkeypatch.setattr(cobaya_run, "_launch", lambda *_: None)
    monkeypatch.setattr(cobaya_run, "_read", lambda *arguments: arguments)
    _, priors, settings, folder, processes, model = run_cobaya(formula, priors, ["CC", "SN", "BAO"], folder,
                                                               RunSettings(processes=1))
    best = {"H_0": 73.3, "Omega_m": 0.303, "Omega_m0": 0.303, "w": -1, "Mb": -19.26, "rdrag": 137.9}
    best = {name: best[name] for name in priors}
    samples = np.random.default_rng(0).normal(list(best.values()), 0.01, (500, len(best)))
    parts = dict.fromkeys(("CC", "SN", "BAO"), 10.0)
    return CobayaFit(formula, priors, settings, samples, np.ones(500), best, 30.0, 34.0, 1703, True, parts,
                     dict(model.likelihood), folder, processes, -20.0, 0.1)


@needs_data
def test_report_on_all_data(tmp_path, monkeypatch):
    fit = full_fit(WCDM, W_PRIORS, tmp_path / "w", monkeypatch)
    reference = full_fit(LCDM, PRIORS, tmp_path / "lcdm", monkeypatch)
    folder = make_report({"все": fit, "еще раз": fit}, tmp_path / "reports", {"все": reference})
    names = {path.name for path in (folder / "figures").iterdir()}
    assert {"triangle_все.png", "triangle_all.png", "hubble_все.png", "supernovae_все.png", "bao_все.png"} <= names
    assert [d.name for d in differences(fit, reference)][-1] == "LogZ"


def words(figure):
    return [text for text in figure.findobj(matplotlib.text.Text) if text.get_text().strip()]


@needs_data
def test_comparison_of_models(tmp_path, monkeypatch):
    """Omega_m0 и Omega_m это один параметр; у LogZ лучше больше; ΛCDM служит точкой отсчета."""
    fit = full_fit(WCDM, W_PRIORS, tmp_path / "w", monkeypatch)
    lcdm = full_fit(LCDM, PRIORS, tmp_path / "lcdm", monkeypatch)
    item, report, reports = build_comparison({"wCDM": {"все": fit}, "еще": {"все": fit, "одна": fit}}, tmp_path / "reports",
                                             {"все": lcdm})
    assert list(item.groups) == ["все"] and item.main == "ΛCDM" and item.flat
    assert set(item.shared("все")) == {"H_0", "Omega_m", "Mb", "rdrag"} and set(item.names("все")) - set(item.shared("все")) == {"w"}
    names = {path.name for path in (report.folder / "figures").glob("*.png")}
    assert names == {f"{name}_все.png" for name in ("q", "j", "w_eff", "Om", "triangle", "hubble", "supernovae", "bao")}
    assert {path.name for path in report.folder.iterdir()} == {"comparison.pdf", "captions.txt", "captions.tex", "figures",
                                                               "1_wCDM", "2_еще"}
    assert (reports["еще"].folder / "report.pdf").is_file()
    rows = tables.criteria_values(item.groups, best=True)
    assert rows[1] == ["все"] and rows[2][0] == "ΛCDM" and rows[2][5].startswith("<b>")      # у ΛCDM меньше параметров


def test_comparison_needs_two_models():
    fit = {"CC": fake_cobaya()}
    for models in ({"a": fit}, {"a": fit, "b": {"SN": fit["CC"]}}, {}):
        with pytest.raises(ValueError):
            make_comparison(models)


def fake_cobaya(**changes):
    return CobayaFit(**{**vars(fake_fit()), "chi2_parts": {"CC": 10.0}, "likelihoods": {}, "folder": None, "processes": 1,
                        **changes})


def test_different_priors_are_reported():
    """LogZ двух моделей с разными приорами у общего параметра сравнивать нельзя, об этом надо предупредить."""
    one, other = fake_cobaya(log_z=-1, log_z_error=0.1), fake_cobaya(log_z=-2, log_z_error=0.1, priors={**PRIORS, "H_0": (0, 200)})
    assert len(Comparison({"a": {"CC": one}, "b": {"CC": other}}, "a", {}, False).warnings()) == 1
    assert not Comparison({"a": {"CC": one}, "b": {"CC": one}}, "a", {}, False).warnings()
    assert not Comparison({"a": {"CC": fake_cobaya()}, "b": {"CC": fake_cobaya(priors=other.priors)}}, "a", {}, False).warnings()


def test_letters_and_axes_are_large_enough(monkeypatch):
    """Рисунок в статье уменьшают, поэтому надписи не мельче 12 пунктов, а оси на 30% толще обычных."""
    fit = fake_cobaya()
    curves = plots.all_kinematics({"CC": fit})
    triangle = plots.plot_triangle(fit, "CC")
    for ax in filter(lambda ax: ax.get_title(), triangle.axes):         # значения над диагональю мельче, чтобы помещались
        assert ax.title.get_window_extent().width < ax.bbox.width
        ax.set_title("")
    for figure in (plots.plot_hubble(fit, chronometers_33()), triangle, plots.plot_kinematics("q", curves),
                   plots.plot_models_hubble({"a": fit, "b": fit}, chronometers_33(), "a", plots.model_colors("ab", "a"))):
        assert min(text.get_size() for text in words(figure)) >= 12
    assert plots.plot_kinematics("j", curves).axes[0].spines["left"].get_linewidth() >= 1.3 * 0.8


def test_formula_without_name():
    assert LCDM.name == "" and parse_hubble(r"H_0 (1+z)^n", ["H_0", "n"], "степень").name == "степень"


def test_different_data_are_not_compared(tmp_path):
    settings = RunSettings(processes=1, precision=0.05)
    fit = run_cobaya(LCDM, PRIORS, ["CC"], tmp_path, settings)
    other = CobayaFit(**{**vars(fit), "chi2_parts": {"SN": 1.0}})
    with pytest.raises(ValueError):
        differences(fit, other)

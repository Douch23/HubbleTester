"""Тексты на трех языках: все переведено, ничего не испорчено, язык переключается везде."""
import ast
import re
from pathlib import Path

import matplotlib
import numpy as np
import pytest

from hubbletester.formula import FormulaError, parse_hubble
from hubbletester.results import kinematics, make_report, plot_kinematics, references
from hubbletester.sampling import CobayaFit, FitError, RunSettings
from hubbletester.sampling.cobaya_run import DATASETS
from hubbletester.texts import LANGUAGES, TEXTS, get_language, latex, markup, plain, problems, read, say, set_language, using

matplotlib.use("Agg")
ROOT = Path(__file__).resolve().parents[1]
OTHER = [language for language in LANGUAGES if language != "RU"]


@pytest.fixture(autouse=True)
def russian():
    set_language("RU")
    yield
    set_language("RU")


def fake_fit():
    formula = parse_hubble(r"H_0\sqrt{\Omega_m(1+z)^3 + 1 - \Omega_m}", ["H_0", r"\Omega_m"])
    samples = np.random.default_rng(0).normal((70, 0.3), (1, 0.02), (4000, 2))
    return CobayaFit(formula, {"H_0": (50, 90), "Omega_m": (0.1, 0.5)}, RunSettings(), samples, np.ones(4000),
                     {"H_0": 70, "Omega_m": 0.3}, 10.0, 12.0, 33, True, {"CC": 10.0}, {}, Path("runs/cc"), 1)


def test_all_texts_are_complete():
    assert problems(TEXTS) == []


def test_problems_are_found():
    good = {"RU": "от {low}", "KZ": "{low}", "EN": "from {low}"}
    assert problems({"a": good}) == []
    for change in ({"EN": ""}, {"KZ": "low"}, {"RU": "$z от {low}"}, {"RU": "всё {low}"}, {"RU": "это \u2014 {low}"}):
        assert len(problems({"a": {**good, **change}})) == 1


def test_every_used_text_exists():
    code = "\n".join(path.read_text(encoding="utf-8") for path in
                     [*(ROOT / "hubbletester").rglob("*.py"), ROOT / "hubbletester.ipynb"])
    names = set(re.findall(r"""["']((?:%s)\.[a-z_A-Z.]+)["']""" % "|".join({n.split(".")[0] for n in TEXTS}),
                           code.replace("\\", "")))
    names -= {"report.pdf", "report.txt", "ui.error"}
    assert names <= TEXTS.keys()
    # ошибки: класс задает раздел, код стоит в raise
    for section, error in (("formula", "FormulaError"), ("fit", "FitError"), ("data", "DataError")):
        codes = {node.args[0].value for path in (ROOT / "hubbletester").rglob("*.py")
                 for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
                 if isinstance(node, ast.Call) and getattr(node.func, "id", "") == error and node.args
                 and isinstance(node.args[0], ast.Constant)}
        assert {f"{section}.{code}" for code in codes} <= TEXTS.keys()


def test_file_format(tmp_path):
    path = tmp_path / "a.txt"
    path.write_bytes("\ufeff# пояснение\r\n[a.b]\r\nru: первая\r\n   вторая: строка\r\nen: one\r\n".encode())
    assert read(path) == {"a.b": {"RU": "первая вторая: строка", "EN": "one"}}
    path.write_text("[a]\nru: да\nkk: иә\nEn: yes", encoding="utf-8")      # регистр не важен, KK это прежнее KZ
    assert read(path) == {"a": {"RU": "да", "KZ": "иә", "EN": "yes"}}
    for broken in ("RU: без имени", "[a]\nru: x\n[a]", "[a]\nru: x\nru: y"):
        path.write_text(broken, encoding="utf-8")
        with pytest.raises(ValueError, match="строка"):
            read(path)


def test_language_choice():
    with using("KZ"):
        assert get_language() == "KZ" and say("report.settings") == TEXTS["report.settings"]["KZ"]
    assert get_language() == "RU"
    set_language("kz")
    assert get_language() == "KZ" and say("common.none", lang="en") == "none"
    with pytest.raises(ValueError):
        set_language("DE")


def test_errors_speak_the_chosen_language():
    with pytest.raises(FormulaError) as formula:
        parse_hubble(r"\frac{H_0}{2} + z2", ["H_0"])
    with pytest.raises(FitError) as fit:
        RunSettings(sampler="emcee")
    seen = set()
    for language in LANGUAGES:
        set_language(language)
        assert "emcee" in str(fit.value) and "^" in str(formula.value)
        seen |= {str(fit.value), str(formula.value)}
    assert len(seen) == 6


def test_braces_of_latex_survive():
    assert say("formula.power_digits", 12).endswith("^{12}.")
    assert r"\frac{a}{b}" in say("formula.slash")


def test_formulas_inside_texts():
    text = r"$\omega_{\mathrm{eff}} = -1/3$, $z_t$, $\chi^2_{min}$, $\sqrt{z}$, ±1σ, 68% <b>"
    assert plain(text) == "ω_eff = −1/3, z_t, χ²_min, √z, ±1σ, 68% <b>"
    assert markup(text) == ("ω<sub>eff</sub> = −1/3, z<sub>t</sub>, χ²<sub>min</sub>, √z, ±1σ, 68% &lt;b&gt;")
    assert latex("w₀wₐCDM, x^2") == r"w$_0$w$_a$CDM, x\^{}2"
    assert latex("±1σ, 68%, ΛCDM, a_b, $z_t$") == r"$\pm$1$\sigma$, 68\%, $\Lambda$CDM, a\_b, $z_t$"
    assert markup(r"$\Omega_{m0}$") == "Ω<sub>m0</sub>" and markup(r"$\lambda$") == "λ"


def visible(figure):
    return [text.get_text() for text in figure.findobj(matplotlib.text.Text)]


@pytest.mark.parametrize("language", OTHER)
def test_plots_and_captions_are_translated(language, tmp_path):
    fit = fake_fit()
    set_language(language)
    assert say("plot.transition") in visible(plot_kinematics("q", {"CC": kinematics(fit)}))
    set_language("RU")
    folder = make_report({"CC": fit}, tmp_path, language=language)
    captions = (folder / "captions.txt").read_text(encoding="utf-8")
    assert plain(TEXTS["caption.j"][language]) in captions and plain(TEXTS["caption.j"]["RU"]) not in captions
    assert get_language() == "RU"


@pytest.mark.parametrize("language", OTHER)
def test_references_are_the_same_in_all_languages(language):
    def links(lang):
        with using(lang):
            return [re.findall(r"\]\((https?://[^)]+)\)", body) for body in references.sections().values()]
    assert links(language) == links("RU")
    with using(language):
        titles = [title for title, _ in references.used(set(DATASETS), "mcmc")]
    assert len(titles) == 5

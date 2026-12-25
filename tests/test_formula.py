"""Запуск: python -m pytest"""
import numpy as np
import pytest
from scipy.integrate import quad

from hubbletester.formula import FormulaError, parse_hubble
from hubbletester.formula.errors import MESSAGES
from hubbletester.formula.lambert import BRANCH_POINT, w0, wm1

Z = np.linspace(0, 3, 13)
H, OM, OL, OR = "H_0", r"\Omega_m", r"\Omega_\Lambda", r"\Omega_r"
V = {"H_0": 70.0, "Omega_m": 0.3, "Omega_Lambda": 0.7, "Omega_r": 9e-5, "w_0": -0.9, "w_a": 0.2,
     "alpha": 0.4, "beta": 1.3, "W": 0.5, "W_0": 0.5, "w": -0.9, "n": 0.2, "lambda_": 0.4,
     "Omega_m0": 0.3, "Omega_m_0": 0.3, "e": 2.0, "A": 0.3, "Om": 0.3}


def value(latex, params, z=Z):
    f = parse_hubble(latex, params)
    return f(z, {name: V[name] for name in f.params})


LCDM = 70 * np.sqrt(0.3 * (1 + Z) ** 3 + 0.7)
x = 1 + Z

# --- модели из литературы: ответ справа написан вручную на numpy -------------------
MODELS = {
    "LCDM": (r"H_0\sqrt{\Omega_m(1+z)^3+1-\Omega_m}", [H, OM], LCDM),
    "LCDM, три компоненты": (
        r"H(z) = H_0 \sqrt{\Omega_r (1+z)^4 + \Omega_m (1+z)^3 + \Omega_{\Lambda}}", [H, OR, OM, OL],
        70 * np.sqrt(9e-5 * x**4 + 0.3 * x**3 + 0.7)),
    "CPL": (
        r"H_0 \left[ \Omega_m (1+z)^{3} + (1-\Omega_m)(1+z)^{3(1+w_0+w_a)}"
        r" \exp\left(-\frac{3 w_a z}{1+z}\right) \right]^{1/2}", [H, OM, "w_0", "w_a"],
        70 * np.sqrt(0.3 * x**3 + 0.7 * x**(3 * 0.3) * np.exp(-0.6 * Z / x))),
    "газ Чаплыгина": (
        r"H_0\sqrt{\left(A+(1-A)(1+z)^{3(1+\alpha)}\right)^{\frac{1}{1+\alpha}}}", [H, "A", r"\alpha"],
        70 * np.sqrt((0.3 + 0.7 * x**4.2) ** (1 / 1.4))),
    "DGP": (
        r"H_0\left(\sqrt{\Omega_m(1+z)^3+\frac{(1-\Omega_m)^2}{4}}+\frac{1-\Omega_m}{2}\right)", [H, OM],
        70 * (np.sqrt(0.3 * x**3 + 0.49 / 4) + 0.35)),
    "логарифмическая": (
        r"H_0\sqrt{\Omega_m(1+z)^3+(1-\Omega_m)(1+\alpha\ln(1+z))}", [H, OM, r"\alpha"],
        70 * np.sqrt(0.3 * x**3 + 0.7 * (1 + 0.4 * np.log(x)))),
    "H^2": (r"H^2(z)=H_0^2\left(\Omega_m(1+z)^3+1-\Omega_m\right)", [H, OM], LCDM),
}


@pytest.mark.parametrize("name", MODELS)
def test_models(name):
    latex, params, expected = MODELS[name]
    np.testing.assert_allclose(value(latex, params), expected, rtol=1e-12)


# --- разные записи одного и того же ----------------------------------------------------
@pytest.mark.parametrize("latex, expected", [
    (r"\frac12 z", Z / 2), (r"\dfrac{z}{2}", Z / 2), (r"\frac z2", Z / 2), ("z/2", Z / 2),
    (r"1/2 \cdot z", Z / 2), ("2z/3", 2 * Z / 3), (r"2 \times z", 2 * Z), ("2·z", 2 * Z),
    ("-z^2", -Z**2), ("(-z)^2", Z**2), ("z - 1 - 1", Z - 2), ("z-(1-2)", Z + 1),
    (r"\sqrt[3]{z}", Z ** (1 / 3)), (r"\sqrt z", Z**0.5), (r"\sqrt2 z", 2**0.5 * Z),
    (r"\ln^2(1+z)", np.log(x)**2), (r"(\ln(1+z))^2", np.log(x)**2), (r"\ln((1+z)^2)", 2 * np.log(x)),
    (r"\ln\frac{1+z}{2}", np.log(x / 2)), (r"\cos z", np.cos(Z)), (r"\exp{(-z)}", np.exp(-Z)),
    (r"\log_{10}(1+z)", np.log10(x)), (r"\lg(1+z)", np.log10(x)), (r"\log_2(1+z)", np.log2(x)),
    ("e^{-z}", np.exp(-Z)), (r"\mathrm{e}^{-z}", np.exp(-Z)), (r"\pi z", np.pi * Z), ("πz", np.pi * Z),
    ("|z-1|", abs(Z - 1)), (r"\left|z-1\right|^2", (Z - 1)**2), (r"2|z-1||z|", 2 * abs(Z - 1) * Z),
    (r"\bigl(1+z\bigr)^2", x**2), (r"\left\{1+z\right\}^2", x**2), (r"$1\,+\,z$", x), (r"\[1+z\]", x),
    (r"\operatorname{arsinh}(z)", np.arcsinh(Z)), (r"\mathrm{tanh}(z)", np.tanh(Z)),
    (r"(1+z)^\frac{1}{2}", x**0.5), (r"10^{-3}z", Z / 1000),
])
def test_notation(latex, expected):
    np.testing.assert_allclose(value(latex, []), expected, rtol=1e-12, atol=1e-15)


@pytest.mark.parametrize("latex, param, name", [
    (r"z\Omega_{m0}", r"\Omega_{m0}", "Omega_m0"),
    (r"z\Omega_{\mathrm{m}0}", r"\Omega_{m0}", "Omega_m0"),
    (r"z\Omega_{\rm m0}", r"\Omega_{m0}", "Omega_m0"),
    (r"z\Omega_{m,0}", r"\Omega_{m_0}", "Omega_m_0"),
    (r"z\Omega_\mathrm{m}", r"\Omega_m", "Omega_m"),
    ("zΩ_m", r"\Omega_{m}", "Omega_m"),
    (r"z\Omega_m", "Omega_m", "Omega_m"),
    (r"z\lambda", r"\lambda", "lambda_"),
    (r"z\mathrm{Om}", r"\mathrm{Om}", "Om"),
    ("z e", "e", "e"),
])
def test_parameter_names(latex, param, name):
    f = parse_hubble(latex, [param])
    assert list(f.params) == [name]
    np.testing.assert_allclose(f(Z, {name: 0.3}), 0.3 * Z)


# --- функция Ламберта ---------------------------------------------------------------------
def test_lambert_definition():
    a = np.concatenate([BRANCH_POINT + np.logspace(-10, -1, 50), np.logspace(-8, 6, 50)])
    np.testing.assert_allclose(w0(a) * np.exp(w0(a)), a, rtol=1e-12)
    b = -np.logspace(-100, np.log10(0.3678), 100)
    np.testing.assert_allclose(wm1(b) * np.exp(wm1(b)), b, rtol=1e-11)
    assert np.all(w0(a) >= -1) and np.all(wm1(b) <= -1)


def test_lambert_domain():
    assert w0(BRANCH_POINT) == wm1(BRANCH_POINT) == -1
    assert w0(0) == 0
    assert np.isnan(w0(-0.4)) and np.isnan(wm1(-0.4)) and np.isnan(wm1(0)) and np.isnan(wm1(0.1))


@pytest.mark.parametrize("latex, function", [
    (r"\mathrm{W}(z)", w0), (r"\operatorname{W}(z)", w0), (r"\mathrm{W}_0(z)", w0), ("W_0(z)", w0),
    (r"W_{0}\left(z\right)", w0), (r"\operatorname{LambertW}(z)", w0),
    (r"W_{-1}(-0.1/(1+z))", lambda z: wm1(-0.1 / (1 + z))),
    (r"\mathrm{W}_{-1}\left(-\frac{0.1}{1+z}\right)", lambda z: wm1(-0.1 / (1 + z))),
    (r"\mathrm{W}^2(z)", lambda z: w0(z)**2), (r"W_0^2(z)", lambda z: w0(z)**2),
])
def test_lambert_notation(latex, function):
    np.testing.assert_allclose(value(latex, []), function(Z), rtol=1e-13)
    assert parse_hubble(latex, []).notes()


def test_lambert_and_parameter_w():
    np.testing.assert_allclose(value(r"W \cdot \mathrm{W}(z)", ["W"]), 0.5 * w0(Z))
    np.testing.assert_allclose(value("W(1+z)", ["W"]), 0.5 * x)
    np.testing.assert_allclose(value("W_0(1+z)", ["W_0"]), 0.5 * x)          # параметр важнее
    np.testing.assert_allclose(value(r"W_0 \mathrm{W}_0(z)", ["W_0"]), 0.5 * w0(Z))
    np.testing.assert_allclose(value("W_0 + W_{-1}(-0.1/(1+z))", ["W_0"]), 0.5 + wm1(-0.1 / x))
    assert not parse_hubble("W_0(1+z)", ["W_0"]).notes()


def test_lambert_fq_model():
    """Экспоненциальная f(Q): (E^2 - 2λ) exp(λ/E^2) = Ω_m (1+z)^3, λ = 1/2 + W_0(-Ω_m / (2 sqrt(e)))."""
    lam = parse_hubble(r"\frac{1}{2}+\mathrm{W}_0\left(-\frac{\Omega_m}{2\sqrt{e}}\right) + 0 \cdot z",
                       [OM])(0.0, {"Omega_m": 0.3})
    assert (1 - 2 * lam) * np.exp(lam) == pytest.approx(0.3, rel=1e-12)


def test_lambert_closed_form():
    """y + ln y = 1 + z  <=>  y = W_0(exp(1+z))."""
    y = value(r"\mathrm{W}\left(e^{1+z}\right)", [])
    np.testing.assert_allclose(y + np.log(y), x, rtol=1e-12)


# --- производные (нужны для q и j) -------------------------------------------------------
@pytest.mark.parametrize("latex, params", [
    (MODELS["CPL"][0], MODELS["CPL"][1]),
    (r"H_0(1+\mathrm{W}(\alpha z))", [H, r"\alpha"]),
    (r"H_0(3 + W_{-1}(-0.1/(1+z)))", [H]),
])
def test_derivatives(latex, params):
    f = parse_hubble(latex, params)
    v = {n: V[n] for n in f.params}
    for order in (1, 2, 3):
        integral = quad(lambda t: f.function(order)(t, v), 0, 2, epsabs=1e-10)[0]
        lower = f.function(order - 1)
        assert integral == pytest.approx(lower(2.0, v) - lower(0.0, v), rel=1e-8)


def test_lambert_derivative_at_zero():
    f = parse_hubble(r"1+\mathrm{W}(z)", [])
    assert f.function(1)(0.0, {}) == 1.0
    assert f.function(2)(0.0, {}) == pytest.approx(-2)


# --- ошибки --------------------------------------------------------------------------------
@pytest.mark.parametrize("latex, code", [
    ("", "empty"), ("H(z)=", "empty"), ("1+", "truncated"), ("(1+z", "unclosed"), ("(1+z]", "unclosed"),
    ("1+z)", "unexpected"), (r"\frac{z}", "truncated"), ("z^", "power_braces"), ("()", "unexpected"),
    ("1/2z", "slash"), ("1/2(1+z)", "slash"), ("z/2/3", "slash_twice"), ("z2", "number_right"),
    ("z 0.3 5", "number_right"), (r"\frac123z", "number_right"), ("z^12", "power_digits"),
    ("z^2^3", "power_twice"), ("z^-1", "power_braces"), ("(1+z)^0", "power_zero"),
    (r"\ln(1+z)^2", "func_power"), (r"\mathrm{W}(z)^2", "func_power"), (r"\sin^{-1}(z)", "func_inverse"),
    (r"\ln 2z", "func_bare"), (r"\ln z/2", "func_bare"), (r"\ln", "func_arg"), (r"\log(z)", "log_base"),
    ("0,3z", "decimal_comma"), ("0{,}3z", "decimal_comma"), ("1e-3z", "sci"), ("2*-z", "sign"), ("--z", "sign"),
    ("Н_0z", "cyrillic"), ("z;", "bad_char"), (r"\int z", "unknown_command"), (r"\left.z", "delimiter"),
    ("E(z)=z", "lhs"), ("z=z=z", "lhs"), ("W(z)", "lambert_plain"), (r"W_{-2}(z)", "lambert_branch"),
    (r"\mathrm{W}_1(z)", "lambert_branch"), (r"\mathrm{W} z", "func_arg"), ("a z", "unknown_symbol"),
    ("ln(1+z)", "forgot_backslash"), ("Omega_m z", "forgot_backslash"), ("z_{", "index"),
    ("H_12 z", "index_digits"), ("70", "no_z"),
    ("z/0", "div_zero"), (r"\frac{z}{1-1}", "div_zero"), (r"\frac{1}{z-z}", "div_zero"),
    (r"z\sqrt{-1}", "dom_pow"), (r"z\ln(0)", "dom_log"), (r"z\mathrm{W}(-1)", "dom_w0"),
    ("z W_{-1}(1)", "dom_wm1"), (r"z\arcsin(2)", "dom_arc"), ("10^{999}z", "overflow"),
    ("(" * 100 + "z" + ")" * 100, "too_deep"), ("z+" * 1500 + "z", "too_long"),
])
def test_errors(latex, code):
    with pytest.raises(FormulaError) as e:
        parse_hubble(latex, [])
    assert e.value.code == code


@pytest.mark.parametrize("latex, params, code", [
    ("H_0 z", [H, OM], "param_unused"), ("H_0 z", [H, "H_{0}"], "param_twice"),
    ("z", ["z"], "param_reserved"), ("z", [r"\pi"], "param_reserved"),
    ("z", [r"\mathrm{W}"], "param_reserved"), ("z", ["W_{-1}"], "param_reserved"),
    ("z", ["Om"], "param_name"), ("z", [""], "param_name"), ("z", ["2"], "param_name"),
    ("z", ["H_0^2"], "param_name"), ("w(z)+1", ["w"], "like_function"),
])
def test_parameter_errors(latex, params, code):
    with pytest.raises(FormulaError) as e:
        parse_hubble(latex, params)
    assert e.value.code == code


def test_error_points_to_place():
    with pytest.raises(FormulaError) as e:
        parse_hubble(r"H_0 + \foo z", [H])
    assert e.value.pos == 6
    assert "не поддерживается" in str(e.value) and "not supported" in e.value.localize("en")


@pytest.mark.parametrize("code", MESSAGES)
def test_messages_are_complete(code):
    ru, en = MESSAGES[code]
    assert ru.format("А", "Б") and en.format("A", "B")
    assert ("{0}" in ru) == ("{0}" in en)


# --- показ прочитанной формулы -------------------------------------------------------------
@pytest.mark.parametrize("latex, params", [(m[0], m[1]) for m in MODELS.values()] + [
    (r"-(z-(1-z))^2 - (-z)", []), (r"\frac{\ln^2(1+z)}{\sqrt[3]{z+1}}\cdot|z-2|^3", []),
    (r"(z^2)^3 + 2^{z^2} + (-1)\cdot(-z)", []), (r"W_0^2(z)\log_{10}(2+z)", []),
    (r"\frac{(\frac{z}{2})^2}{3}(2(z+1))", []),
])
def test_readback_means_the_same(latex, params):
    """Показанная формула, прочитанная заново, даёт те же числа и ту же запись."""
    first = parse_hubble(latex, params)
    second = parse_hubble(first.readback, params)
    v = {n: V[n] for n in first.params}
    np.testing.assert_allclose(second(Z, v), first(Z, v), rtol=1e-13)
    assert second.readback == first.readback


def test_readback_shows_multiplication():
    assert parse_hubble("H_0(1+z)", [H]).readback == r"H_0 \cdot \left(1 + z\right)"


# --- проверка при заданных параметрах ----------------------------------------------------------
def test_check():
    f = parse_hubble(r"H_0\sqrt{1-\alpha z}", [H, r"\alpha"])
    assert f.check(Z, {"H_0": 70, "alpha": 0.1}) == []
    (issue,) = f.check(Z, {"H_0": 70, "alpha": 0.35})
    assert (issue.code, issue.z) == ("dom_pow", 3.0)
    assert np.isnan(f(3.0, {"H_0": 70, "alpha": 0.35}))
    assert "z = 3" in issue.message()


def test_check_lambert_and_sign():
    f = parse_hubble(r"H_0(1+\mathrm{W}(-\alpha z))", [H, r"\alpha"])
    assert f.check(Z, {"H_0": 70, "alpha": 0.4})[0].code == "dom_w0"
    assert f.check(0.0, {"H_0": -70, "alpha": 0.4})[0].code == "not_positive"


def test_values_and_shapes():
    f = parse_hubble("H_0 + z - z", [H])
    assert f(Z, {"H_0": 70}).shape == Z.shape                  # z сократилась, но форма сохранилась
    assert isinstance(f(0.5, {"H_0": 70}), float)
    with pytest.raises(FormulaError) as e:
        f(Z, {})
    assert e.value.code == "values"


def test_huge_powers_do_not_hang():
    assert value(r"z + 0.1^{10^9}", [], 1.0) == 1.0
    assert value(r"z \cdot 1.0000001^{10^7}", [], 1.0) == pytest.approx(np.e, rel=1e-6)


def test_negative_base_is_nan_not_complex():
    f = parse_hubble(r"1 + z + \alpha^{\beta}", [r"\alpha", r"\beta"])
    assert np.isnan(f(0.0, {"alpha": -2, "beta": 0.5}))


def test_internal_check_catches_bugs(monkeypatch):
    """Если испортить одну функцию, сравнение двух вычислений обязано это заметить."""
    from dataclasses import replace

    from hubbletester.formula import nodes
    monkeypatch.setitem(nodes.FUNCTIONS, "sin", replace(nodes.FUNCTIONS["sin"], numpy=np.cos))
    with pytest.raises(FormulaError) as e:
        parse_hubble(r"\sin(z)", [])
    assert e.value.code == "mismatch"

"""Короткий текстовый итог: переход к ускорению, q, j, ω_eff сегодня и сравнение с ΛCDM."""
from .criteria import differences
from .kinematics import kinematics
from .text import plain_number


def overview(fits, reference=None):
    """fits и reference: {подпись: результат run_cobaya}, как в make_report."""
    lines = []
    for label, fit in fits.items():
        item = kinematics(fit)
        lines += [label, f"  переход к ускорению (q = 0): z = {plain_number(item.transition())}",
                  f"  сегодня: q = {plain_number(item.now('q'))}, j = {plain_number(item.now('j'))}, "
                  f"ω_eff = {plain_number(item.now('w'))}"]
        if label in (reference or {}):
            lines += [f"  {d.name}, модель минус ΛCDM: {d.value:.2f}, {d.verdict()}"
                      for d in differences(fit, reference[label])]
    return "\n".join(lines)

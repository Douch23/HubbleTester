"""Короткий текстовый итог: переход к ускорению, q, j, ω_eff сегодня и сравнение с ΛCDM."""
from ..texts import say
from .criteria import differences
from .kinematics import kinematics
from .text import plain_number


def overview(fits, reference=None):
    """fits и reference: {подпись: результат run_cobaya}, как в make_report."""
    lines = []
    for label, fit in fits.items():
        item = kinematics(fit)
        lines += [label, "  " + say("summary.transition", value=plain_number(item.transition())),
                  "  " + say("summary.today", deceleration=plain_number(item.now("q")),
                             jerk=plain_number(item.now("j")), state=plain_number(item.now("w")))]
        if label in (reference or {}):
            lines += ["  " + say("summary.difference", name=d.name, value=f"{d.value:.2f}", verdict=d.verdict())
                      for d in differences(fit, reference[label])]
    return "\n".join(lines)

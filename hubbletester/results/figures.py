"""Рисунки отчета: каждый отдельным файлом в высоком разрешении и с подписью, готовой для статьи.

В папке figures лежат PNG (600 точек на дюйм) и PDF (векторный, не теряет качества при увеличении). Подписи ко всем
рисункам лежат рядом с отчетом: captions.txt для Word и других редакторов, captions.tex для LaTeX.
"""
import io
import re
from dataclasses import dataclass

import matplotlib.pyplot as plt
from PIL import Image

from ..data import chronometers_33
from ..sampling.cobaya_run import DATASETS
from ..texts import get_language, latex, plain, say
from . import plots

DPI = 600
BABEL = {"RU": "russian", "EN": "english"}      # для казахского в LaTeX хватает шрифтов T2A


@dataclass(frozen=True)
class Picture:
    """section: раздел отчета, name: имя файла, preview: PNG для отчета, caption: подпись, формулы в ней в $...$."""
    section: str
    name: str
    preview: io.BytesIO
    caption: str
    number: int


def data_names(fits):
    """Наборы данных словами и с авторами. Если подпись расчета не говорит, какие в нем данные, это поясняется."""
    used = {name for fit in fits.values() for name in fit.chi2_parts}
    words = [say(f"caption.data_{name}") for name in DATASETS if name in used]
    if len(fits) > 1:
        words += [f"{label}: {'+'.join(fit.chi2_parts)}" for label, fit in fits.items()
                  if set(label.split("+")) != set(fit.chi2_parts)]
    return "; ".join(words)


class Gallery:
    """Сохраняет рисунки в папку figures. ending: предложение в конце каждой подписи."""

    def __init__(self, folder, ending):
        self.folder, self.ending, self.pictures = folder, ending, []
        (folder / "figures").mkdir()

    def add(self, section, name, figure, *caption):
        name = safe_name(name)
        for kind in ("png", "pdf"):
            figure.savefig(self.folder / "figures" / f"{name}.{kind}", bbox_inches="tight", dpi=DPI)
        plt.close(figure)
        preview = io.BytesIO()
        with Image.open(self.folder / "figures" / f"{name}.png") as image:
            image.convert("RGB").resize((image.width // 2, image.height // 2), Image.LANCZOS).save(preview, format="png")
        self.pictures.append(Picture(section, name, preview, " ".join(filter(None, (*caption, self.ending))),
                                     len(self.pictures) + 1))

    def finish(self):
        _save_captions(self.pictures, self.folder)
        return self.pictures


def safe_name(name):
    """Имя файла или папки: название модели и подпись расчета могут содержать пробелы и другие знаки."""
    return re.sub(r"[^\w+-]+", "_", name).strip("_")


def save_figures(fits, reference, curves, folder):
    """Рисует все графики, сохраняет их и подписи к ним. Возвращает список Picture в порядке отчета."""
    name = next(iter(fits.values())).formula.name
    gallery = Gallery(folder, name and say("caption.model", model=name))
    add = gallery.add
    everything = say("caption.data", data=data_names(fits))
    for name in plots.QUANTITIES:
        found = name == "q" and any(item.transition() for item in curves.values())
        add("kinematics", {"w": "w_eff"}.get(name, name), plots.plot_kinematics(name, curves),
            say(f"caption.{name}"), found and say("caption.transition"), everything)

    palette = plots.colors(fits)
    for label, fit in fits.items():
        add("triangle", f"triangle_{label}", plots.plot_triangle(fit, label, palette[label]),
            say("caption.triangle"), say("caption.data", data=data_names({label: fit})))
    if len(fits) > 1:
        add("triangle", "triangle_all", plots.plot_triangles(fits), say("caption.triangle_all"), everything)

    for label, fit in fits.items():
        lcdm, data = reference.get(label), say("caption.fit_data", data=data_names({label: fit}))
        dashed = lcdm and say("caption.lcdm")
        if "CC" in fit.chi2_parts:
            points = chronometers_33()
            add("data", f"hubble_{label}", plots.plot_hubble(fit, points, reference=lcdm),
                say("caption.hubble", count=len(points)), dashed, data)
        if "SN" in fit.chi2_parts:
            hidden = int(fit.likelihoods["SN"].is_calibrator.sum())
            add("data", f"supernovae_{label}", plots.plot_supernovae(fit, lcdm),
                say("caption.supernovae", count=len(fit.likelihoods["SN"].mag) - hidden, hidden=hidden), dashed, data)
        if "BAO" in fit.chi2_parts:
            add("data", f"bao_{label}", plots.plot_bao(fit, lcdm), say("caption.bao"), dashed, data)
    return gallery.finish()


def _save_captions(pictures, folder):
    text = [f"{picture.name}.png\n{say('caption.figure', number=picture.number)} {plain(picture.caption)}\n"
            for picture in pictures]
    (folder / "captions.txt").write_text("\n".join(text), encoding="utf-8")

    head = [f"% {say('caption.tex_help')}", r"% \usepackage{graphicx}", r"% \usepackage[T2A]{fontenc}",
            r"% \usepackage[utf8]{inputenc}"]
    if get_language() in BABEL:
        head.append(rf"% \usepackage[{BABEL[get_language()]}]{{babel}}")
    blocks = [f"""\\begin{{figure}}
  \\centering
  \\includegraphics[width=\\linewidth]{{figures/{picture.name}.pdf}}
  \\caption{{{latex(picture.caption)}}}
  \\label{{fig:{picture.name}}}
\\end{{figure}}
""" for picture in pictures]
    (folder / "captions.tex").write_text("\n".join([*head, "", *blocks]), encoding="utf-8")

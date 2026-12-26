"""PDF-отчёт и отдельные графики в PNG.

    folder = make_report(fits, "reports", reference)

fits и reference это словари {подпись: результат run_cobaya}: модель пользователя и ΛCDM на тех же данных. Каждый
отчёт ложится в новую папку с датой и временем, поэтому старые не затираются.
"""
from datetime import datetime
from html import escape
from importlib.metadata import version
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib import get_data_path
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..data import chronometers_33
from . import plots, references
from .criteria import criteria, differences
from .kinematics import Z_MAX
from .text import latex_name, markup_name, plain_number

WIDTH = A4[0] - 4 * cm
LOGO = Path(__file__).resolve().parents[2] / "assets" / "h0-icon.ico"
AUTHORS = "Даурен Рахатов: автор идеи и работа над реализацией, совместно с Claude (Anthropic)."
LINE = colors.HexColor("#BBBBBB")


def make_report(fits, folder="reports", reference=None):
    """Сохраняет report.pdf и все графики в PNG. Возвращает папку, в которую они легли."""
    if not fits:
        raise ValueError("Нет ни одного готового расчёта.")
    reference = {label: fit for label, fit in (reference or {}).items() if label in fits}
    curves = plots.all_kinematics(fits)
    folder = Path(folder).expanduser().resolve() / f"{datetime.now():%Y-%m-%d_%H-%M-%S}"
    folder.mkdir(parents=True)
    pictures = _draw(fits, reference, curves, folder)
    _Pdf(fits, reference, curves, pictures).save(folder / "report.pdf")
    return folder


def _draw(fits, reference, curves, folder):
    """Рисует и сохраняет графики. Возвращает [(раздел, файл, подпись)] в порядке отчёта."""
    out = []

    def add(section, name, figure, caption):
        path = folder / f"{name}.png"
        figure.savefig(path, bbox_inches="tight", dpi=300)
        plt.close(figure)
        out.append((section, path, caption))

    palette = plots.colors(fits)
    for label, fit in fits.items():
        add("triangle", f"triangle_{label}", plots.plot_triangle(fit, label, palette[label]),
            f"{label}: области 68% и 95%. Над графиками медиана и интервал 68%.")
    if len(fits) > 1:
        add("triangle", "triangle_all", plots.plot_triangles(fits),
            "Все расчёты вместе, параметры формулы: области 68% и 95%.")
    for label, fit in fits.items():
        lcdm = reference.get(label)
        if "CC" in fit.chi2_parts:
            add("data", f"hubble_{label}", plots.plot_hubble(fit, chronometers_33(), reference=lcdm),
                f"{label}: H(z) и космические хронометры.")
        if "SN" in fit.chi2_parts:
            add("data", f"supernovae_{label}", plots.plot_supernovae(fit, lcdm),
                f"{label}: модуль расстояния μ(z) сверхновых Pantheon+ и отклонения от модели. 77 сверхновых в "
                "галактиках с цефеидами не показаны: они задают M_B и от H(z) не зависят. Чёрные точки: среднее "
                "по группам, ошибки в них между собой коррелируют.")
        if "BAO" in fit.chi2_parts:
            add("data", f"bao_{label}", plots.plot_bao(fit, lcdm),
                f"{label}: расстояния BAO из DESI DR2 и отклонения от модели.")
    for name, (_, words) in plots.QUANTITIES.items():
        caption = f"{words[0].upper()}{words[1:]}: медиана и полоса 68%."
        if name == "q":
            caption += " Точки отмечают переход к ускоренному расширению, q(z) = 0; внизу он же с ошибками ±1σ."
        add("kinematics", {"w": "w_eff"}.get(name, name), plots.plot_kinematics(name, curves), caption)
    return out


def _formula_picture(formula, folder):
    """Формула картинкой; None, если matplotlib не умеет её рисовать."""
    path = folder / "formula.png"
    figure = plt.figure(figsize=(0.1, 0.1))
    try:
        latex = formula.readback.replace(r"\operatorname", r"\mathrm")
        figure.text(0, 0, f"$H(z) = {latex}$", fontsize=13)
        figure.savefig(path, dpi=300, bbox_inches="tight", pad_inches=0.03)
    except ValueError:
        return None
    finally:
        plt.close(figure)
    return path


class _Pdf:
    def __init__(self, fits, reference, curves, pictures):
        self.fits, self.reference, self.curves, self.pictures = fits, reference, curves, pictures
        self.first = next(iter(fits.values()))
        self.story = []
        fonts = Path(get_data_path()) / "fonts" / "ttf"         # DejaVu из matplotlib: есть кириллица и греческие
        for name, file in (("DejaVu", "DejaVuSans"), ("DejaVu-Bold", "DejaVuSans-Bold"),
                           ("DejaVu-Italic", "DejaVuSans-Oblique"), ("DejaVu-BoldItalic", "DejaVuSans-BoldOblique")):
            pdfmetrics.registerFont(TTFont(name, fonts / f"{file}.ttf"))
        pdfmetrics.registerFontFamily("DejaVu", "DejaVu", "DejaVu-Bold", "DejaVu-Italic", "DejaVu-BoldItalic")
        base = ParagraphStyle("base", fontName="DejaVu", fontSize=9, leading=13, spaceAfter=5)
        self.styles = {
            "text": base,
            "title": ParagraphStyle("title", base, fontName="DejaVu-Bold", fontSize=17, leading=22, spaceAfter=2),
            "head": ParagraphStyle("head", base, fontName="DejaVu-Bold", fontSize=12.5, leading=17, spaceBefore=12,
                                   spaceAfter=6, keepWithNext=1),
            "subhead": ParagraphStyle("subhead", base, fontName="DejaVu-Bold", fontSize=9.5, spaceBefore=6,
                                      keepWithNext=1),
            "item": ParagraphStyle("item", base, leftIndent=12, bulletIndent=2, spaceAfter=3),
            "cell": ParagraphStyle("cell", base, fontSize=7.8, leading=10.5, spaceAfter=0),
            "caption": ParagraphStyle("caption", base, fontSize=8, leading=10.5, alignment=TA_CENTER, spaceAfter=8),
        }

    # --- кирпичики ---
    def text(self, markup, style="text", **options):
        self.story.append(Paragraph(markup, self.styles[style], **options))

    def item(self, markup):
        self.text(markup, "item", bulletText="•")

    def table(self, rows, widths=None):
        cells = [[Paragraph(f"<b>{cell}</b>" if i == 0 else cell, self.styles["cell"]) for cell in row]
                 for i, row in enumerate(rows)]
        total = sum(widths) if widths else len(rows[0])
        table = Table(cells, [WIDTH * w / total for w in widths or [1] * len(rows[0])], repeatRows=1)
        table.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.black),
                                   ("LINEBELOW", (0, 1), (-1, -1), 0.3, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                   ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3)]))
        self.story += [table, Spacer(1, 8)]

    def images(self, section, head=None):
        title = [Paragraph(head, self.styles["head"])] if head else []      # заголовок не отрывается от графика
        for kind, path, caption in self.pictures:
            if kind == section:
                self.story.append(KeepTogether([*title, self.image(path),
                                                Paragraph(escape(caption), self.styles["caption"])]))
                title = []

    @staticmethod
    def image(path, dpi=300):
        """На страницу помещаются два графика; большой треугольный занимает её почти целиком."""
        picture = Image(str(path))
        height = 18 * cm if picture.imageHeight * 72 / dpi > 16 * cm else 10.8 * cm
        scale = min(72 / dpi, WIDTH / picture.imageWidth, height / picture.imageHeight)
        picture.drawWidth, picture.drawHeight = picture.imageWidth * scale, picture.imageHeight * scale
        return picture

    # --- содержание ---
    def save(self, path):
        formula = _formula_picture(self.first.formula, path.parent)
        self.header(formula)
        self.parameters()
        self.expansion()
        self.comparison()
        self.images("triangle", "Треугольные графики")
        self.images("data", "Соответствие данным")
        self.settings()
        self.sources()
        self.text("О программе", "head")
        self.text(AUTHORS)
        document = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                                     topMargin=1.8 * cm, bottomMargin=1.8 * cm, title="Отчёт HubbleTester",
                                     author="HubbleTester")
        document.build(self.story, onFirstPage=self.footer, onLaterPages=self.footer)
        if formula:
            formula.unlink()

    @staticmethod
    def footer(canvas, document):
        canvas.setFont("DejaVu", 7.5)
        canvas.setFillGray(0.4)
        canvas.drawCentredString(A4[0] / 2, 1 * cm, f"HubbleTester, стр. {document.page}")

    def header(self, formula):
        size = 1.5 * cm
        title = [Paragraph("Отчёт HubbleTester", self.styles["title"]),
                 Paragraph(f"{datetime.now():%d.%m.%Y %H:%M}", self.styles["text"])]
        self.story += [Table([[Image(str(LOGO), size, size), title]], [size + 0.4 * cm, WIDTH - size - 0.4 * cm],
                             style=[("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 6)]),
                       Spacer(1, 6)]
        self.text("Модель:")
        if formula:
            self.story += [self.image(formula), Spacer(1, 8)]
        else:
            self.text(escape(self.first.formula.source))
        warnings = [(label, warning) for label, fit in self.fits.items() for warning in fit.warnings()]
        if warnings:
            self.text("Обратите внимание", "subhead")
            for label, warning in warnings:
                self.item(f"{escape(label)}: {escape(warning)}")

    def parameters(self):
        self.text("Параметры", "head")
        names = list(dict.fromkeys(name for fit in self.fits.values() for name in fit.names))
        latex = {name: latex_name(fit, name) for fit in self.fits.values() for name in fit.names}
        labels = list(self.fits)
        rows = [["Параметр", *map(escape, labels)]]
        for name in names:
            rows.append([markup_name(latex[name]), *(plain_number(fit.interval(name)) if name in fit.names else ""
                                                     for fit in self.fits.values())])
        if any("rdrag" in fit.names for fit in self.fits.values()):
            rows.append(["H(0)·r<sub>d</sub>, км/с", *(plain_number(fit.hubble_rdrag()) if "rdrag" in fit.names else ""
                                                       for fit in self.fits.values())])
        self.table(rows, [1.1, *[1.3] * len(labels)])
        self.text("Медиана и интервал 68% (±1σ).")
        if "BAO" in self.fits and "rdrag" in self.fits["BAO"].names and len(self.fits["BAO"].chi2_parts) == 1:
            self.text("Одни BAO измеряют только произведение H(0)·r<sub>d</sub>. Отдельные значения H<sub>0</sub> и "
                      "r<sub>d</sub> в столбце BAO отражают приоры, а не данные.")

    def expansion(self):
        self.text("Расширение Вселенной", "head")
        rows = [["Данные", "Переход, z<sub>t</sub>", "q(0)", "j(0)", "ω<sub>eff</sub>(0)"]]
        rows += [[escape(label), plain_number(item.transition()), *(plain_number(item.now(name)) for name in "qjw")]
                 for label, item in self.curves.items()]
        self.table(rows, [1.1, 1.3, 1.4, 1.2, 1.4])
        self.text("z<sub>t</sub> это красное смещение, при котором q(z<sub>t</sub>) = 0: раньше Вселенная "
                  "расширялась с замедлением, позже с ускорением. Медиана и интервал 68% (±1σ).")
        for label, item in self.curves.items():
            if item.transition_share < 0.99:
                self.item(f"{escape(label)}: на 0 &lt; z &lt; {Z_MAX:g} переход есть только у "
                          f"{100 * item.transition_share:.0f}% точек цепочки" +
                          (", z<sub>t</sub> посчитан по ним." if item.transition() else "."))
        self.text("Определения: q = −1 + (1+z)H′/H; j = 1 − 2(1+z)H′/H + (1+z)²(H′² + H·H″)/H²; "
                  "ω<sub>eff</sub> = (2q − 1)/3. ω<sub>eff</sub> описывает всё содержимое плоской Вселенной вместе, "
                  "а не одну тёмную энергию. В ΛCDM без излучения j = 1 всегда.")
        self.images("kinematics")

    def comparison(self):
        self.text("Информационные критерии", "head")
        rows = [["Данные", "Модель", "χ²<sub>min</sub>", "χ²/(N−k)", "k", "N", "AIC", "BIC", "DIC", "LogZ"]]
        for label, fit in self.fits.items():
            for name, item in (("модель", fit), ("ΛCDM", self.reference.get(label))):
                if item:
                    c = criteria(item)
                    log_z = "" if c.log_z is None else f"{_minus(c.log_z)} ± {c.log_z_error:.2f}"
                    rows.append([escape(label), name, *(f"{x:.2f}" for x in (c.chi2, c.chi2_per_dof)), str(c.k),
                                 str(c.n), *(f"{x:.2f}" for x in (c.aic, c.bic, c.dic)), log_z])
        self.table(rows, [1.7, 1.25, 1.2, 1.15, 0.45, 0.8, 1.2, 1.2, 1.2, 1.9])
        if self.reference:
            self.text("Сравнение с ΛCDM", "subhead")
            rows = [["Данные", "Критерий", "Модель минус ΛCDM", "Что это значит"]]
            for label, lcdm in self.reference.items():
                for item in differences(self.fits[label], lcdm):
                    error = f" ± {item.error:.2f}" if item.error is not None else ""
                    rows.append([escape(label), item.name, _minus(item.value) + error, item.verdict()])
            self.table(rows, [1.2, 0.9, 1.3, 2.8])
            self.text("Чем меньше AIC, BIC и DIC, тем лучше; у LogZ наоборот. Границы для AIC, BIC и DIC: разность до "
                      "2 несущественна, до 6 умеренная, до 10 сильная, дальше очень сильная. Эта шкала предложена для "
                      "BIC (Kass, Raftery, 1995), к AIC и DIC она применена по обычаю. Границы для LogZ: 1, 2.5 и 5 "
                      "(Trotta, 2008).")
            self.item("Преимущество по критерию не доказывает, что модель верна: он сравнивает только эти две модели.")
            if any(fit.log_z is not None for fit in self.reference.values()):
                self.item("LogZ зависит от ширины приоров. Общие параметры у обеих моделей имеют одинаковые приоры.")
        self.text("k это число всех параметров вместе с M<sub>B</sub> и r<sub>d</sub>, N это число точек. "
                  "AIC = χ²<sub>min</sub> + 2k; BIC = χ²<sub>min</sub> + k ln N; DIC = χ²<sub>min</sub> + "
                  "2(⟨χ²⟩ − χ²<sub>min</sub>), то есть точечной оценкой в DIC служит лучшая точка.")

    def settings(self):
        self.text("Настройки расчёта", "head")
        settings = self.first.settings
        rows = [["Настройка", "Значение"], ["Формула", escape(self.first.formula.source)]]
        for title, fits in (("Приор", self.fits), ("Приор ΛCDM", self.reference)):
            priors = {name: (latex_name(fit, name), low, high) for fit in fits.values()
                      for name, (low, high) in fit.priors.items()}
            rows += [[f"{title}, {markup_name(latex)}", f"плоский, от {_minus(low, 'g')} до {_minus(high, 'g')}"]
                     for latex, low, high in priors.values()]
        accuracy = (f"R−1 &lt; {settings.precision:g}" if settings.sampler == "mcmc"
                    else f"{settings.live} живых точек на параметр")
        rows += [["Сэмплер", f"Cobaya {version('cobaya')}, {settings.sampler}, {accuracy}"],
                 ["Seed", str(settings.seed)],
                 ["Процессов", ", ".join(sorted({str(fit.processes) for fit in self.fits.values()}))],
                 ["Папки расчётов", "<br/>".join(escape(str(fit.folder)) for fit in self.fits.values())]]
        self.table(rows, [1, 3])

    def sources(self):
        self.text("Чьим трудом это получено", "head")
        self.text("Публикуя результат, сошлитесь на авторов данных и программ, которые здесь использованы.")
        datasets = {name for fit in self.fits.values() for name in fit.chi2_parts}
        for title, blocks in references.used(datasets, self.first.settings.sampler):
            self.text(escape(title), "subhead")
            for kind, content, _ in blocks:
                if kind == "table":
                    self.table(content, [1, 3] if len(content[0]) == 2 else [1.3, 1, 3])
                else:
                    self.text(content, kind, **({"bulletText": "•"} if kind == "item" else {}))


def _minus(value, form=".2f"):
    return f"{value:{form}}".replace("-", "−")

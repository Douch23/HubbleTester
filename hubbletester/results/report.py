"""Отчет: PDF, каждый график отдельным файлом и подписи к ним.

    folder = make_report(fits, "reports", reference, language="KZ")

fits и reference это словари {подпись: результат run_cobaya}: модель пользователя и ΛCDM на тех же данных. Каждый
отчет ложится в новую папку с датой и временем, поэтому старые не затираются. Все тексты берутся из папки texts.
"""
import io
import itertools
from datetime import datetime
from html import escape
from importlib.metadata import version
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib import get_data_path
from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..texts import get_language, markup, say, using
from . import plots, references
from .criteria import criteria, differences
from .figures import save_figures
from .kinematics import Z_MAX
from .text import latex_name, plain_number

WIDTH = A4[0] - 4 * cm
LOGO = Path(__file__).resolve().parents[2] / "assets" / "h0-icon.ico"
PDF_LANGUAGE = {"RU": "ru", "KZ": "kk", "EN": "en"}      # в PDF нужны коды языков по ISO 639, их читают экранные дикторы
LINE = colors.HexColor("#BBBBBB")


def make_report(fits, folder="reports", reference=None, language=None):
    """Сохраняет отчет, графики и подписи. Возвращает папку, в которую они легли.

    language    "RU", "KZ" или "EN"; None: язык, выбранный в set_language
    """
    with using(language):
        if not fits:
            raise ValueError(say("notebook.no_fits"))
        reference = {label: fit for label, fit in (reference or {}).items() if label in fits}
        curves = plots.all_kinematics(fits)
        folder = _new_folder(Path(folder).expanduser().resolve())
        pictures = save_figures(fits, reference, curves, folder)
        _Pdf(fits, reference, curves, pictures).save(folder / "report.pdf")
    return folder


def _new_folder(parent):
    """Папка с датой и временем; если два отчета сделаны в одну секунду, ко второму добавляется номер."""
    name = f"{datetime.now():%Y-%m-%d_%H-%M-%S}"
    for number in itertools.count(1):
        folder = parent / (name if number == 1 else f"{name}_{number}")
        try:
            folder.mkdir(parents=True)
            return folder
        except FileExistsError:
            pass


def _formula_picture(formula):
    """Формула картинкой; None, если matplotlib не умеет ее рисовать."""
    picture = io.BytesIO()
    figure = plt.figure(figsize=(0.1, 0.1))
    try:
        latex = formula.readback.replace(r"\operatorname", r"\mathrm")
        figure.text(0, 0, f"$H(z) = {latex}$", fontsize=13)
        figure.savefig(picture, format="png", dpi=300, bbox_inches="tight", pad_inches=0.03)
    except ValueError:
        return None
    finally:
        plt.close(figure)
    return picture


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
            "caption": ParagraphStyle("caption", base, fontSize=8, leading=10.5, alignment=TA_JUSTIFY, spaceBefore=3,
                                      spaceAfter=10),
        }

    # --- кирпичики ---
    def add(self, rich, style="text", **options):
        """rich: разметка reportlab."""
        self.story.append(Paragraph(rich, self.styles[style], **options))

    def text(self, name, /, style="text", **values):
        """name: имя текста в texts/report.txt."""
        self.add(rich(name, **values), style, **({"bulletText": "•"} if style == "item" else {}))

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
        title = [Paragraph(rich(head), self.styles["head"])] if head else []      # заголовок не отрывается от графика
        for picture in self.pictures:
            if picture.section == section:
                caption = f"<b>{rich('caption.figure', number=picture.number)}</b> {markup(picture.caption)}"
                self.story.append(KeepTogether([*title, self.image(picture.preview),
                                                Paragraph(caption, self.styles["caption"])]))
                title = []

    @staticmethod
    def image(source, dpi=300):
        """На страницу помещаются два графика; большой треугольный занимает ее почти целиком."""
        picture = Image(source)
        height = 18 * cm if picture.imageHeight * 72 / dpi > 16 * cm else 10 * cm
        scale = min(72 / dpi, WIDTH / picture.imageWidth, height / picture.imageHeight)
        picture.drawWidth, picture.drawHeight = picture.imageWidth * scale, picture.imageHeight * scale
        return picture

    # --- содержание ---
    def save(self, path):
        self.header()
        self.parameters()
        self.expansion()
        self.comparison()
        self.images("triangle", "report.triangles")
        self.images("data", "report.fit_to_data")
        self.settings()
        self.sources()
        self.text("report.about", "head")
        self.text("report.authors")
        document = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                                     topMargin=1.8 * cm, bottomMargin=1.8 * cm, title=say("report.title"),
                                     author="HubbleTester", lang=PDF_LANGUAGE[get_language()])
        document.build(self.story, onFirstPage=self.footer, onLaterPages=self.footer)

    @staticmethod
    def footer(canvas, document):
        canvas.setFont("DejaVu", 7.5)
        canvas.setFillGray(0.4)
        canvas.drawCentredString(A4[0] / 2, 1 * cm, say("report.footer", page=document.page))

    def header(self):
        size = 1.5 * cm
        date = "%Y-%m-%d %H:%M" if get_language() == "EN" else "%d.%m.%Y %H:%M"
        title = [Paragraph(rich("report.title"), self.styles["title"]),
                 Paragraph(f"{datetime.now():{date}}", self.styles["text"])]
        self.story += [Table([[Image(str(LOGO), size, size), title]], [size + 0.4 * cm, WIDTH - size - 0.4 * cm],
                             style=[("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 6)]),
                       Spacer(1, 6)]
        self.text("report.formula", "subhead")
        if formula := _formula_picture(self.first.formula):
            self.story += [self.image(formula), Spacer(1, 8)]
        else:
            self.add(escape(self.first.formula.source))
        warnings = [f"{label}: {warning}" for label, fit in self.fits.items()
                    for warning in fit.warnings({name: f"${latex_name(fit, name)}$" for name in fit.names})]
        if warnings:
            self.text("report.attention", "subhead")
            for warning in warnings:
                self.add(markup(warning), "item", bulletText="•")

    def parameters(self):
        self.text("report.parameters", "head")
        fits = self.fits.values()
        latex = {name: latex_name(fit, name) for fit in fits for name in fit.names}
        rows = [[rich("common.parameter"), *map(escape, self.fits)]]
        for name, symbol in latex.items():
            rows.append([markup(f"${symbol}$"),
                         *(plain_number(fit.interval(name)) if name in fit.names else "" for fit in fits)])
        if any("rdrag" in fit.names for fit in fits):
            rows.append([rich("report.hubble_rdrag"),
                         *(plain_number(fit.hubble_rdrag()) if "rdrag" in fit.names else "" for fit in fits)])
        self.table(rows, [1.1, *[1.3] * len(fits)])
        self.text("common.median_note")
        if "BAO" in self.fits and set(self.fits["BAO"].chi2_parts) == {"BAO"}:
            self.text("report.bao_only")

    def expansion(self):
        self.text("report.expansion", "head")
        rows = [[rich("common.data"), rich("report.transition"), "q(0)", "j(0)", "ω<sub>eff</sub>(0)"]]
        rows += [[escape(label), plain_number(item.transition()), *(plain_number(item.now(name)) for name in "qjw")]
                 for label, item in self.curves.items()]
        self.table(rows, [1.1, 1.3, 1.4, 1.2, 1.4])
        self.text("report.transition_help")
        self.text("common.median_note")
        for label, item in self.curves.items():
            if item.transition_share < 0.99:
                self.text("report.transition_share" if item.transition() else "report.transition_none", "item",
                          label=label, zmax=f"{Z_MAX:g}", share=f"{100 * item.transition_share:.0f}")
        self.text("report.definitions")
        self.images("kinematics")

    def comparison(self):
        self.text("report.criteria", "head")
        rows = [[rich("common.data"), rich("report.model_column"), "χ²<sub>min</sub>", "χ²/(N−k)", "k", "N", "AIC", "BIC",
                 "DIC", "LogZ"]]
        for label, fit in self.fits.items():
            for name, item in ((rich("common.model"), fit), ("ΛCDM", self.reference.get(label))):
                if item:
                    c = criteria(item)
                    log_z = "" if c.log_z is None else f"{_minus(c.log_z)} ± {c.log_z_error:.2f}"
                    rows.append([escape(label), name, *(f"{x:.2f}" for x in (c.chi2, c.chi2_per_dof)), str(c.k),
                                 str(c.n), *(f"{x:.2f}" for x in (c.aic, c.bic, c.dic)), log_z])
        self.table(rows, [1.7, 1.25, 1.2, 1.15, 0.45, 0.8, 1.2, 1.2, 1.2, 1.9])
        self.text("report.criteria_help")
        if self.reference:
            self.text("report.comparison", "subhead")
            rows = [[rich(f"report.{name}") for name in ("criterion", "difference", "meaning")]]
            rows[0].insert(0, rich("common.data"))
            for label, lcdm in self.reference.items():
                for item in differences(self.fits[label], lcdm):
                    error = f" ± {item.error:.2f}" if item.error is not None else ""
                    rows.append([escape(label), item.name, _minus(item.value) + error, escape(item.verdict())])
            self.table(rows, [1.2, 0.9, 1.3, 2.8])
            self.text("report.scales")
            self.text("report.not_a_proof", "item")
            if any(fit.log_z is not None for fit in self.reference.values()):
                self.text("report.logz_priors", "item")

    def settings(self):
        self.text("report.settings", "head")
        settings = self.first.settings
        rows = [[rich("report.setting"), rich("report.value")],
                [rich("report.formula_source"), escape(self.first.formula.source)]]
        for title, fits in (("report.prior", self.fits), ("report.prior_lcdm", self.reference)):
            priors = {name: (latex_name(fit, name), low, high) for fit in fits.values()
                      for name, (low, high) in fit.priors.items()}
            rows += [[rich(title, name=f"${latex}$"), rich("report.flat", low=_minus(low, "g"), high=_minus(high, "g"))]
                     for latex, low, high in priors.values()]
        accuracy = (f"R−1 &lt; {settings.precision:g}" if settings.sampler == "mcmc"
                    else rich("report.live", live=settings.live))
        rows += [[rich("report.sampler"), f"Cobaya {version('cobaya')}, {settings.sampler}, {accuracy}"],
                 ["Seed", str(settings.seed)],
                 [rich("report.processes"), ", ".join(sorted({str(fit.processes) for fit in self.fits.values()}))],
                 [rich("report.folders"), "<br/>".join(escape(str(fit.folder)) for fit in self.fits.values())]]
        self.table(rows, [1, 3])

    def sources(self):
        self.text("report.sources", "head")
        self.text("report.sources_help")
        datasets = {name for fit in self.fits.values() for name in fit.chi2_parts}
        for title, blocks in references.used(datasets, self.first.settings.sampler):
            self.add(escape(title), "subhead")
            for kind, content, _ in blocks:
                if kind == "table":
                    self.table(content, [1, 3] if len(content[0]) == 2 else [1.3, 1, 3])
                else:
                    self.add(content, kind, **({"bulletText": "•"} if kind == "item" else {}))


def rich(name, /, **values):
    """Текст из texts/report.txt в разметке reportlab."""
    return markup(say(name, **values))


def _minus(value, form=".2f"):
    return f"{value:{form}}".replace("-", "−")

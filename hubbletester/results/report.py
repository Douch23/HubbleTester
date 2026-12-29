"""Отчет: PDF, каждый график отдельным файлом и подписи к ним.

    folder = make_report(fits, "reports", reference, language="KZ")

fits и reference это словари {подпись: результат run_cobaya}: модель пользователя и ΛCDM на тех же данных. Каждый
отчет ложится в новую папку с датой и временем, поэтому старые не затираются. Все тексты берутся из папки texts.
"""
import io
import itertools
import re
from dataclasses import dataclass
from datetime import datetime
from html import escape
from importlib.metadata import version
from pathlib import Path

from matplotlib import get_data_path
from matplotlib.figure import Figure
from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Flowable, Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..texts import get_language, markup, say, using
from . import plots, references, tables
from .figures import safe_name, save_figures
from .tables import minus, rich
from .text import latex_name

WIDTH = A4[0] - 4 * cm
LOGO = Path(__file__).resolve().parents[2] / "assets" / "h0-icon.ico"
PDF_LANGUAGE = {"RU": "ru", "KZ": "kk", "EN": "en"}      # в PDF нужны коды языков по ISO 639, их читают экранные дикторы
LINE, HEAD = colors.HexColor("#BBBBBB"), colors.HexColor("#EEF2F7")
CRITERIA = [1.9, 1.35, 1.3, 0.5, 0.9, 1.35, 1.35, 1.35, 1.7]      # ширина столбцов в таблице критериев
ORCID = "https://orcid.org/0000-0002-5318-2990"


@dataclass(frozen=True)
class Report:
    """Готовый отчет: сам PDF, рисунки с подписями и кривые q, j, ω_eff, Om (их показывает интерфейс)."""
    file: Path
    pictures: list
    curves: dict

    @property
    def folder(self):
        return self.file.parent


def make_report(fits, folder="reports", reference=None, language=None):
    """Сохраняет отчет, графики и подписи. Возвращает папку, в которую они легли.

    language    "RU", "KZ" или "EN"; None: язык, выбранный в set_language
    """
    return build_report(fits, folder, reference, language).folder


def build_report(fits, folder="reports", reference=None, language=None):
    """То же, что make_report, но возвращает Report."""
    with using(language):
        if not fits:
            raise ValueError(say("notebook.no_fits"))
        return fill_folder(new_folder(folder, next(iter(fits.values())).formula.name), fits, reference)


def fill_folder(folder, fits, reference=None, curves=None):
    """Отчет об одной модели в готовой папке."""
    reference = {label: fit for label, fit in (reference or {}).items() if label in fits}
    curves = curves or plots.all_kinematics(fits)
    pictures = save_figures(fits, reference, curves, folder)
    _ModelPdf(fits, reference, curves, pictures).save(folder / "report.pdf")
    return Report(folder / "report.pdf", pictures, curves)


def new_folder(parent, model):
    """Папка с датой, временем и названием модели; если два отчета сделаны в одну секунду, ко второму добавляется номер."""
    parent, model = Path(parent).expanduser().resolve(), safe_name(model)
    name = f"{datetime.now():%Y-%m-%d_%H-%M-%S}" + (f"_{model}" if model else "")
    for number in itertools.count(1):
        folder = parent / (name if number == 1 else f"{name}_{number}")
        try:
            folder.mkdir(parents=True)
            return folder
        except FileExistsError:
            pass


def formula_picture(formula, kind="png"):
    """Формула картинкой (png или svg); None, если matplotlib не умеет ее рисовать."""
    picture = io.BytesIO()
    figure = Figure(figsize=(0.1, 0.1))
    try:
        latex = formula.readback.replace(r"\operatorname", r"\mathrm")
        figure.text(0, 0, f"$H(z) = {latex}$", fontsize=13)
        figure.savefig(picture, format=kind, dpi=300, bbox_inches="tight", pad_inches=0.03,
                       transparent=True)
    except ValueError:
        return None
    return picture


ERRORS = re.compile(r'(.*)<span class="errors"><super>(.*)</super><sub>(.*)</sub></span>')     # см. table_number


class Number(Flowable):
    """Число, у которого ошибки стоят друг над другом верхним и нижним индексом. В разметке reportlab так нельзя."""

    def __init__(self, middle, up, down, style):
        super().__init__()
        self.parts, self.style = (middle, up, down), style

    def wrap(self, *_):
        size = self.style.fontSize
        self.start = pdfmetrics.stringWidth(self.parts[0], self.style.fontName, size) + 1
        self.width = self.start + max(pdfmetrics.stringWidth(part, self.style.fontName, 0.75 * size) for part in self.parts[1:])
        self.height = 1.45 * size
        return self.width, self.height

    def draw(self):
        (middle, up, down), size = self.parts, self.style.fontSize
        line = 0.45 * size
        for text, x, y, scale in ((middle, 0, line, 1), (up, self.start, line + 0.45 * size, 0.75),
                                  (down, self.start, line - 0.32 * size, 0.75)):
            self.canv.setFont(self.style.fontName, scale * size)
            self.canv.drawString(x, y, text)


class Pdf:
    """Общее для всех отчетов: стили, таблицы, рисунки."""
    title = "report.title"

    def __init__(self, pictures):
        self.pictures, self.story = pictures, []
        fonts = Path(get_data_path()) / "fonts" / "ttf"         # DejaVu из matplotlib: есть кириллица и греческие
        for name, file in (("DejaVu", "DejaVuSans"), ("DejaVu-Bold", "DejaVuSans-Bold"),
                           ("DejaVu-Italic", "DejaVuSans-Oblique"), ("DejaVu-BoldItalic", "DejaVuSans-BoldOblique")):
            pdfmetrics.registerFont(TTFont(name, fonts / f"{file}.ttf"))
        pdfmetrics.registerFontFamily("DejaVu", "DejaVu", "DejaVu-Bold", "DejaVu-Italic", "DejaVu-BoldItalic")
        base = ParagraphStyle("base", fontName="DejaVu", fontSize=11, leading=15.5, spaceAfter=6)
        self.styles = {
            "text": base,
            "title": ParagraphStyle("title", base, fontName="DejaVu-Bold", fontSize=20, leading=26, spaceAfter=2),
            "head": ParagraphStyle("head", base, fontName="DejaVu-Bold", fontSize=15, leading=20, spaceBefore=14,
                                   spaceAfter=6, keepWithNext=1),
            "subhead": ParagraphStyle("subhead", base, fontName="DejaVu-Bold", fontSize=12, spaceBefore=8,
                                      keepWithNext=1),
            "item": ParagraphStyle("item", base, leftIndent=14, bulletIndent=2, spaceAfter=3),
            "cell": ParagraphStyle("cell", base, fontSize=10, leading=13, spaceAfter=0),
            "caption": ParagraphStyle("caption", base, fontSize=10, leading=13.5, alignment=TA_JUSTIFY, spaceBefore=3,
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
        """Строка из одной ячейки это подзаголовок на всю ширину."""
        widths = widths and widths[:len(rows[0])]
        cells = [[self.cell(f"<b>{cell}</b>" if i == 0 or len(row) == 1 else cell) for cell in row]
                 + [""] * (len(rows[0]) - len(row)) for i, row in enumerate(rows)]
        heads = [i for i, row in enumerate(rows) if len(row) == 1 < len(rows[0])]
        total = sum(widths) if widths else len(rows[0])
        table = Table(cells, [WIDTH * w / total for w in widths or [1] * len(rows[0])], repeatRows=1)
        table.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.black),
                                   ("LINEBELOW", (0, 1), (-1, -1), 0.3, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                   ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                                   *(("SPAN", (0, i), (-1, i)) for i in heads),
                                   *(("BACKGROUND", (0, i), (-1, i), HEAD) for i in heads),
                                   *(("NOSPLIT", (0, i), (0, i + 1)) for i in heads)]))
        self.story += [table, Spacer(1, 8)]

    def cell(self, text):
        number = ERRORS.fullmatch(text)
        return Number(*number.groups(), self.styles["cell"]) if number else Paragraph(text, self.styles["cell"])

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
        height = 19 * cm if picture.imageHeight * 72 / dpi > 16 * cm else 9.4 * cm
        scale = min(72 / dpi, WIDTH / picture.imageWidth, height / picture.imageHeight)
        picture.drawWidth, picture.drawHeight = picture.imageWidth * scale, picture.imageHeight * scale
        return picture

    # --- содержание ---
    def save(self, path):
        self.contents()
        self.text("report.about", "head")
        self.text("report.authors")
        self.add(f'ORCID: <a href="{ORCID}" color="#0072B2">{ORCID}</a>')
        document = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                                     topMargin=1.8 * cm, bottomMargin=1.8 * cm, title=say(self.title),
                                     author="HubbleTester", lang=PDF_LANGUAGE[get_language()])
        document.build(self.story, onFirstPage=self.footer, onLaterPages=self.footer)

    @staticmethod
    def footer(canvas, document):
        canvas.setFont("DejaVu", 9)
        canvas.setFillGray(0.4)
        canvas.drawCentredString(A4[0] / 2, 1 * cm, say("report.footer", page=document.page))

    def header(self):
        size = 1.5 * cm
        date = "%Y-%m-%d %H:%M" if get_language() == "EN" else "%d.%m.%Y %H:%M"
        title = [Paragraph(rich(self.title), self.styles["title"]),
                 Paragraph(f"{datetime.now():{date}}", self.styles["text"])]
        self.story += [Table([[Image(str(LOGO), size, size), title]], [size + 0.4 * cm, WIDTH - size - 0.4 * cm],
                             style=[("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 6)]),
                       Spacer(1, 6)]

    def formula(self, formula):
        if formula.name:
            self.add(f"<b>{escape(formula.name)}</b>")
        if picture := formula_picture(formula):
            self.story += [self.image(picture), Spacer(1, 8)]
        else:
            self.add(escape(formula.source))

    def om(self, rows):
        self.text("report.om", "subhead")
        self.table(rows, [1.2, 1, 1, 1])
        for name in ("report.om_help", "report.om_types", "report.om_definition"):
            self.text(name)

    def warnings(self, warnings):
        if warnings:
            self.text("report.attention", "subhead")
            for warning in warnings:
                self.add(warning, "item", bulletText="•")

    def sources(self, fits):
        self.text("report.sources", "head")
        self.text("report.sources_help")
        datasets = {name for fit in fits for name in fit.chi2_parts}
        for title, blocks in references.used(datasets, fits[0].settings.sampler):
            self.add(escape(title), "subhead")
            for kind, content, _ in blocks:
                if kind == "table":
                    self.table(content, [1, 3] if len(content[0]) == 2 else [1.3, 1, 3])
                else:
                    self.add(content, kind, **({"bulletText": "•"} if kind == "item" else {}))


class _ModelPdf(Pdf):
    """Отчет об одной модели."""

    def __init__(self, fits, reference, curves, pictures):
        super().__init__(pictures)
        self.fits, self.reference, self.curves = fits, reference, curves
        self.first = next(iter(fits.values()))

    def contents(self):
        self.header()
        self.text("report.formula", "subhead")
        self.formula(self.first.formula)
        self.warnings(tables.warnings(self.fits))
        self.parameters()
        self.expansion()
        self.comparison()
        self.images("triangle", "report.triangles")
        self.images("data", "report.fit_to_data")
        self.settings()
        self.sources(list(self.fits.values()))

    def parameters(self):
        self.text("report.parameters", "head")
        self.table(tables.parameters(self.fits), [1.1, *[1.3] * len(self.fits)])
        self.text("common.median_note")
        if "BAO" in self.fits and set(self.fits["BAO"].chi2_parts) == {"BAO"}:
            self.text("report.bao_only")

    def expansion(self):
        self.text("report.expansion", "head")
        self.table(tables.expansion(self.curves), [1.1, 1.3, 1.4, 1.2, 1.4])
        self.text("report.transition_help")
        self.text("common.median_note")
        for note in tables.expansion_notes(self.curves):
            self.add(note, "item", bulletText="•")
        self.text("report.definitions")
        self.om(tables.om(self.curves))
        self.images("kinematics")

    def comparison(self):
        self.text("report.criteria", "head")
        self.table(tables.criteria_values(tables.with_reference(self.fits, self.reference)), CRITERIA)
        self.text("report.criteria_help")
        if self.reference:
            self.text("report.comparison", "subhead")
            self.table(tables.comparison(self.fits, self.reference), [0.9, 1.5, 2.8])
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
            rows += [[rich(title, name=f"${latex}$"), rich("report.flat", low=minus(low, "g"), high=minus(high, "g"))]
                     for latex, low, high in priors.values()]
        accuracy = (f"R−1 &lt; {settings.precision:g}" if settings.sampler == "mcmc"
                    else rich("report.live", live=settings.live))
        rows += [[rich("report.sampler"), f"Cobaya {version('cobaya')}, {settings.sampler}, {accuracy}"],
                 ["Seed", str(settings.seed)],
                 [rich("report.processes"), ", ".join(sorted({str(fit.processes) for fit in self.fits.values()}))],
                 [rich("report.folders"), "<br/>".join(escape(str(fit.folder)) for fit in self.fits.values())]]
        self.table(rows, [1, 3])

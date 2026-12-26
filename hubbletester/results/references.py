"""Список литературы для отчета: берется из REFERENCES.md (английский), REFERENCES.RU.md и REFERENCES.KZ.md.

Список статей во всех трех файлах один и тот же, различаются только пояснения.
Разметка простая: заголовки «# », абзацы, списки «- », таблицы, **жирный**, *курсив* и ссылки.
"""
import re
from html import escape
from pathlib import Path

from ..sampling.cobaya_run import DATASETS
from ..texts import get_language

FOLDER = Path(__file__).resolve().parents[2]
SKIP = {"mcmc": "1502.01856", "polychord": "1304.4473"}     # статья о том, чем этот расчет не пользовался


def sections():
    """{заголовок: текст}"""
    name = {"EN": "REFERENCES.md"}.get(get_language(), f"REFERENCES.{get_language()}.md")
    parts = re.split(r"^# (.+)\n", (FOLDER / name).read_text(encoding="utf-8"), flags=re.M)
    return dict(zip(parts[1::2], parts[2::2]))


def used(datasets, sampler):
    """Разделы, которые относятся к этому расчету: [(заголовок, блоки)]."""
    out = []
    for title, body in list(sections().items())[1:]:        # первый раздел это вступление
        name = title.split(":")[0]
        if name in datasets or name not in DATASETS:        # остальные разделы: программы и критерии
            out.append((title, [block for block in blocks(body)
                                if not (block[0] == "item" and SKIP[sampler] in block[2])]))
    return out


def blocks(body):
    """Блоки (вид, разметка reportlab, исходный текст); вид: text, subhead, item или table (тогда вместо разметки строки)."""
    out = []
    for chunk in re.split(r"\n\s*\n", body.strip()):
        if chunk.startswith("|"):
            rows = [[cell.strip() for cell in line.strip().strip("|").split("|")] for line in chunk.splitlines()]
            out.append(("table", [[markup(cell) for cell in row] for row in (rows[0], *rows[2:])], chunk))
        elif chunk.startswith("- "):
            out += [("item", markup(item), item) for item in re.split(r"\n- ", chunk[2:])]
        else:
            out.append(("subhead" if chunk.startswith("**") else "text", markup(chunk), chunk))
    return out


def markup(text):
    """Markdown -> разметка reportlab."""
    text = escape(re.sub(r"\s+", " ", text), quote=False)
    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", r'<a href="\2" color="#0072B2">\1</a>', text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<i>\1</i>", text)
    return re.sub(r"`([^`]+)`", r"\1", text)

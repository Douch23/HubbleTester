"""Список литературы для отчёта: берётся из REFERENCES.md, чтобы он хранился в одном месте.

Разметка в REFERENCES.md простая: заголовки «# », абзацы, списки «- », таблицы, **жирный**, *курсив* и ссылки.
"""
import re
from html import escape
from pathlib import Path

FILE = Path(__file__).resolve().parents[2] / "REFERENCES.md"
SKIP = {"mcmc": "**PolyChord**", "polychord": "**MCMC в Cobaya**"}     # чем этот расчёт не пользовался


def sections():
    """{заголовок: текст}"""
    parts = re.split(r"^# (.+)\n", FILE.read_text(encoding="utf-8"), flags=re.M)
    return dict(zip(parts[1::2], parts[2::2]))


def used(datasets, sampler):
    """Разделы, которые относятся к этому расчёту: [(заголовок, блоки)]."""
    out = []
    for title, body in sections().items():
        if title.split(":")[0] in datasets:
            out.append((title, blocks(body)))
        elif title in ("Программы", "Критерии сравнения моделей"):
            out.append((title, [block for block in blocks(body)
                                if not (block[0] == "item" and block[2].startswith(SKIP[sampler]))]))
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

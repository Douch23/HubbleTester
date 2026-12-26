"""Все тексты программы на трех языках: русский (RU), казахский (KZ), английский (EN).

    set_language("KZ")              # язык всего, что программа выводит дальше
    say("report.title")             # текст из папки texts на выбранном языке

Сами тексты лежат в папке texts в обычных текстовых файлах, их можно править без знания программирования.
Проверка после правки: python -m hubbletester.texts
"""
import re
import sys
import unicodedata
from contextlib import contextmanager
from html import escape
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[1] / "texts"
LANGUAGES = {"RU": "Русский", "KZ": "Қазақша", "EN": "English"}
_current = "RU"


# --- выбор языка ----------------------------------------------------------------
def set_language(language):
    """language: "RU", "KZ" или "EN", регистр букв не важен."""
    global _current
    language = str(language).upper()
    if language not in LANGUAGES:
        raise ValueError(f"Unknown language: {language}. " + ", ".join(f"{k}: {v}" for k, v in LANGUAGES.items()))
    _current = language


def get_language():
    return _current


@contextmanager
def using(language=None):
    """Другой язык внутри блока with; None: оставить текущий."""
    before = _current
    set_language(language or before)
    try:
        yield
    finally:
        set_language(before)


def in_all_languages(make):
    """{язык: make()}: одно и то же сразу на всех языках."""
    out = {}
    for language in LANGUAGES:
        with using(language):
            out[language] = make()
    return out


# --- чтение файлов ----------------------------------------------------------------
def read(path):
    """{имя: {язык: текст}}. Строка без «RU:», «KZ:», «EN:» в начале продолжает предыдущую."""
    out, entry, language = {}, None, None
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, start = re.fullmatch(r"\[([\w.]+)\]", line), re.match(rf"({'|'.join(LANGUAGES)}|KK):\s*", line, re.I)
        if name:
            if name[1] in out:
                raise ValueError(f"{path.name}, строка {number}: [{name[1]}] уже есть выше.")
            entry = out[name[1]] = {}
            language = None
        elif start and entry is not None:
            language = start[1].upper().replace("KK", "KZ")      # KK: прежнее обозначение казахского
            if language in entry:
                raise ValueError(f"{path.name}, строка {number}: второй раз {language}:.")
            entry[language] = line[start.end():]
        elif language:
            entry[language] = f"{entry[language]} {line}".strip()
        else:
            raise ValueError(f"{path.name}, строка {number}: перед текстом нужны [имя] и язык, например RU:")
    return out


def load():
    out = {}
    for path in sorted(FOLDER.glob("*.txt")):
        entries = read(path)
        if repeated := out.keys() & entries.keys():
            raise ValueError(f"{path.name}: уже есть в другом файле: {', '.join(repeated)}")
        out.update(entries)
    return out


TEXTS = load()


def say(name, /, *args, lang=None, **named):
    """Текст с подставленными значениями. Если перевода нет, берется английский, потом русский."""
    entry = TEXTS[name]
    text = entry.get((lang or _current).upper()) or entry.get("EN") or entry["RU"]
    values = {**{str(i): value for i, value in enumerate(args)}, **named}
    # не str.format: в текстах есть LaTeX, и его фигурные скобки должны остаться как есть
    return re.sub(r"\{(\w+)\}", lambda m: str(values.get(m[1], m[0])), text)


class TextError(ValueError):
    """Ошибка с сообщением из папки texts. section: начало имени текста, code: его конец."""
    section = ""

    def __init__(self, code, *args):
        self.code, self.fmt_args = code, args
        super().__init__(code, *args)

    def message(self, lang=None):
        return say(f"{self.section}.{self.code}", *self.fmt_args, lang=lang)

    def __str__(self):
        return self.message()


# --- формулы внутри текста: $...$ ---------------------------------------------------
SIGNS = {"pm": "±", "times": "×", "cdot": "·", "le": "≤", "ge": "≥", "approx": "≈", "langle": "⟨", "rangle": "⟩"}


def _greek(word):
    base = word.removeprefix("var")
    case = "CAPITAL" if base[:1].isupper() else "SMALL"
    try:
        return unicodedata.lookup(f"GREEK {case} LETTER {'LAMDA' if base.lower() == 'lambda' else base.upper()}")
    except KeyError:
        return word


def _math(latex, low, high):
    """LaTeX -> символы Юникода; low и high оформляют индекс и степень. Понимает только простые записи."""
    latex = re.sub(r"\\(?:mathrm|text|mathit|mathbf|operatorname|rm)\b", "", latex)
    latex = re.sub(r"\{\{([^{}]*)\}\}", r"{\1}", latex)
    latex = re.sub(r"\\sqrt\{(\w+)\}", r"√\1", latex)
    latex = re.sub(r"\\([A-Za-z]+)", lambda m: SIGNS.get(m[1]) or _greek(m[1]), latex)
    latex = latex.replace("-", "−").replace("'", "′")
    latex = re.sub(r"\^\{?([23])\}?", lambda m: "²³"[int(m[1]) - 2], latex)
    latex = re.sub(r"\^(?:\{([^{}]*)\}|(.))", lambda m: high(m[1] or m[2]), latex)
    latex = re.sub(r"_(?:\{([^{}]*)\}|(.))", lambda m: low((m[1] or m[2]).strip()), latex)
    return re.sub(r"[{}\\]", "", latex)


def _convert(text, low, high):
    return re.sub(r"\$([^$]+)\$", lambda m: _math(m[1], low, high), text)


def plain(text):
    """Для терминала и Word: $z_t$ -> z_t."""
    return _convert(text, lambda x: f"_{x}", lambda x: f"^{x}")


def markup(text):
    """Для PDF: $z_t$ -> z<sub>t</sub>."""
    return _convert(escape(text), lambda x: f"<sub>{x}</sub>", lambda x: f"<super>{x}</super>")


def latex(text):
    """Для статьи в LaTeX: знаки вне формул, которых нет в обычных шрифтах, заменяются командами."""
    signs = {"%": r"\%", "&": r"\&", "#": r"\#", "_": r"\_", "Λ": r"$\Lambda$", "σ": r"$\sigma$", "ω": r"$\omega$",
             "χ": r"$\chi$", "Ω": r"$\Omega$", "μ": r"$\mu$", "±": r"$\pm$", "−": "$-$", "×": r"$\times$",
             "≥": r"$\geq$", "≤": r"$\leq$", "≈": r"$\approx$", "²": "$^2$", "^": r"\^{}", "~": r"\~{}", "ₐ": "$_a$",
             **{chr(0x2080 + digit): f"$_{digit}$" for digit in range(10)}}
    parts = re.split(r"(\$[^$]+\$)", text)
    return "".join(part if i % 2 else "".join(signs.get(ch, ch) for ch in part) for i, part in enumerate(parts))


# --- проверка после правки ----------------------------------------------------------
def problems(texts):
    """Список замечаний: чего не хватает или что случайно испорчено при правке."""
    out = []
    for name, entry in texts.items():
        for language in LANGUAGES:
            if not entry.get(language):
                out.append(f"[{name}] нет текста {language}:")
        marks = {language: sorted(set(re.findall(r"\{[a-z]\w+\}|\{\d\}", re.sub(r"\$[^$]*\$", "", text)))) for language, text in entry.items() if text}
        if len({tuple(found) for found in marks.values()}) > 1:
            out.append(f"[{name}] в языках разные вставки в скобках: "
                       + "; ".join(f"{language}: {' '.join(found) or 'нет'}" for language, found in marks.items()))
        for language, text in entry.items():
            if text.count("$") % 2:
                out.append(f"[{name}] {language}: знак $ без пары")
            if language == "RU" and re.search("[ёЁ—–]", text):
                out.append(f"[{name}] RU: буква «ё» или длинное тире")
    return out


if __name__ == "__main__":
    found = problems(TEXTS)
    print("\n".join(found) if found else f"Все в порядке, текстов: {len(TEXTS)}.")
    sys.exit(bool(found))

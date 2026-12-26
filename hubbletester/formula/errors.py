"""Ошибки разбора формулы. Тексты лежат в texts/messages.txt, имена начинаются с formula."""
from ..texts import TextError


class FormulaError(TextError):
    """Ошибка в формуле: код, место в исходной строке и текст на нужном языке."""
    section = "formula"

    def __init__(self, code, *args, text="", pos=None):
        super().__init__(code, *args)
        self.text, self.pos = text, pos

    def localize(self, lang=None):
        """Текст и строка со стрелкой под местом ошибки. message() дает только текст."""
        out = self.message(lang)
        if self.pos is not None and self.text:
            out += f"\n    {self.text}\n    {' ' * self.pos}^"
        return out

    def __str__(self):
        return self.localize()

"""Ошибки разбора и все тексты сообщений (русский и английский).

Чтобы поправить формулировку, достаточно изменить строку здесь.
"""

MESSAGES = {
    # --- запись формулы ---
    "empty": ("Формула пустая.", "The formula is empty."),
    "too_long": ("Формула длиннее {0} символов.", "The formula is longer than {0} characters."),
    "too_deep": ("Слишком много вложенных скобок.", "Too many nested brackets."),
    "bad_char": ("Непонятный символ «{0}».", "Unexpected character '{0}'."),
    "cyrillic": ("Русская буква «{0}». Переключите раскладку и введите латинскую.",
                 "Cyrillic letter '{0}'. Switch the keyboard layout and type a Latin one."),
    "decimal_comma": ("Дробная часть отделяется точкой: 0.3, а не 0,3.",
                      "Use a decimal point: 0.3, not 0,3."),
    "sci": ("Запись вида 1e-3 не поддерживается. Напишите 10^{{-3}}.",
            "Notation like 1e-3 is not supported. Write 10^{{-3}}."),
    "unknown_command": ("Команда «\\{0}» не поддерживается.", "Command '\\{0}' is not supported."),
    "delimiter": ("После «\\{0}» должна стоять скобка.", "'\\{0}' must be followed by a bracket."),
    "lhs": ("Слева от «=» можно написать только H(z) или H^2(z).",
            "Only H(z) or H^2(z) may stand to the left of '='."),
    "unexpected": ("Здесь не ожидалось «{0}».", "Unexpected '{0}' here."),
    "truncated": ("Формула обрывается: дальше должно быть число, символ или скобка.",
                  "The formula ends too early: a number, symbol or bracket is expected."),
    "unclosed": ("Скобка «{0}» не закрыта, ожидалась «{1}».",
                 "Bracket '{0}' is not closed, expected '{1}'."),
    "sign": ("Два знака подряд. Возьмите отрицательное число в скобки: a \\cdot (-b).",
             "Two operators in a row. Put the negative number in brackets: a \\cdot (-b)."),
    # --- неоднозначность ---
    "slash": ("Непонятно, что входит в знаменатель. Напишите \\frac{{a}}{{b}} или поставьте скобки.",
              "It is unclear what belongs to the denominator. Use \\frac{{a}}{{b}} or brackets."),
    "slash_twice": ("Два деления подряд читаются по-разному. Используйте \\frac{{a}}{{b}} или скобки.",
                    "Two divisions in one term are ambiguous. Use \\frac{{a}}{{b}} or brackets."),
    "number_right": ("Число стоит сразу после множителя. Это умножение (\\cdot), степень (^) или индекс (_)?",
                     "A number directly follows a factor. Is it a product (\\cdot), a power (^) or an index (_)?"),
    "power_digits": ("Степень из нескольких цифр берётся в фигурные скобки: ^{{{0}}}.",
                     "Put a multi-digit power in braces: ^{{{0}}}."),
    "power_braces": ("Возьмите степень в фигурные скобки: x^{{...}}.", "Put the power in braces: x^{{...}}."),
    "power_twice": ("Двойная степень. Напишите x^{{a^b}} или (x^a)^b.",
                    "Double power. Write x^{{a^b}} or (x^a)^b."),
    "power_zero": ("Степень 0 всегда даёт 1. Если это индекс, напишите его снизу: {0}.",
                   "Power 0 always gives 1. If it is a label, write it as a subscript: {0}."),
    "index_after_power": ("Сначала пишется индекс, потом степень: H_0^2.",
                          "Write the subscript before the power: H_0^2."),
    "func_power": ("Непонятно, что возводится в степень. Напишите \\{0}^{{n}}(x) или \\{0}((x)^n).",
                   "It is unclear what is raised to the power. Write \\{0}^{{n}}(x) or \\{0}((x)^n)."),
    "func_inverse": ("Степень −1 у функции можно понять двояко. Напишите 1/\\{0}(x) или обратную функцию.",
                     "Power −1 of a function is ambiguous. Write 1/\\{0}(x) or the inverse function."),
    "func_bare": ("Непонятно, где кончается аргумент \\{0}. Возьмите его в скобки.",
                  "It is unclear where the argument of \\{0} ends. Put it in brackets."),
    "func_arg": ("После \\{0} нужен аргумент в скобках.", "\\{0} needs an argument in brackets."),
    "log_base": ("У \\log укажите основание: \\log_{{10}}(x). Натуральный логарифм пишется \\ln(x).",
                 "Give \\log a base: \\log_{{10}}(x). The natural logarithm is \\ln(x)."),
    "like_function": ("{0}(z) выглядит как функция, но {0} объявлен параметром. "
                      "Для умножения напишите {0} \\cdot z.",
                      "{0}(z) looks like a function, but {0} is a parameter. "
                      "For a product write {0} \\cdot z."),
    "lambert_plain": ("Если это функция Ламберта, напишите \\mathrm{{W}}(x) или W_0(x). "
                      "Если это параметр, добавьте W в список параметров.",
                      "If this is the Lambert function, write \\mathrm{{W}}(x) or W_0(x). "
                      "If it is a parameter, add W to the parameter list."),
    "lambert_branch": ("У функции Ламберта есть только ветви W_0 и W_{{-1}}.",
                       "The Lambert function has only the real branches W_0 and W_{{-1}}."),
    # --- символы и параметры ---
    "unknown_symbol": ("Символ {0} не объявлен. Известны: {1}.", "Symbol {0} is not declared. Known: {1}."),
    "forgot_backslash": ("Возможно, пропущена косая черта: \\{0}.", "A backslash may be missing: \\{0}."),
    "index": ("Индекс записан неверно. Примеры: H_0, \\Omega_{{m0}}, \\Omega_{{\\Lambda}}.",
              "Bad subscript. Examples: H_0, \\Omega_{{m0}}, \\Omega_{{\\Lambda}}."),
    "index_digits": ("Индекс из нескольких цифр берётся в фигурные скобки: _{{{0}}}.",
                     "Put a multi-digit subscript in braces: _{{{0}}}."),
    "param_name": ("Имя параметра должно быть одним символом с индексом или без: H_0, \\alpha, \\mathrm{{Om}}.",
                   "A parameter name must be one symbol, optionally with a subscript: H_0, \\alpha, \\mathrm{{Om}}."),
    "param_reserved": ("Имя {0} занято, выберите другое.", "The name {0} is reserved, choose another one."),
    "param_twice": ("Параметр {0} указан дважды.", "Parameter {0} is listed twice."),
    "param_unused": ("Параметры не входят в формулу: {0}.", "Parameters not used in the formula: {0}."),
    "no_z": ("В формуле нет переменной z.", "The formula does not contain z."),
    # --- вычисление ---
    "div_zero": ("Деление на ноль.", "Division by zero."),
    "dom_log": ("Логарифм определён только для положительных чисел.",
                "The logarithm is defined only for positive numbers."),
    "dom_pow": ("Корень или дробная степень отрицательного числа.",
                "A root or a fractional power of a negative number."),
    "dom_arc": ("Аргумент обратной функции вне области определения.",
                "The argument of the inverse function is outside its domain."),
    "dom_w0": ("Ветвь Ламберта W_0(x) определена при x ≥ −1/e ≈ −0.3679.",
               "The Lambert branch W_0(x) is defined for x ≥ −1/e ≈ −0.3679."),
    "dom_wm1": ("Ветвь Ламберта W_{{-1}}(x) определена при −1/e ≤ x < 0.",
                "The Lambert branch W_{{-1}}(x) is defined for −1/e ≤ x < 0."),
    "overflow": ("Число получилось слишком большим.", "The number is too large."),
    "not_positive": ("H(z) получилась не положительной.", "H(z) is not positive."),
    "mismatch": ("Внутренняя проверка не сошлась: два способа вычисления дали разный результат. "
                 "Пожалуйста, сообщите об этом разработчику.",
                 "Internal check failed: two ways of computing the formula disagree. "
                 "Please report this to the developer."),
    "values": ("Нет значений параметров: {0}.", "Missing parameter values: {0}."),
    # --- замечания (не ошибки) ---
    "note_lambert": ("{0} прочитана как функция Ламберта.", "{0} is read as the Lambert function."),
}


def translate(code, args=(), lang="ru"):
    ru, en = MESSAGES[code]
    return (en if lang == "en" else ru).format(*args)


class FormulaError(ValueError):
    """Ошибка в формуле: код, место в исходной строке и текст на нужном языке."""

    def __init__(self, code, *args, text="", pos=None):
        self.code, self.fmt_args, self.text, self.pos = code, args, text, pos
        super().__init__(self.localize("ru"))

    def message(self, lang="ru"):
        """Только текст, без указателя на место."""
        return translate(self.code, self.fmt_args, lang)

    def localize(self, lang="ru"):
        """Текст и строка со стрелкой под местом ошибки."""
        out = self.message(lang)
        if self.pos is not None and self.text:
            out += f"\n    {self.text}\n    {' ' * self.pos}^"
        return out

"""Шаг 2. Собирает из токенов дерево формулы.

Главное правило: если запись можно прочесть двояко, это ошибка с подсказкой, а не догадка.
"""
import keyword

from .errors import FormulaError
from .lexer import GREEK, Token, tokenize
from .nodes import FUNCTIONS, Add, Const, Div, Func, Log, Mul, Neg, Num, Pow, Root, Var

MAX_DEPTH = 30
STYLES = {"mathrm", "rm", "text", "textrm", "mathit", "mathbf", "mathcal", "operatorname"}
CLOSERS = {"(": ")", "[": "]", "{": "}", r"\{": r"\}"}
LAMBERT_NAMES = {"W", "LambertW", "lambertw", "ProductLog"}
ALIASES = {
    "log": "log", "lg": "lg", "tg": "tan", "ctg": "cot", "sh": "sinh", "ch": "cosh", "th": "tanh",
    "arctg": "arctan", "arcsinh": "arsinh", "arccosh": "arcosh", "arctanh": "artanh",
    "asinh": "arsinh", "acosh": "arcosh", "atanh": "artanh",
    **{name: name for name in FUNCTIONS if name not in ("abs", "W0", "Wm1")},
}


class Parser:
    def __init__(self, text, names=None):
        """names: объявленные параметры, каноническое имя -> запись в LaTeX."""
        self.text = text
        self.names = names or {}
        self.tokens = tokenize(text)
        self.i = 0
        self.depth = 0
        self.in_abs = False
        self.notes = []            # замечания: (код, аргументы)

    # --- движение по токенам ---------------------------------------------------
    @property
    def tok(self):
        return self.tokens[self.i]

    def next(self):
        t = self.tokens[self.i]
        if t.kind != "EOF":
            self.i += 1
        return t

    def is_op(self, *values):
        return self.tok.kind == "OP" and self.tok.value in values

    def fail(self, code, *args, tok=None):
        raise FormulaError(code, *args, text=self.text, pos=(tok or self.tok).pos)

    # --- формула целиком ---------------------------------------------------------
    def formula(self):
        """Возвращает дерево для H(z). Левая часть 'H(z) =' необязательна."""
        squared = self.left_side()
        if self.tok.kind == "EOF":
            self.fail("empty")
        node = self.sum()
        if self.tok.kind != "EOF":
            self.fail("unexpected", self.shown(self.tok))
        return Root(node, Num("2"), pos=node.pos) if squared else node

    def left_side(self):
        """Пропускает 'H(z) =' или 'H^2(z) ='; True, если задан квадрат."""
        equals = [k for k, t in enumerate(self.tokens) if t.kind == "OP" and t.value == "="]
        if not equals:
            return False
        left = "".join(t.value for t in self.tokens[:equals[0]])
        left = left.replace("{2}", "2")
        if left not in ("H", "H(z)", "H^2", "H^2(z)", "H(z)^2"):
            self.fail("lhs", tok=self.tokens[equals[0]])
        self.i = equals[0] + 1
        return "^2" in left

    # --- сумма, произведение, степень ----------------------------------------------
    def sum(self):
        start = self.tok.pos
        terms = [self.signed_term()]
        while self.is_op("+", "-"):
            terms.append(self.signed_term())
        return terms[0] if len(terms) == 1 else Add(tuple(terms), pos=start)

    def signed_term(self):
        if not self.is_op("+", "-"):
            return self.product()
        sign = self.next()
        if self.is_op("+", "-"):
            self.fail("sign")
        node = self.product()
        return Neg(node, pos=sign.pos) if sign.value == "-" else node

    def product(self):
        start = self.tok.pos
        factors = [self.factor()]
        divided = False
        while True:
            if self.is_op("*"):
                self.next()
                factors.append(self.factor())
            elif self.is_op("/"):
                slash = self.next()
                if divided:
                    self.fail("slash_twice", tok=slash)
                divided = True
                den = self.factor()
                if self.starts_factor():          # a/bc
                    self.fail("slash", tok=slash)
                top = factors[0] if len(factors) == 1 else Mul(tuple(factors), pos=start)
                factors = [Div(top, den, pos=slash.pos)]
            elif self.starts_factor():            # умножение без знака: H_0 z
                if self.tok.kind == "NUM":
                    self.fail("number_right")
                factors.append(self.factor())
            else:
                return factors[0] if len(factors) == 1 else Mul(tuple(factors), pos=start)

    def starts_factor(self):
        if self.tok.kind == "OP":
            return self.tok.value in CLOSERS or self.tok.value == "|" and not self.in_abs
        return self.tok.kind != "EOF"

    def factor(self):
        start = self.tok
        if self.is_op("+", "-"):
            self.fail("sign")
        base = self.atom()
        if not self.is_op("^"):
            return base
        caret = self.next()
        exponent = self.exponent(self.shown(start) + "_0" if isinstance(base, Var) else "x_0")
        if self.is_op("^"):
            self.fail("power_twice")
        if self.is_op("_"):
            self.fail("index_after_power")
        return Pow(base, exponent, pos=caret.pos)

    def exponent(self, hint="x_0"):
        t = self.tok
        if self.is_op("{"):
            node = self.group()
        elif t.kind == "NUM":
            if len(t.value) > 1:
                self.fail("power_digits", t.value)
            node = Num(self.next().value, pos=t.pos)
        elif t.kind == "SYM":
            node = self.symbol()
        elif t.kind == "CMD" and t.value in ("pi", "frac"):
            node = self.atom()
        else:
            self.fail("power_braces")
        if node == Num("0"):
            self.fail("power_zero", hint, tok=t)
        return node

    # --- неделимые части -----------------------------------------------------------
    def atom(self):
        t = self.tok
        if t.kind == "NUM":
            return Num(self.next().value, pos=t.pos)
        if t.kind == "SYM":
            return self.symbol()
        if t.kind == "CMD":
            return self.command()
        if t.kind == "OP" and t.value in CLOSERS:
            return self.group()
        if self.is_op("|") and not self.in_abs:
            return self.absolute()
        if t.kind == "EOF":
            self.fail("truncated")
        self.fail("unexpected", self.shown(t))

    def nested(self, in_abs=False):
        """Выражение внутри скобок."""
        self.depth += 1
        if self.depth > MAX_DEPTH:
            self.fail("too_deep")
        saved, self.in_abs = self.in_abs, in_abs
        node = self.sum()
        self.in_abs = saved
        self.depth -= 1
        return node

    def group(self):
        opener = self.next()
        node = self.nested()
        self.close(opener, CLOSERS[opener.value])
        return node

    def close(self, opener, closer):
        if self.is_op(closer):
            self.next()
        elif self.tok.kind == "EOF" or self.is_op("|", *CLOSERS.values()):
            self.fail("unclosed", opener.value, closer, tok=opener)
        else:
            self.fail("unexpected", self.shown(self.tok))

    def absolute(self):
        opener = self.next()
        node = self.nested(in_abs=True)
        self.close(opener, "|")
        return Func("abs", node, pos=opener.pos)

    def tex_argument(self):
        """Аргумент \\frac и \\sqrt: {выражение}, одна цифра или один символ, как в TeX."""
        t = self.tok
        if self.is_op("{"):
            return self.group()
        if t.kind == "NUM" and t.value.isdigit():
            if len(t.value) > 1:                    # \frac12 -> 1 и 2
                self.tokens[self.i] = Token("NUM", t.value[1:], t.pos + 1)
            else:
                self.next()
            return Num(t.value[0], pos=t.pos)
        if t.kind == "SYM" or t.kind == "CMD" and t.value == "pi":
            return self.atom()
        self.fail("truncated" if t.kind == "EOF" else "unexpected", self.shown(t))

    def command(self):
        t = self.next()
        if t.value == "pi":
            return Const("pi", pos=t.pos)
        if t.value == "frac":
            num = self.tex_argument()
            den = self.tex_argument()
            if self.tok.kind == "NUM" and self.tokens[self.i - 1].kind == "NUM":
                self.fail("number_right")
            return Div(num, den, pos=t.pos)
        if t.value == "sqrt":
            index = Num("2")
            if self.is_op("["):
                index = self.group()
            return Root(self.tex_argument(), index, pos=t.pos)
        if t.value in STYLES:
            return self.styled(t)
        if t.value in ALIASES:
            return self.function(ALIASES[t.value], t)
        self.fail("unknown_command", t.value, tok=t)

    # --- функции ---------------------------------------------------------------------
    def styled(self, t):
        """\\mathrm{...}: функция, число e или параметр с именем из нескольких букв."""
        word = self.styled_word()
        if t.value != "mathbf" and word in LAMBERT_NAMES:
            return self.lambert(t, rf"\{t.value}{{{word}}}")
        if word in ALIASES:
            return self.function(ALIASES[word], t)
        if word == "e":
            return Const("e", pos=t.pos)
        return self.variable(word + self.index_suffix(), t)

    def styled_word(self):
        if not self.is_op("{"):
            self.fail("param_name")
        self.next()
        word = ""
        while self.tok.kind in ("SYM", "NUM"):
            word += self.next().value
        if not word or not self.is_op("}"):
            self.fail("param_name")
        self.next()
        return word

    def function(self, name, t):
        base = None
        if name == "lg":
            base = Num("10", pos=t.pos)
        elif name == "log":
            if not self.is_op("_"):
                self.fail("log_base", tok=t)
            self.next()
            base = self.tex_argument_or_digit()
        power = self.function_power(t.value if t.value not in STYLES else name)
        arg = self.argument(t.value if t.value not in STYLES else name)
        node = Log(base, arg, pos=t.pos) if base else Func(name, arg, pos=t.pos)
        return Pow(node, power, pos=t.pos) if power else self.no_power(node, t.value)

    def tex_argument_or_digit(self):
        if self.tok.kind == "NUM" and len(self.tok.value) > 1:
            self.fail("index_digits", self.tok.value)
        return self.tex_argument()

    def function_power(self, shown):
        """\\ln^2(x): степень между именем и аргументом."""
        if not self.is_op("^"):
            return None
        caret = self.next()
        power = self.exponent()
        if power == Neg(Num("1")):
            self.fail("func_inverse", shown, tok=caret)
        return power

    def no_power(self, node, shown):
        """\\ln(x)^2 запрещено: это (ln x)^2 или ln(x^2)?"""
        if self.is_op("^"):
            self.fail("func_power", shown)
        return node

    def argument(self, shown):
        if self.tok.kind == "OP" and self.tok.value in CLOSERS:
            return self.group()
        if self.is_op("|") and not self.in_abs:
            return self.absolute()
        if not (self.tok.kind in ("NUM", "SYM") or self.tok.kind == "CMD" and self.tok.value in
                ("frac", "sqrt", "pi")):
            self.fail("func_arg", shown)
        node = self.atom()                         # \ln z, \ln\frac{a}{b}
        if self.starts_factor() or self.is_op("*", "/"):
            self.fail("func_bare", shown)
        return node

    def lambert(self, t, shown):
        """Функция Ламберта; имя уже прочитано, дальше ветвь, степень и аргумент."""
        branch = "W0"
        if self.is_op("_"):
            branch = self.lambert_branch()
        power = self.function_power("mathrm{W}")
        if not (self.tok.kind == "OP" and self.tok.value in CLOSERS):
            self.fail("func_arg", "mathrm{W}")
        node = Func(branch, self.group(), pos=t.pos)
        note = ("note_lambert", (shown,))
        if note not in self.notes:
            self.notes.append(note)
        return Pow(node, power, pos=t.pos) if power else self.no_power(node, "mathrm{W}")

    def lambert_branch(self):
        self.next()
        start = self.i
        values = []
        if self.is_op("{"):
            self.next()
            while not self.is_op("}") and self.tok.kind != "EOF":
                values.append(self.next().value)
        elif self.tok.kind == "NUM":
            values.append(self.tok.value)
        self.next()
        branch = {"0": "W0", "-1": "Wm1"}.get("".join(values))
        if not branch:
            self.fail("lambert_branch", tok=self.tokens[start])
        return branch

    # --- символы -----------------------------------------------------------------------
    def symbol(self):
        t = self.next()
        if t.value == "W" and self.is_op("_") and self.lambert_follows():
            shown = "W_{-1}" if self.tokens[self.i + 1].value == "{" and \
                self.tokens[self.i + 2].value == "-" else "W_0"
            return self.lambert(t, shown)
        return self.variable(t.value + self.index_suffix(), t)

    def lambert_follows(self):
        """W_{-1} - всегда функция; W_0(...) - функция, если параметр W_0 не объявлен."""
        ahead = "".join(x.value for x in self.tokens[self.i:self.i + 5])
        if ahead.startswith("_{-"):
            return True
        if "W_0" in self.names:
            return False
        return ahead.startswith(("_0(", "_{0}(", "_0[", "_{0}[", "_0^", "_{0}^", r"_0\{", r"_{0}\{"))

    def index_suffix(self):
        """Нижний индекс в каноническом виде: '_{\\rm m,0}' -> '_m_0'."""
        if not self.is_op("_"):
            return ""
        self.next()
        return "_" + self.index()

    def index(self):
        t = self.next()
        if t.kind == "NUM":
            if len(t.value) > 1:
                self.fail("index_digits", t.value, tok=t)
            return t.value
        if t.kind == "SYM":
            return t.value
        if t.kind == "CMD" and t.value in STYLES and self.is_op("{"):
            return self.index()
        if not (t.kind == "OP" and t.value == "{"):
            self.fail("index", tok=t)
        parts = []
        while not self.is_op("}"):
            p = self.tok
            if p.kind == "SYM" or p.kind == "NUM" and p.value.isdigit():
                parts.append(self.next().value)
            elif self.is_op(",", "_") and parts and parts[-1] != "_":
                self.next()
                parts.append("_")
            elif self.is_op("{") or p.kind == "CMD" and p.value in STYLES:
                if p.kind == "CMD":
                    self.next()
                if self.is_op("{"):
                    self.depth += 1
                    if self.depth > MAX_DEPTH:
                        self.fail("too_deep")
                    parts.append(self.index())
                    self.depth -= 1
            else:
                self.fail("index")
        if not parts or parts[-1] == "_":
            self.fail("index")
        self.next()
        return "".join(parts)

    def variable(self, raw_name, t):
        name = safe_name(raw_name)
        if name == "z" or name in self.names:
            if name != "z":
                self.reject_function_call(name)
            return Var(name, pos=t.pos)
        if name == "e":
            return Const("e", pos=t.pos)
        if name == "W" and self.is_op("("):
            self.fail("lambert_plain", tok=t)
        self.suggest_backslash(t)
        known = ", ".join(["z", *self.names.values()])
        shown = self.text[t.pos:self.tokens[self.i - 1].pos + 1].strip()
        if shown.startswith("\\") or not shown:
            shown = self.text[t.pos:self.tok.pos].strip()
        self.fail("unknown_symbol", shown, known, tok=t)

    def reject_function_call(self, name):
        """w(z), где w - параметр: скорее всего, имелась в виду функция."""
        ahead = "".join(x.value for x in self.tokens[self.i:self.i + 3])
        if ahead == "(z)":
            self.fail("like_function", self.names[name])

    def suggest_backslash(self, t):
        """'ln(1+z)' или 'Omega_m' без косой черты."""
        if self.text[t.pos] == "\\":
            return
        start = t.pos
        while start > 0 and self.text[start - 1].isascii() and self.text[start - 1].isalpha():
            start -= 1
        rest = self.text[start:]
        words = GREEK | set(ALIASES) | {"sqrt", "frac", "pi", "cdot"}
        found = [w for w in words if len(w) > 1 and rest.startswith(w)]
        if found and self.text[start - 1:start] != "\\":
            self.fail("forgot_backslash", max(found, key=len), tok=Token("SYM", "", start))

    @staticmethod
    def shown(t):
        return "\\" + t.value if t.kind == "CMD" or t.value in GREEK else t.value


def safe_name(name):
    """Имя, пригодное для Python и Cobaya: 'lambda' - ключевое слово, поэтому 'lambda_'."""
    return name + "_" if keyword.iskeyword(name) else name


def parameter_name(raw):
    """'\\Omega_{m}' -> ('Omega_m', '\\Omega_{m}'). Косую черту у греческих букв можно не писать."""
    shown = str(raw).strip().strip("$").strip()
    if not shown:
        raise FormulaError("param_name")
    if shown.split("_")[0].strip() in GREEK | {"pi"}:
        shown = "\\" + shown
    p = Parser(shown)
    t = p.next()
    if t.kind == "SYM":
        if t.value == "W" and p.lambert_follows():
            p.fail("param_reserved", "W_{-1}", tok=t)
        name = t.value + p.index_suffix()
    elif t.kind == "CMD" and t.value in STYLES:
        word = p.styled_word()
        if word in ALIASES or word in LAMBERT_NAMES or word == "e":
            p.fail("param_reserved", shown, tok=t)
        name = word + p.index_suffix()
    elif t.kind == "CMD" and t.value == "pi":
        p.fail("param_reserved", r"\pi", tok=t)
    else:
        p.fail("param_name", tok=t)
    if p.tok.kind != "EOF":
        p.fail("param_name")
    if name == "z":
        p.fail("param_reserved", "z", tok=t)
    if not name.isidentifier():
        p.fail("param_name", tok=t)
    return safe_name(name), shown

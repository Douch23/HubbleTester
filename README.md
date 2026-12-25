# HubbleTester

Проверка космологических моделей H(z) на данных наблюдений. Готовы парсер формул и пробный фит
по космическим хронометрам.

# Парсер формул H(z)

Читает формулу H(z) в LaTeX, показывает, как она понята, и превращает её в быструю функцию numpy.

## Как запустить (Linux или WSL)

Откройте терминал в этой папке и выполните по очереди:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m pytest
jupyter lab try_chronometers.ipynb
```

Если первая команда ругается на `ensurepip`, выполните `sudo apt install python3-venv` и повторите её.
Нужен Python 3.10 или новее.

`python -m pytest` запускает тесты; в конце должно быть написано `passed` и ни одного `failed`.
Последняя команда открывает блокнот: впишите в первую ячейку свою формулу и приоры и выполните ячейки.

## Как пользоваться из кода

```python
import numpy as np
from hubbletester.formula import parse_hubble

f = parse_hubble(r"H_0\sqrt{\Omega_m(1+z)^3 + 1 - \Omega_m}", ["H_0", r"\Omega_m"])
z = np.linspace(0, 2, 50)
values = {"H_0": 70, "Omega_m": 0.3}

f.readback              # LaTeX: как программа поняла формулу
f(z, values)            # H(z)
f.function(1)(z, values)  # первая производная по z; 2, 3 - следующие
f.check(z, values)      # список проблем: где и при каком z формула не определена
```

Имена в `values` смотрите в `f.params`: `\Omega_{m0}` становится `Omega_m0`, `\lambda` становится `lambda_`
(слово `lambda` в Python занято).

## Что можно писать

| Что | Примеры |
|---|---|
| Левая часть (необязательна) | `H(z) = ...`, `H^2(z) = ...` |
| Умножение | `H_0 z`, `2 \cdot z`, `a \times b`, `a*b` |
| Дроби, корни, степени | `\frac{a}{b}`, `\sqrt{x}`, `\sqrt[3]{x}`, `x^{3(1+w)}` |
| Функции | `\exp \ln \lg \log_{10} \sin \cos \tan \cot \sinh \cosh \tanh \coth \arcsin \arccos \arctan` |
| Обратные гиперболические | `\operatorname{arsinh}(x)`, `arcosh`, `artanh` |
| Модуль и числа | `\left\|x\right\|`, `\pi`, `e` (если `e` не объявлен параметром) |
| Ламберт, ветвь W₀ | `\mathrm{W}(x)`, `\mathrm{W}_0(x)`, `W_0(x)` |
| Ламберт, ветвь W₋₁ | `\mathrm{W}_{-1}(x)`, `W_{-1}(x)` |

## Что считается ошибкой, потому что читается двояко

| Запись | Как написать |
|---|---|
| `1/2(1+z)` | `\frac{1}{2}(1+z)` или `\frac{1}{2(1+z)}` |
| `\ln(1+z)^2` | `\ln^2(1+z)` или `\ln((1+z)^2)` |
| `\ln 2z` | `\ln(2z)` |
| `z2` | `z^2`, `z_2` или `2z` |
| `w(z)`, если `w` параметр | `w \cdot z` |
| `W(x)`, если `W` не объявлен | `\mathrm{W}(x)` |

## Чего пока нет

Интегралов, производных, сумм, условий вида «если z < z_t» и формул, где H(z) задана неявно уравнением.

## Устройство

| Файл | Что делает |
|---|---|
| `errors.py` | тексты всех сообщений, русский и английский |
| `lexer.py` | режет строку на числа, буквы, команды |
| `parser.py` | собирает дерево формулы, ловит неоднозначности |
| `nodes.py` | показ формулы, перевод в sympy, прямое вычисление |
| `lambert.py` | вещественные ветви функции Ламберта |
| `model.py` | `parse_hubble` и готовая формула |

# Космические хронометры

Откройте `try_chronometers.ipynb`: там формула, приоры, seed, таблица с результатом и график.
Из кода:

```python
from hubbletester.data import load_chronometers
from hubbletester.formula import parse_hubble
from hubbletester.likelihoods import ChronometerLikelihood
from hubbletester.sampling import FitSettings, quick_fit

f = parse_hubble(r"H_0\sqrt{\Omega_m(1+z)^3 + 1 - \Omega_m}", ["H_0", r"\Omega_m"])
data = load_chronometers("data/cc33.csv", "data/cc33_cov.txt")
result = quick_fit(f, {"H_0": (50, 90), "Omega_m": (0.1, 0.5)}, [ChronometerLikelihood(data)],
                   FitSettings(seed=89889))
print(result.table())
```

## Данные

Файлы лежат в папке `data`. Используя их, сошлитесь на статьи:

- M. Moresco, *Addressing the Hubble tension with cosmic chronometers*,
  [arXiv:2307.09501](https://arxiv.org/abs/2307.09501): подборка измерений.
- M. Moresco, R. Jimenez, L. Verde, A. Cimatti, L. Pozzetti, *Setting the Stage for Cosmic Chronometers. II*,
  ApJ 898, 82 (2020), [arXiv:2003.07362](https://arxiv.org/abs/2003.07362): ковариация.
- Работы с самими измерениями: они указаны в столбце `reference`.

Что в файлах:

- `cc33.csv`: 33 точки из таблицы 1.1 в arXiv:2307.09501, без двух точек z = 0.75.
- `cc33_cov.txt`: ковариация C_ij = δ_ij σ_i² + H_i H_j (a_i a_j + b_i b_j). Здесь σ это `sigma_quoted`,
  a и b это доли ошибки от модели звёздного населения (столбец Odd One Out) и от начальной функции масс (IMF)
  из таблицы 3 в arXiv:2003.07362, линейно интерполированные по z. Вклад звёздной библиотеки не включён.
- В [примерах Moresco](https://gitlab.com/mmoresco/CCcovariance) этот рецепт применён к 15 точкам, и там же
  сказано, что его можно распространить на всю подборку. Здесь он применён ко всем 33 точкам.

Как выбор ковариации меняет H₀ для ΛCDM (приоры 50-90 и 0.1-0.5):

| Ковариация | H₀ |
|---|---|
| эта матрица | 66.8 ± 5.2 |
| корреляции только у 15 точек Moresco | 69.0 ± 4.1 |
| все 33 точки и вклад звёздной библиотеки | 62.6 +7.1 −6.4 |

## Устройство

| Файл | Что делает |
|---|---|
| `data/chronometers.py` | читает таблицу и матрицу, проверяет, что они подходят друг к другу |
| `likelihoods/chronometers.py` | chi2 с полной ковариацией |
| `sampling/quick.py` | пробный фит (emcee) и его настройки, в том числе seed |
| `results/plots.py` | график H(z) с данными |

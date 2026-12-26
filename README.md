# HubbleTester

Проверка космологических моделей H(z) на данных наблюдений. Готовы парсер формул,
пробный фит по космическим хронометрам и полный расчёт через Cobaya (MCMC и PolyChord).

# Установка (Linux или WSL)

Откройте терминал в этой папке.

**1. Системные программы.** Компиляторы собирают PolyChord, OpenMPI позволяет считать на нескольких ядрах.
Команда спросит ваш пароль; при вводе он не виден, это нормально.

```bash
sudo apt update
sudo apt install -y python3-venv build-essential gfortran python3-dev openmpi-bin libopenmpi-dev
```

**2. Окружение и библиотеки.** Если окружение уже есть, создавать его не нужно, только включить (вторая строка).

```bash
python3 -m venv ~/.hubbletester
source ~/.hubbletester/bin/activate
pip install -r requirements.txt
```

**3. PolyChord.** Скачивается с официальной страницы на GitHub и собирается на вашем компьютере.

```bash
python -m hubbletester.install
```

**4. Проверка и запуск.** Тесты идут 1-2 минуты; в конце должно быть `passed` и ни одного `failed`.

```bash
python -m pytest
jupyter lab try_chronometers.ipynb
```

Нужен Python 3.10 или новее. В следующий раз достаточно включить окружение и запустить последнюю команду.

# Парсер формул H(z)

Читает формулу H(z) в LaTeX, показывает, как она понята, и превращает её в быструю функцию numpy.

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
from hubbletester.data import chronometers_33
from hubbletester.formula import parse_hubble
from hubbletester.likelihoods import ChronometerLikelihood
from hubbletester.sampling import FitSettings, quick_fit

f = parse_hubble(r"H_0\sqrt{\Omega_m(1+z)^3 + 1 - \Omega_m}", ["H_0", r"\Omega_m"])
data = chronometers_33()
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
| `sampling/result.py` | результат любой подгонки: интервалы, таблица, предупреждения |
| `results/plots.py` | график H(z) с данными |

# Полный расчёт через Cobaya

```python
from hubbletester.sampling import RunSettings, run_cobaya

result = run_cobaya(f, {"H_0": (50, 90), "Omega_m": (0.1, 0.5)}, ["CC"], "runs/lcdm",
                    RunSettings(sampler="polychord", seed=89889))
print(result.table())
```

`"CC"` это космические хронометры, `"runs/lcdm"` это папка для результатов. Готовый результат в папке не
затирается, пока не указано `overwrite=True`.

| Настройка | Что значит |
|---|---|
| `sampler` | `"mcmc"`: параметры и ошибки. `"polychord"`: ещё и LogZ для сравнения моделей |
| `seed` | начальное число генератора случайных чисел |
| `processes` | сколько ядер занять; если не указано, занимаются все физические ядра |
| `precision` | для MCMC: порог сходимости R-1, по умолчанию 0.003; меньше значит точнее и дольше |
| `live` | для PolyChord: живых точек на параметр, по умолчанию 100; больше значит точнее и дольше |

ΛCDM на хронометрах, seed 89889. «Точный ответ» посчитан суммированием по сетке параметров:

| | H₀ | Ω_m | LogZ |
|---|---|---|---|
| точный ответ | 66.87 +5.31 −5.14 | 0.332 +0.073 −0.061 | −9.76 |
| MCMC, 4 ядра | 66.93 +5.25 −5.28 | 0.332 +0.073 −0.062 | |
| PolyChord, 4 ядра | 67.05 +5.04 −5.25 | 0.333 +0.073 −0.059 | −9.83 ± 0.05 |

## Повторяемость

- **Одно ядро** (`processes=1`): одинаковые настройки, seed и версии программ дают результат, одинаковый до
  последней цифры. Проверено для MCMC и PolyChord.
- **Несколько ядер:** результаты повторного запуска немного различаются, потому что процессы обмениваются
  данными в непредсказуемом порядке. На хронометрах медианы расходились меньше чем на 0.1σ.

## LogZ

Правдоподобие берётся как exp(−chi2/2), без постоянного множителя, как и в данных самой Cobaya. Поэтому отдельное
значение LogZ ничего не говорит: сравнивайте две модели на одних и тех же данных. LogZ зависит от ширины приоров.

## Что лежит в папке расчёта

`run.yaml` это все настройки: формула, приоры, данные, seed. `log.txt` это вывод Cobaya, `chain.*` это цепочки
в её обычном формате, их читает GetDist.

## Устройство

| Файл | Что делает |
|---|---|
| `sampling/cobaya_run.py` | пишет `run.yaml`, запускает Cobaya, читает результат |
| `sampling/components.py` | передаёт Cobaya формулу H(z) и хронометры |
| `sampling/messages.py` | тексты сообщений и проверка настроек |
| `install.py` | установка PolyChord через Cobaya; сюда же добавятся сверхновые и BAO |

## Программы, на которые нужно сослаться

- **Cobaya** 3.6.2: J. Torrado, A. Lewis, [arXiv:2005.05290](https://arxiv.org/abs/2005.05290).
  Условие лицензии: статью с результатами нужно выложить на arXiv не позже отправки в журнал.
- **MCMC в Cobaya**: A. Lewis, S. Bridle, [astro-ph/0205436](https://arxiv.org/abs/astro-ph/0205436);
  A. Lewis, [arXiv:1304.4473](https://arxiv.org/abs/1304.4473).
- **PolyChord**: W. Handley, M. Hobson, A. Lasenby, [arXiv:1502.01856](https://arxiv.org/abs/1502.01856) и
  [arXiv:1506.00171](https://arxiv.org/abs/1506.00171). Лицензия разрешает только некоммерческое использование
  (наука, обучение); его кода в этом репозитории нет.

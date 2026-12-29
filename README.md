<img src="assets/h0-icon.svg" width="96" alt="HubbleTester logo">

English | [Русский](README.RU.md) | [Қазақша](README.KZ.md)

# HubbleTester

HubbleTester tests cosmological models H(z) against observations: cosmic chronometers, Pantheon+SH0ES type Ia supernovae and
BAO from DESI DR2, separately and together. Cobaya computes the parameters (MCMC and PolyChord), and the result is
collected in a PDF report with plots, the transition to accelerated expansion and a comparison with ΛCDM. The report,
plots and messages are available in three languages: Russian, Kazakh and English.

**Using HubbleTester in a paper? Please do two things:**

1. Write in the text: "The calculations were performed with HubbleTester".
2. Cite the required references for the data and software you used: [REFERENCES.md](REFERENCES.md).

# Installation (Windows 10 or 11)

**1. Install WSL**, the Linux that runs inside Windows. Open the Start menu, type `PowerShell`, right-click it and choose
"Run as administrator". Paste this command and press Enter:

```powershell
wsl --install -d Ubuntu
```

Restart the computer if Windows asks for it. Then open **Ubuntu** from the Start menu. The first time it asks you to make up a user
name (small Latin letters) and a password. The password is not shown while you type, this is normal. Remember it, you will need it in the next step.

**2. Install HubbleTester.** Paste this command into the Ubuntu window and press Enter:

```bash
curl -fsSL https://raw.githubusercontent.com/Douch23/HubbleTester/main/install.sh | bash
```

The command installs everything by itself, this takes several minutes and needs the internet. When it asks for a password,
enter the one from step 1. At the end a **HubbleTester** shortcut appears on the desktop and the program opens in your browser.

If you already have Ubuntu in WSL, or you use Ubuntu or Debian without Windows, start with step 2.

# Start

Double-click the **HubbleTester** shortcut on the desktop. A terminal window opens, then the page opens in the browser. Without
the shortcut, the command is `bash ~/HubbleTester/start.sh`. If the page did not open by itself, open the address printed in
the terminal, usually `http://localhost:8765`.

When a new version is released, an **Update** button appears at the top of the page. Your reports and runs are kept.

On the page:

1. Choose the language: RU, KZ or EN.
2. Write the formula H(z) in LaTeX and check how the program understood it. You can name the model: the name goes into the plots,
   tables and report.
3. List the parameters and their ranges. To compare several models, press **+ Add a model to compare** and fill in the next
   one. Choose the data, the method and the accuracy.
4. Choose the folder for the report with the **Browse...** button.
5. Press the big green button **RUN**.

Do not close the terminal window during a run. The report is saved in the folder you chose, at first this is `HubbleTester` on the
desktop. In WSL this is the Windows desktop. Everything runs on your computer, your formulas and results are not sent anywhere. The internet is
needed for installation, and at the start the program asks GitHub whether there is a new version.

**Accuracy**

| Level | MCMC: Gelman-Rubin R−1 below | PolyChord: live points per parameter | What for |
|---|---|---|---|
| High | 0.003 | 100 | publications |
| Medium | 0.01 | 50 | everyday work |
| Low | 0.03 | 25 | a quick try |

## Installing step by step

These steps are for those who work with the notebook or from code. `start.sh` does steps 1-3 by itself.

Open a terminal in the program folder: `cd ~/HubbleTester`.

**1. System programs.** The compilers build PolyChord, and OpenMPI lets the program use several cores. The command asks
for your password; it is not shown while you type, this is normal.

```bash
sudo apt update
sudo apt install -y python3-venv build-essential gfortran python3-dev openmpi-bin libopenmpi-dev
```

**2. Environment and libraries.** If the environment already exists, you only need to activate it (the second line).

```bash
python3 -m venv ~/.hubbletester
source ~/.hubbletester/bin/activate
pip install -r requirements.txt
```

**3. PolyChord and data.** PolyChord is downloaded from its official GitHub page and built on your computer. Cobaya
downloads the supernova and BAO data, they take about 220 MB on disk.

```bash
python -m hubbletester.install
```

**4. Check and start.** The tests take 3-6 minutes; at the end you should see `passed` and no `failed`.

```bash
python -m pytest
jupyter lab hubbletester.ipynb
```

You need Python 3.10 or newer. Next time, just activate the environment and run the last command. The explanations inside
the notebook are in Russian for now; the report, plots and messages follow the language you choose in its first cell.

## Page files

| File | What it does |
|---|---|
| `install.sh` | downloads the program, the command at the top of this page |
| `start.sh` | installs what is missing and starts the program |
| `ui/server.py` | the local server of the page, visible only from this computer |
| `ui/form.py` | checks what was filled in |
| `ui/folders.py` | the window for choosing a folder |
| `ui/job.py`, `ui/worker.py` | the run in a separate process |
| `ui/desktop.py` | the desktop and its shortcut, the browser and folders, including Windows for WSL |
| `ui/update.py` | looks for a new version on GitHub and installs it |
| `ui/page/` | the page itself |

# H(z) formula parser

Reads an H(z) formula in LaTeX, shows how it was understood and turns it into a fast numpy function.

## Use from code

```python
import numpy as np
from hubbletester.formula import parse_hubble

f = parse_hubble(r"H_0\sqrt{\Omega_m(1+z)^3 + 1 - \Omega_m}", ["H_0", r"\Omega_m"])
z = np.linspace(0, 2, 50)
values = {"H_0": 70, "Omega_m": 0.3}

f.readback              # LaTeX: how the program understood the formula
f(z, values)            # H(z)
f.function(1)(z, values)  # first derivative in z; 2, 3 are the next ones
f.check(z, values)      # list of problems: where and at which z the formula is undefined
```

See `f.params` for the names used in `values`: `\Omega_{m0}` becomes `Omega_m0`, and `\lambda` becomes `lambda_` (the word
`lambda` is reserved in Python).

## What you can write

| What | Examples |
|---|---|
| Left-hand side (optional) | `H(z) = ...`, `H^2(z) = ...` |
| Multiplication | `H_0 z`, `2 \cdot z`, `a \times b`, `a*b` |
| Fractions, roots, powers | `\frac{a}{b}`, `\sqrt{x}`, `\sqrt[3]{x}`, `x^{3(1+w)}` |
| Functions | `\exp \ln \lg \log_{10} \sin \cos \tan \cot \sinh \cosh \tanh \coth \arcsin \arccos \arctan` |
| Inverse hyperbolic | `\operatorname{arsinh}(x)`, `arcosh`, `artanh` |
| Absolute value and numbers | `\left\|x\right\|`, `\pi`, `e` (unless `e` is declared as a parameter) |
| Lambert, branch W₀ | `\mathrm{W}(x)`, `\mathrm{W}_0(x)`, `W_0(x)` |
| Lambert, branch W₋₁ | `\mathrm{W}_{-1}(x)`, `W_{-1}(x)` |

## What is an error because it is ambiguous

| Input | Write instead |
|---|---|
| `1/2(1+z)` | `\frac{1}{2}(1+z)` or `\frac{1}{2(1+z)}` |
| `\ln(1+z)^2` | `\ln^2(1+z)` or `\ln((1+z)^2)` |
| `\ln 2z` | `\ln(2z)` |
| `z2` | `z^2`, `z_2` or `2z` |
| `w(z)`, if `w` is a parameter | `w \cdot z` |
| `W(x)`, if `W` is not declared | `\mathrm{W}(x)` |

## What is not supported yet

Integrals, derivatives, sums, conditions such as "if z < z_t", and formulas where H(z) is given implicitly by an equation.

## Files

| File | What it does |
|---|---|
| `errors.py` | an error in the formula and the arrow under its place |
| `lexer.py` | splits the string into numbers, letters and commands |
| `parser.py` | builds the formula tree, catches ambiguities |
| `nodes.py` | shows the formula, converts it to sympy, evaluates it directly |
| `lambert.py` | real branches of the Lambert function |
| `model.py` | `parse_hubble` and the finished formula |

# Cosmic chronometers

33 measurements of H(z). The quick trial fit also uses them; from code:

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

## Data

The files are in the `data` folder. The source of each point is given in the `reference` column, the papers themselves in
[REFERENCES.md](REFERENCES.md).

- `cc33.csv`: 33 points from Table 1.1 of arXiv:2307.09501, without the two points at z = 0.75.
- `cc33_cov.txt`: the covariance C_ij = δ_ij σ_i² + H_i H_j (a_i a_j + b_i b_j). Here σ is `sigma_quoted`, and a and b are
  the fractional errors from the stellar population model (the Odd One Out column) and from the initial mass function
  (IMF) in Table 3 of arXiv:2003.07362, linearly interpolated in z. The stellar library contribution is not included.
- In the [examples by Moresco](https://gitlab.com/mmoresco/CCcovariance) this recipe is applied to 15 points, and it is
  stated there that it can be extended to the whole compilation. Here it is applied to all 33 points.

How the choice of covariance changes H₀ for ΛCDM (priors 50-90 and 0.1-0.5):

| Covariance | H₀ |
|---|---|
| this matrix | 66.8 ± 5.2 |
| correlations only for the 15 points of Moresco | 69.0 ± 4.1 |
| all 33 points and the stellar library contribution | 62.6 +7.1 −6.4 |

## Files

| File | What it does |
|---|---|
| `data/chronometers.py` | reads the table and the matrix, checks that they match |
| `likelihoods/chronometers.py` | chi2 with the full covariance |
| `sampling/quick.py` | the trial fit (emcee) and its settings, including the seed |
| `sampling/result.py` | the result of any fit: intervals, tables, warnings |

# Plots, criteria and the PDF report

```python
from hubbletester.results import make_report, overview
from hubbletester.sampling import run_lcdm

fits = {"SN": one, "joint": joint}          # results of run_cobaya, see the next section
reference = {"SN": run_lcdm(priors, ["SN"], "runs/lcdm_sn", settings),
             "joint": run_lcdm(priors, ["CC", "SN", "BAO"], "runs/lcdm_all", settings)}
print(overview(fits, reference))            # a short text summary
make_report(fits, "reports", reference, language="EN")      # "RU", "KZ" or "EN"
```

Every report goes into a new folder named by date and time, old ones are not overwritten. To get the reports on the
Windows desktop, set `report_folder = "/mnt/c/Users/NAME/Desktop/HubbleTester"` in the notebook. Without `reference` the
report is still made, but without the comparison with ΛCDM.

**What the report folder contains**

| File | What it is |
|---|---|
| `report.pdf` | the full report |
| `figures/*.png` | every plot separately, 600 dots per inch (about 3400 pixels wide) |
| `figures/*.pdf` | the same plots as vector graphics: for journals and LaTeX |
| `captions.txt` | captions of all plots, ready to paste into Word |
| `captions.tex` | ready `figure` blocks with captions for LaTeX |

**What the report contains**

- **Parameters** with ±1σ errors for every run.
- **Transition to accelerated expansion:** the redshift z_t at which q(z_t) = 0, with its ±1σ error. It is shown both in the
  table and on the q(z) plot. If q changes sign several times, the transition from deceleration to acceleration nearest to
  us is taken; it is searched for at 0 < z < 2.5.
- **q(z), j(z), ω_eff(z)** with 68% bands and their values today. The derivatives of H(z) come from the formula, not from
  numerical differences. ω_eff = (2q − 1)/3 describes the total content of a flat Universe, not dark energy alone.
- **The Om(z) diagnostic** with a 68% band and the difference Om(0) − Om(1) with its error. In flat ΛCDM the curve is
  horizontal and equals Ω_m, a slope shows a departure from it. It also works for models with no matter term in the formula.
- **Triangle plots:** one for every run and one with all runs together.
- **Fit to the data:** H(z) with chronometers, μ(z) with supernovae, BAO distances.
- **AIC, BIC, DIC and LogZ** (LogZ only with PolyChord), their differences from ΛCDM and what they mean in words.
- **Settings of the run** and the list of papers to cite, taken from [REFERENCES.md](REFERENCES.md).

**How the criteria are computed**

| Criterion | Formula | Limits |
|---|---|---|
| AIC | χ²_min + 2k | 2, 6, 10 |
| BIC | χ²_min + k ln N | 2, 6, 10 |
| DIC | χ²_min + 2p_D, where p_D = ⟨χ²⟩ − χ²_min | 2, 6, 10 |
| LogZ | computed by PolyChord | 1, 2.5, 5 |

k counts all parameters including Mb and rdrag. The scale 2, 6, 10 was proposed by Kass and Raftery (1995) for BIC, using it
for AIC and DIC is a convention; the scale for LogZ is from [Trotta (2008)](https://arxiv.org/abs/0803.4089). The point
estimate in DIC is the best-fit point, not the mean parameters: with BAO alone, H₀ and r_d lie on a hyperbola, and their
means do not fall on it.

## Comparing several models

You can add up to five models on the page. The program computes them on the same data and writes a joint report,
`comparison.pdf`: differences in AIC, BIC, DIC and LogZ with a verdict in words, the parameters and the transition to
acceleration side by side, joint plots of q(z), j(z), ω_eff(z) and Om(z), joint triangle plots, H(z), supernovae and BAO. The
reference is flat ΛCDM or, if it was not computed, the first model. The usual report on each model is in a separate folder
next to it. From code:

```python
from hubbletester.results import make_comparison

make_comparison({"wCDM": fits_w, "CPL": fits_cpl}, "reports", reference=lcdm)   # dictionaries {data: result}, as above
```

LogZ depends on the priors, so give the shared parameters the same ranges in all models. If they differ, the report warns
about it.

## Files

| File | What it does |
|---|---|
| `results/kinematics.py` | q(z), j(z), ω_eff(z), Om(z) and the transition redshift |
| `results/criteria.py` | the criteria and their interpretation |
| `results/plots.py` | all plots |
| `results/figures.py` | saves the plots in high resolution and their captions |
| `results/comparison.py` | comparison of several models |
| `results/report.py` | the report folder and the PDF itself |
| `results/overview.py` | the short text summary |
| `results/tables.py` | the tables, the same for the PDF and the page |
| `results/references.py` | takes the needed papers from `REFERENCES.md` (or `.RU.md`, `.KZ.md`) |
| `results/text.py` | rounding of numbers and parameter names |

# Languages and texts

The language is chosen in the first cell of the notebook: `language = "RU"`, `"KZ"` or `"EN"`. From code:

```python
from hubbletester.texts import set_language
set_language("EN")
```

All texts are plain text files in the `texts` folder, with the three languages side by side. You can edit them in any
editor, no programming is needed:

| File | What is in it |
|---|---|
| `texts/report.txt` | the report, labels on the plots, figure captions, short summaries |
| `texts/messages.txt` | error messages and warnings |
| `texts/interface.txt` | the page in the browser |

```
[plot.model_median]
RU: модель, медиана
KZ: модель, медиана
EN: model, median
```

Change only the text after `RU:`, `KZ:` and `EN:`. Leave placeholders such as `{data}` and formulas between `$` signs as they
are. After editing, check the files; the command shows if anything is missing:

```bash
python -m hubbletester.texts
```

The notes in the reference list are kept separately: `REFERENCES.md`, `REFERENCES.RU.md`, `REFERENCES.KZ.md`.

# Full run with Cobaya

```python
from hubbletester.sampling import RunSettings, compare, run_cobaya

priors = {"H_0": (50, 90), "Omega_m": (0.1, 0.5)}
settings = RunSettings(sampler="polychord", seed=89889)
one = run_cobaya(f, priors, ["SN"], "runs/sn", settings)                    # one data set
joint = run_cobaya(f, priors, ["CC", "SN", "BAO"], "runs/all", settings)    # all together
print(joint.table())
print(compare({"SN": one, "joint": joint}))
```

`"runs/sn"` and `"runs/all"` are the folders for the results. A finished result in a folder is not overwritten unless you set
`overwrite=True`.

| Data set | What it is | Points | Extra parameter |
|---|---|---|---|
| `"CC"` | cosmic chronometers | 33 | none |
| `"SN"` | Pantheon+ type Ia supernovae with SH0ES Cepheids | 1657 | `Mb`: absolute magnitude, prior from −20 to −18 |
| `"BAO"` | DESI DR2, all tracers | 13 | `rdrag`: sound horizon r_d in Mpc, prior from 100 to 200 |

The data sets can be combined in any way. The priors of the extra parameters are changed like this:
`run_cobaya(..., nuisance={"rdrag": (140, 150)})`.

**What to know about the data**

- **The Universe is assumed to be flat.** Supernovae and BAO measure distances, and the program obtains them as an integral
  of 1/H(z). If the formula contains curvature Ω_k, the distances will be wrong; this does not affect chronometers.
- **BAO alone do not measure H₀ and r_d separately**, only the product H(0)·r_d. It is printed on its own line, and the
  intervals of H₀ and r_d in such a run simply repeat the priors. Together with CC or SN both are determined.
- **Supernovae:** the file has 1701 points, 1657 are used: all with z > 0.01 and 77 points in Cepheid host galaxies. Here
  H₀ is set by the SH0ES Cepheids.

| Setting | What it means |
|---|---|
| `sampler` | `"mcmc"`: parameters and errors. `"polychord"`: also LogZ for comparing models |
| `seed` | the starting number of the random number generator |
| `processes` | how many cores to use; if not set, all physical cores are used |
| `precision` | for MCMC: the convergence threshold R-1, 0.003 by default; smaller means more precise and slower |
| `live` | for PolyChord: live points per parameter, 100 by default; larger means more precise and slower |

ΛCDM, priors as in the example, seed 89889, 4 cores:

| Data | H₀ | Ω_m | H(0)·r_d, km/s | LogZ | MCMC | PolyChord |
|---|---|---|---|---|---|---|
| CC | 66.9 ± 5.2 | 0.333 +0.072 −0.060 | | −9.82 ± 0.05 | 6 s | 5 s |
| SN | 73.5 ± 1.0 | 0.332 ± 0.018 | | −735.95 ± 0.16 | 1 min | 2 min |
| BAO | not determined | 0.298 ± 0.009 | 10153 ± 75 | −12.66 ± 0.13 | 1 min | 1 min |
| CC+SN+BAO | 73.3 ± 1.0 | 0.303 ± 0.008 | 10112 ± 67 | −756.70 ± 0.18 | 2 min | 7 min |

The parameters in the table are from MCMC and LogZ is from PolyChord; the parameters of the two agree within 0.15σ. In the
joint run M_B = −19.26 ± 0.03 and r_d = 137.9 ± 1.9 Mpc.

What it was checked against:

- **CC:** a sum over a parameter grid gives H₀ = 66.87 +5.31 −5.14, Ω_m = 0.332 +0.073 −0.061, LogZ = −9.76.
- **SN:** [arXiv:2202.04077](https://arxiv.org/abs/2202.04077) has H₀ = 73.6 ± 1.1, Ω_m = 0.334 ± 0.018.
- **BAO:** [arXiv:2503.14738](https://arxiv.org/abs/2503.14738) has Ω_m = 0.2975 ± 0.0086, H₀·r_d = 10154 ± 73 km/s.
  A sum over a grid gives LogZ = −12.65.

A model with constant w instead of Λ (prior on w from −2 to 0) also agrees with the papers:

| Data | Here, PolyChord | In the paper |
|---|---|---|
| SN | w = −0.91 +0.14 −0.17, Ω_m = 0.298 +0.063 −0.072 | [w = −0.90 ± 0.14, Ω_m = 0.309 +0.063 −0.069](https://arxiv.org/abs/2202.04077) |
| BAO | w = −0.918 +0.077 −0.073, Ω_m = 0.297 ± 0.009 | [w = −0.916 ± 0.078, Ω_m = 0.2969 ± 0.0089](https://arxiv.org/abs/2503.14738) |

## Reproducibility

- **One core** (`processes=1`): the same settings, seed and software versions give a result that is identical to the last
  digit. Checked for MCMC and PolyChord.
- **Several cores:** repeated runs differ slightly, because the processes exchange data in an unpredictable order. With
  chronometers the medians differed by less than 0.1σ.

## LogZ

The likelihood is taken as exp(−chi2/2), without a constant factor, as in Cobaya's own data. So a single LogZ value says
nothing by itself: compare two models on the same data. LogZ depends on the width of the priors.

## What the run folder contains

`run.yaml` holds all settings: formula, priors, data, seed. `log.txt` is the output of Cobaya, and `chain.*` are the chains in
its usual format, which GetDist can read.

## Files

| File | What it does |
|---|---|
| `sampling/cobaya_run.py` | writes `run.yaml`, starts Cobaya, reads the result |
| `sampling/lcdm.py` | the same run for ΛCDM, to have something to compare with |
| `sampling/components.py` | passes H(z), distances and chronometers to Cobaya |
| `sampling/messages.py` | errors and checks of the settings |
| `install.py` | installs PolyChord and the SN and BAO data through Cobaya |

# Ideas and bugs

Write to [godauren@gmail.com](mailto:godauren@gmail.com). For a bug, please attach the text of the error and your formula. The code in this repository is
changed only by the author.

# Authors

Dauren Rakhatov: idea, development, maintenance and first tests. The work was done together with Claude (Anthropic).
[ORCID 0000-0002-5318-2990](https://orcid.org/0000-0002-5318-2990)

# License

HubbleTester is free, under the [BSD 3-Clause](LICENSE) license. Citing it is a request, not a license condition. Data and
other programs have their own terms, see [REFERENCES.md](REFERENCES.md). PolyChord, for example, is only for non-commercial use.

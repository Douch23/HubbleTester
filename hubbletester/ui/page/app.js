// Страница HubbleTester. Все вычисления идут в Python, здесь только форма, ход расчета и показ результатов.
"use strict";

const EXAMPLES = {
  "ΛCDM": {
    formula: String.raw`H_0 \sqrt{\Omega_m (1+z)^3 + 1 - \Omega_m}`,
    parameters: [["H_0", "50", "90"], [String.raw`\Omega_m`, "0.1", "0.5"]],
  },
  "wCDM": {
    formula: String.raw`H_0 \sqrt{\Omega_m (1+z)^3 + (1 - \Omega_m)(1+z)^{3(1+w)}}`,
    parameters: [["H_0", "50", "90"], [String.raw`\Omega_m`, "0.1", "0.5"], ["w", "-2", "0"]],
  },
  "w₀wₐCDM": {
    formula: String.raw`H_0 \sqrt{\Omega_m (1+z)^3 + (1 - \Omega_m)(1+z)^{3(1+w_0+w_a)} \exp(-\frac{3 w_a z}{1+z})}`,
    parameters: [["H_0", "50", "90"], [String.raw`\Omega_m`, "0.1", "0.5"], ["w_0", "-3", "1"], ["w_a", "-3", "2"]],
  },
};
const HTML_LANGUAGE = {RU: "ru", KZ: "kk", EN: "en"};       // коды ISO 639 для браузера и экранных дикторов
const SAVED = "hubbletester";

const $ = id => document.getElementById(id);
let page, language, state = {status: "none"};

// --- помощники ---
function make(tag, options = {}, ...children) {
  const node = Object.assign(document.createElement(tag), options);
  node.append(...children);
  return node;
}

// имя текста из interface.txt без "ui."; подставленные значения показываются как есть, без разметки
function text(name, values = {}) {
  const safe = value => make("i", {textContent: value}).innerHTML;
  return page.texts[name][language].replace(/\{(\w+)\}/g, (all, key) => key in values ? safe(values[key]) : all);
}

async function ask(path, data) {
  const options = data && {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)};
  let answer;
  try {
    answer = await fetch("/api/" + path, options);
  } catch (error) {
    $("connection").hidden = false;
    throw error;
  }
  $("connection").hidden = true;
  if (!answer.ok) throw new Error(`${path}: ${answer.status}`);
  return answer.json();
}

// --- язык ---
function translatePage(root) {
  for (const node of root.querySelectorAll("[data-text]")) node.innerHTML = text(node.dataset.text);
  for (const node of root.querySelectorAll("[data-label]")) {
    node.setAttribute("aria-label", make("i", {innerHTML: text(node.dataset.label)}).textContent);
  }
}

function setLanguage(chosen) {
  language = chosen;
  document.documentElement.lang = HTML_LANGUAGE[language];
  translatePage(document);
  $("folder_name").placeholder = $("folder_name").getAttribute("aria-label");
  for (const button of $("languages").children) button.setAttribute("aria-pressed", button.lang === HTML_LANGUAGE[language]);
  $("cores_help").innerHTML = text("cores_help", {count: page.cores});
  $("add_model_help").innerHTML = text("add_model_help", {count: page.max_models});
  showLevels();
  showProblems([]);
  showModels();
  models().forEach(checkFormula);
  showState();
  showUpdate();
  save();
}

// --- форма ---
// Модели: каждая это копия заготовки из index.html. У узла модели есть checked: ответ программы о ее формуле
const models = () => [...$("models").children];
const inside = (model, key) => model.querySelector(`[data-key=${key}]`);
const parameterRows = model => [...model.querySelector(".rows").children];

function addModel(data) {
  const model = $("model").content.firstElementChild.cloneNode(true);
  model.checked = {};
  for (const [name, example] of Object.entries(EXAMPLES)) {
    const button = make("button", {type: "button", className: "plain", textContent: name});
    button.onclick = () => {
      fillModel(model, {model: name, formula: example.formula, parameters: asRows(example.parameters)});
      changed(model);
    };
    model.querySelector(".buttons").append(button);
  }
  model.querySelector(".add").onclick = () => { addParameter(model).querySelector("input").focus(); };
  model.querySelector(".remove_model").onclick = () => { model.remove(); showModels(); changed(); };
  model.addEventListener("input", () => changed(model));
  $("models").append(model);
  translatePage(model);
  fillModel(model, data);
  return model;
}

function fillModel(model, data) {
  inside(model, "model").value = data.model;
  inside(model, "formula").value = data.formula;
  model.querySelector(".rows").replaceChildren();
  for (const row of data.parameters) addParameter(model, row.name, row.low, row.high);
}

// Номера и кнопки «Убрать» нужны, только когда моделей несколько
function showModels() {
  const all = models();
  all.forEach((model, i) => {
    model.querySelector(".number").innerHTML = all.length > 1 ? text("model_number", {number: i + 1}) + ". " : "";
    model.querySelector(".remove_model").hidden = all.length === 1;
  });
  $("add_model").disabled = all.length >= page.max_models;
}

function addParameter(model, name = "", low = "", high = "") {
  const row = make("div", {className: "parameter"});
  for (const [key, value, label] of [["name", name, "name"], ["low", low, "from"], ["high", high, "to"]]) {
    const input = make("input", {value, spellcheck: false});
    input.dataset.key = key;
    input.dataset.label = label;
    input.setAttribute("aria-label", text(label));
    row.append(input);
  }
  const remove = make("button", {type: "button", className: "remove", textContent: "×"});
  remove.dataset.label = "remove";
  remove.setAttribute("aria-label", text("remove"));
  remove.onclick = () => { row.remove(); changed(model); };
  row.append(remove);
  model.querySelector(".rows").append(row);
  return row;
}

function readModel(model) {
  return {
    model: inside(model, "model").value,
    formula: inside(model, "formula").value,
    parameters: parameterRows(model).map(row =>
      Object.fromEntries([...row.querySelectorAll("input")].map(input => [input.dataset.key, input.value]))),
  };
}

const chosen = name => [...document.querySelectorAll(`input[name=${name}]:checked`)].map(input => input.value);

function readForm() {
  const value = id => $(id).value;
  return {
    language,
    models: models().map(readModel),
    datasets: chosen("datasets"),
    separate: $("separate").checked,
    joint: $("joint").checked,
    lcdm: $("lcdm").checked,
    sampler: chosen("sampler")[0],
    accuracy: chosen("accuracy")[0],
    seed: value("seed"),
    processes: value("processes"),
    nuisance: {Mb: [value("Mb_low"), value("Mb_high")], rdrag: [value("rdrag_low"), value("rdrag_high")]},
    folder: value("folder"),
  };
}

function fillForm(data) {
  $("models").replaceChildren();
  data.models.forEach(addModel);
  showModels();
  for (const name of ["datasets", "sampler", "accuracy"]) {
    for (const input of document.querySelectorAll(`input[name=${name}]`)) input.checked = data[name].includes(input.value);
  }
  for (const id of ["separate", "joint", "lcdm"]) $(id).checked = data[id];
  for (const id of ["seed", "processes", "folder"]) $(id).value = data[id];
  for (const [name, limits] of Object.entries(data.nuisance)) {
    [$(name + "_low").value, $(name + "_high").value] = limits;
  }
}

const asRows = parameters => parameters.map(([name, low, high]) => ({name, low, high}));

function firstForm() {
  const example = EXAMPLES["ΛCDM"];
  return {
    models: [{model: "ΛCDM", formula: example.formula, parameters: asRows(example.parameters)}], datasets: ["CC", "SN", "BAO"], separate: true,
    joint: true, lcdm: true, sampler: "mcmc", accuracy: "medium", seed: "89889", processes: String(page.cores),
    nuisance: page.nuisance, folder: page.folder,
  };
}

function save() {
  localStorage.setItem(SAVED, JSON.stringify(readForm()));
}

// model: в какой модели изменилась формула или параметры; ничего, если изменились другие настройки
function changed(model) {
  save();
  showProblems([]);
  showLevels();
  if (!model) return;
  clearTimeout(model.timer);
  model.timer = setTimeout(() => checkFormula(model), 350);
}

// Рядом с каждым уровнем точности видно, что он значит для выбранного метода
function showLevels() {
  const mcmc = chosen("sampler")[0] === "mcmc";
  for (const card of $("accuracy").children) {
    const level = page.accuracy[card.querySelector("input")?.value];
    if (level) card.querySelector(".level").innerHTML = mcmc
      ? text("gelman_rubin", {value: level.precision}) : text("live_points", {value: level.live});
  }
  const all = models(), found = all.some(model => model.checked.is_lcdm);
  $("lcdm_help").innerHTML = text(!found ? "lcdm_help" : all.length > 1 ? "has_lcdm" : "is_lcdm");
}

// --- как программа поняла формулу ---
async function checkFormula(model) {
  const number = model.number = (model.number || 0) + 1;
  const {formula, parameters} = readModel(model);
  const answer = await ask("formula", {language, formula, parameters});
  if (number !== model.number) return;                // пока ждали ответ, формулу снова изменили
  const checked = model.checked = answer;
  showLevels();
  const box = model.querySelector(".readback"), wrong = checked.error || checked.errors;
  box.classList.toggle("bad", Boolean(wrong));
  if (!wrong) {
    box.replaceChildren(make("p", {innerHTML: text("readback")}), checked.picture
      ? make("img", {className: "formula", src: checked.picture, alt: checked.readback})
      : make("pre", {textContent: checked.readback}));
    if (checked.at_zero) box.append(make("p", {innerHTML: text("at_zero", {value: checked.at_zero})}));
    for (const note of checked.notes) box.append(make("p", {textContent: note}));
    return;
  }
  box.replaceChildren(...(checked.error ? [checked.error] : checked.errors.map(item => item.message))
    .map(message => make("p", {textContent: message})));
  if (checked.position !== undefined && checked.position !== null) {
    const place = checked.position;
    box.append(make("pre", {}, checked.text.slice(0, place), make("mark", {textContent: checked.text[place] || " "}),
      checked.text.slice(place + 1)));
  }
  if (checked.symbol) {
    const button = make("button", {type: "button", className: "plain", innerHTML: text("add_symbol", {name: checked.symbol})});
    button.onclick = () => {
      const empty = parameterRows(model).find(row => !row.querySelector("input").value.trim());
      const row = empty || addParameter(model);
      row.children[0].value = checked.symbol;
      row.children[1].focus();
      changed(model);
    };
    box.append(button);
  }
}

// --- ошибки заполнения ---
function field(name) {
  // сервер считает модели и строки по порядку, как они стоят на странице
  const [kind, index, what, row, key] = name.split(":");
  if (kind === "model") {
    const model = models()[index];
    if (what === "parameter") return parameterRows(model)[row]?.querySelector(`[data-key=${key}]`);
    return what === "parameters" ? model.querySelector(".parameters") : inside(model, what === "name" ? "model" : what);
  }
  return document.querySelector(`[data-field="${name}"]`);
}

function showProblems(found) {
  for (const node of document.querySelectorAll("#form .message")) node.remove();
  for (const node of document.querySelectorAll("#form .wrong")) node.classList.remove("wrong");
  $("problems").hidden = !found.length;
  if (!found.length) return;
  const lines = new Set();
  for (const {field: name, message} of found) {
    const node = field(name);
    // в списке над кнопкой видно, о каком месте страницы речь: имя параметра или заголовок раздела
    const number = node?.closest(".model")?.querySelector(".number").textContent || "";
    const place = node && number + (node.closest(".parameter")?.querySelector("input").value
      || node.closest(".setting")?.firstElementChild.textContent || (node.closest(".model") ? text("formula") : node.closest("section").querySelector("h2")?.textContent || ""));
    const full = place ? `${place}: ${message}` : message;
    const repeated = lines.has(full);
    lines.add(full);
    if (!node) continue;
    node.classList.add("wrong");
    if (repeated) continue;
    const line = make("p", {className: "message", textContent: message});
    const row = node.closest(".parameter, .range, .folder_row");
    if (row) row.after(line);
    else if (node.matches("input, textarea")) node.after(line);
    else node.append(line);
    if (node.closest("#more")) $("more").open = true;
  }
  $("problems").replaceChildren(make("b", {innerHTML: text("fix")}),
    make("ul", {}, ...[...lines].map(line => make("li", {textContent: line}))));
  (field(found[0].field) || $("problems")).scrollIntoView({block: "center", behavior: "smooth"});
}

// --- расчет ---
async function start(event) {
  event.preventDefault();
  $("start").disabled = true;
  try {
    const answer = await ask("start", readForm());
    showProblems(answer.errors || []);
    if (answer.errors) return;
    state = answer;
    showState();
    $("progress").scrollIntoView({behavior: "smooth"});
    watch();
  } finally {
    $("start").disabled = state.status === "running";
  }
}

async function watch() {
  clearTimeout(watch.timer);
  try {
    state = await ask("state");
    showState();
  } catch { /* об этом уже говорит полоса внизу страницы; ждем, пока программа вернется */ }
  if (state.status === "running") watch.timer = setTimeout(watch, 1000);
}

function duration(seconds) {
  seconds = Math.max(0, Math.round(seconds));
  return seconds < 60 ? text("seconds", {seconds})
    : text("minutes", {minutes: Math.floor(seconds / 60), seconds: seconds % 60});
}

function showStep(step) {
  const row = make("li", {className: step.status}, make("span", step.kind === "model" && step.name
    ? {textContent: `${step.label}: ${step.name}`} : {innerHTML: text("step_" + step.kind, {label: step.label})}));
  if (step.kind === "quick" && state.settings.models.length > 1) row.lastChild.append(`: ${step.name}`);
  if (step.started) {
    const seconds = step.status === "running" ? state.now - step.started : step.seconds;
    row.append(make("span", {innerHTML: seconds === undefined ? "" : duration(seconds)}));
  }
  if (step.convergence) {
    const target = page.accuracy[state.settings.accuracy].precision;
    row.append(make("small", {innerHTML: text("convergence", {value: Number(step.convergence.toPrecision(2)), target})}));
  }
  if (step.error) row.append(make("p", {className: "message", textContent: step.error[language]}));
  return row;
}

function table(rows) {
  // строка из одной ячейки это подзаголовок на всю ширину
  const line = (cells, tag) => cells.length === 1 && rows[0].length > 1
    ? make("tr", {className: "group"}, make("th", {innerHTML: cells[0], colSpan: rows[0].length}))
    : make("tr", {}, ...cells.map(cell => make(tag, {innerHTML: cell})));
  return make("div", {className: "scroll"}, make("table", {},
    make("thead", {}, line(rows[0], "th")), make("tbody", {}, ...rows.slice(1).map(row => line(row, "td")))));
}

// path: файл внутри папки отчета, например "1_wCDM/figures/q"
const reportFile = path => `/report/${state.job}/` + path.split("/").map(encodeURIComponent).join("/");

function showFigure(item) {
  const file = kind => reportFile(item.name) + "." + kind;
  const link = kind => make("a", {href: file(kind), target: "_blank", textContent: kind.toUpperCase()});
  const copy = make("button", {type: "button", className: "plain", innerHTML: text("copy_caption")});
  copy.onclick = async () => {
    await navigator.clipboard.writeText(item.text);
    copy.innerHTML = text("copied");
    setTimeout(() => { copy.innerHTML = text("copy_caption"); }, 2000);
  };
  return make("figure", {},
    make("img", {src: `/job/${state.job}/` + item.figure.split("/").map(encodeURIComponent).join("/"), alt: item.text, loading: "lazy"}),
    make("figcaption", {}, make("b", {textContent: item.number}), " ", make("span", {innerHTML: item.caption})),
    make("div", {className: "files"}, link("png"), link("pdf"), copy));
}

function showState() {
  const running = state.status === "running";
  $("start").disabled = running;
  $("start").innerHTML = text(running ? "running" : "start");
  $("stop").hidden = !running;
  if (!showState.sure) $("stop").innerHTML = text("stop");
  document.title = (running ? "… " : state.status === "done" ? "✓ " : "") + "HubbleTester";
  $("progress").hidden = state.status === "none";
  if (state.status === "none") return;

  $("progress_help").hidden = !running;
  $("steps").replaceChildren(...state.steps.map(showStep));
  const failure = {failed: state.error?.[language] || text("failed"), stopped: text("stopped")}[state.status];
  $("failure").hidden = !failure;
  $("failure").textContent = failure || "";

  // остальное перерисовывается, только когда изменилось: иначе каждую секунду прыгала бы прокрутка
  const drawn = [state.job, language, state.quick?.[language].length, state.result?.folder].join();
  if (drawn === showState.drawn) return;
  showState.drawn = drawn;
  const quick = !state.result && state.quick?.[language];
  $("quick").replaceChildren(...(quick?.length ? [make("h3", {innerHTML: text("quick_result")}),
    ...quick.flatMap(item => [...(quick.length > 1 ? [make("h4", {textContent: item.name})] : []), table(item.rows),
      make("img", {src: `/job/${state.job}/${item.picture}`, alt: ""})])] : []));
  $("results").hidden = !state.result;
  if (state.result) showResult(state.result);
}

function showResult(result) {
  $("other_language").hidden = result.language === language;
  $("open_report").href = reportFile(result.reports[0].path + result.reports[0].file);
  $("saved_folder").textContent = result.shown_folder;
  // первым идет главный отчет; при сравнении отчеты о каждой модели свернуты под ним
  $("contents").replaceChildren(...result.reports.map((report, i) => i === 0
    ? make("div", {}, ...(report.title ? [make("h3", {innerHTML: report.title})] : []), ...reportContents(report))
    : make("details", {}, make("summary", {innerHTML: report.title}),
      make("a", {href: reportFile(report.path + report.file), target: "_blank", innerHTML: text("open_report")}),
      ...reportContents(report))));
}

function reportContents(report) {
  const out = [];
  if (report.warnings.length) {
    const list = make("ul", {}, ...report.warnings.map(item => make("li", {innerHTML: item})));
    // длинный список свернут, чтобы не заслонял результаты
    out.push(make("div", {className: "alert"}, report.warnings.length < 5 ? list
      : make("details", {}, make("summary", {innerHTML: text("warnings", {count: report.warnings.length})}), list)));
  }
  for (const section of report.sections) {
    out.push(make("h3", {innerHTML: section.title}));
    for (const item of section.items) {
      out.push(item.table ? table(item.table) : item.figure ? showFigure(item) : make("p", {innerHTML: item.note}));
    }
  }
  return out;
}

// остановка в два нажатия: случайный щелчок не должен стоить часа расчета
async function stop() {
  if (!showState.sure) {
    $("stop").innerHTML = text("stop_sure");
    showState.sure = setTimeout(() => { showState.sure = 0; $("stop").innerHTML = text("stop"); }, 4000);
    return;
  }
  clearTimeout(showState.sure);
  showState.sure = 0;
  $("stop").disabled = true;
  try {
    state = await ask("stop", {});
    showState();
  } finally {
    $("stop").disabled = false;
  }
}

async function translate() {
  $("translate").disabled = true;
  try {
    await ask("translate", {language});
    await watch();
  } finally {
    $("translate").disabled = false;
  }
}

// --- выбор папки ---
async function openFolder(path, extra = {}) {
  const answer = await ask("folders", {language, path, ...extra});
  $("folder_problem").textContent = answer.error || "";
  if (answer.error) return;
  openFolder.now = answer;
  $("folder_path").textContent = answer.path || text("computer");
  $("folder_up").disabled = answer.parent === null;
  $("folder_choose").disabled = $("folder_name").disabled = !answer.path;
  $("folder_name").value = "";
  const rows = items => items.map(item => {
    const button = make("button", {type: "button", textContent: item.text ? text(item.text) : item.name});
    button.onclick = () => openFolder(item.path);
    return make("li", {}, button);
  });
  $("folder_places").replaceChildren(...rows(answer.places));
  $("folder_list").replaceChildren(...(answer.folders.length ? rows(answer.folders)
    : [make("li", {className: "help", innerHTML: text("no_folders")})]));
  $("folder_list").scrollTop = 0;
}

async function browse() {
  $("browse").disabled = true;
  try {
    await openFolder($("folder").value.trim() || page.folder);
    if ($("folder_problem").textContent) await openFolder(page.folder);
    $("folders").showModal();
  } finally {
    $("browse").disabled = false;
  }
}

function chooseFolder() {
  $("folder").value = openFolder.now.path;
  $("folders").close();
  changed();
}

// --- новая версия ---
async function lookForUpdate() {
  const {version} = await ask("new_version");
  if (!version) return;
  $("new_version").dataset.version = version;
  showUpdate();
}

function showUpdate(problem = "") {
  const {version} = $("new_version").dataset;
  $("new_version").hidden = !version;
  if (!version) return;
  $("new_version_text").innerHTML = text("new_version", {version});
  $("new_version_problem").textContent = problem;
}

async function update() {
  $("update").disabled = true;
  try {
    const answer = await ask("update", {language});
    if (answer.error) return showUpdate(answer.error);
  } finally {
    $("update").disabled = false;
  }
  // программа закрылась, чтобы обновиться: ждем, пока она ответит снова, и открываем новую страницу
  $("updating").hidden = false;
  for (let back = false; !back;) {
    await new Promise(done => setTimeout(done, 1500));
    back = await fetch("/api/name").then(answer => answer.ok, () => false);
  }
  location.reload();
}

// --- начало ---
async function begin() {
  page = await ask("start_page");
  state = await ask("state");
  for (const [code, name] of Object.entries(page.languages)) {
    const button = make("button", {type: "button", textContent: code, title: name, lang: HTML_LANGUAGE[code]});
    button.onclick = () => setLanguage(code);
    $("languages").append(button);
  }
  const saved = JSON.parse(localStorage.getItem(SAVED) || "null");
  if (saved && !saved.models) {       // настройки, которые запомнила версия 1
    saved.models = [{model: saved.model || "", formula: saved.formula, parameters: saved.parameters}];
  }
  const guess = {ru: "RU", kk: "KZ"}[navigator.language.slice(0, 2)] || "EN";
  language = saved?.language || guess;
  fillForm({...firstForm(), ...saved});
  setLanguage(language);
  $("form").addEventListener("input", event => { if (!event.target.closest(".model")) changed(); });
  $("form").addEventListener("submit", start);
  // Enter в поле не должен случайно запускать долгий расчет
  $("form").addEventListener("keydown", event => { if (event.key === "Enter" && event.target.matches("input")) event.preventDefault(); });
  $("add_model").onclick = () => {
    const model = addModel({model: "", formula: "", parameters: asRows([["", "", ""]])});
    showModels();
    changed(model);
    model.scrollIntoView({behavior: "smooth"});
  };
  $("stop").onclick = stop;
  $("translate").onclick = translate;
  $("open_folder").onclick = () => ask("open_folder", {});
  $("browse").onclick = browse;
  $("folder_up").onclick = () => openFolder(openFolder.now.parent);
  $("folder_choose").onclick = chooseFolder;
  $("folder_cancel").onclick = () => $("folders").close();
  $("new_folder").onsubmit = event => {
    event.preventDefault();
    openFolder(openFolder.now.path, {name: $("folder_name").value});
  };
  $("update").onclick = update;
  if (state.status === "running") watch();
  lookForUpdate();
}

begin();

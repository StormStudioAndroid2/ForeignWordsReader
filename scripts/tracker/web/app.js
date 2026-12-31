"use strict";

const $ = selector => document.querySelector(selector);
const panel = $("#panel");
const workspace = $("#workspace");
const search = $("#query");
const attention = $("#attention");
const statuses = {backlog: "Бэклог", active: "В работе", review: "На проверке", done: "Готово"};
const stages = {design: "Проектирование", approval: "Ждёт согласования", implementation: "Реализация", revision: "Доработка"};
const headings = {board: "Задачи", features: "Функции", history: "История"};
const priorities = {P0: "Срочный", P1: "Высокий", P2: "Обычный", P3: "Низкий"};
const labels = {
  title: "Заголовок", size: "Размер", priority: "Приоритет", domain: "Область проекта",
  description: "Описание", criteria: "Критерии готовности", plan: "Предложенное решение",
  feature_id: "Функция", kind: "Тип задачи", platforms: "Платформы", links: "Ссылки",
  dependencies: "Зависимости", progress: "Последний шаг", blocker: "Что мешает",
  comment: "Комментарий", result: "Результат", checks: "Проверки", skipped: "Пропущенные проверки",
  assignee: "Исполнитель", status: "Статус", stage: "Этап"
};
const actions = {
  create: "Создана задача", import: "Импорт задачи", edit: "Правки карточки", claim: "Задача назначена",
  release: "Возврат в бэклог", approve: "Решение согласовано", revise: "Запрошены уточнения",
  propose: "Предложено решение", progress: "Обновление хода работы", submit: "Передано на проверку",
  return: "Возврат на доработку", accept: "Результат принят"
};

let state = {tasks: [], drafts: [], features: []};
let view = "board";
let snapshot = "";
let opened = null;
let saving = false;
let refreshId = 0;
let messageTimer;

// All API strings go through text nodes, including titles, agent reports and comments.
function el(tag, attrs, ...items) {
  const node = document.createElement(tag);
  for (const [k,v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null) node.setAttribute(k, v);
  }
  node.append(...items.flat().filter(x => x !== undefined && x !== null && x !== false));
  return node;
}
const text = (cls, ...items) => el("span", {class: cls}, ...items);
const block = (cls, ...items) => el("div", {class: cls}, ...items);
const button = (label, handler, cls="btn") => el("button", {type:"button", class:cls, onclick:handler}, label);
const badge = (value, cls="") => text("badge " + cls, value);
const code = id => text("code", id);
const taskById = id => state.tasks.find(t => t.id === id);
const featureById = id => state.features.find(f => f.id === id);
const needsDecision = task => task.status === "review" || task.stage === "approval";
const stage = task => stages[task.stage] || statuses[task.status];
const byRecent = (a,b) => b.updated_at.localeCompare(a.updated_at);
const taskStatus = task => text("status " + task.status, stage(task));

function actorName(actor) {
  if (!/^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}$/i.test(actor)) return actor;
  return el("span", {title:actor}, "Codex · " + actor.slice(0,8));
}

function date(iso) {
  if (!iso) return "";
  return new Date(iso).toLocaleString("ru-RU", {day:"numeric", month:"short", year:"numeric", hour:"2-digit", minute:"2-digit"});
}

function notify(message) {
  const host = panel.open ? $("#panel-toast") : $("#toast");
  clearTimeout(messageTimer);
  $("#toast").textContent = "";
  host.textContent = message;
  messageTimer = setTimeout(() => { host.textContent = ""; }, 3400);
}

async function refresh() {
  const seq = ++refreshId;
  try {
    const response = await fetch("/api/state", {cache:"no-store", signal:AbortSignal.timeout(9000)});
    if (!response.ok) throw new Error("state");
    const fresh = await response.text();
    if (seq !== refreshId) return;
    if (fresh !== snapshot) {
      state = JSON.parse(fresh);
      render();
      checkFreshness();
      snapshot = fresh;
    }
    $("#new").disabled = false;
    $("#connection").className = "online";
    $("#connection").textContent = "На этом Mac";
    $("#offline").hidden = true;
  } catch {
    if (seq !== refreshId) return;
    $("#connection").className = "disconnected";
    $("#connection").textContent = "Нет связи";
    $("#offline").hidden = false;
    $("#offline").textContent = "Нет связи с локальным трекером. Проверь, что сервис запущен. Доска обновится автоматически.";
  }
}

async function poll() {
  if (!document.hidden && !saving) await refresh();
  setTimeout(poll, 3500);
}

// A retry of the same form after a network error must not create another record.
async function save(action, data, message) {
  if (saving || !opened) return;
  const error = $("#panel-error");
  error.textContent = "";
  const payload = JSON.stringify([action, data]);
  if (opened.payload !== payload) {
    opened.token = crypto.randomUUID();
    opened.payload = payload;
  }
  const token = opened.token;
  saving = true;
  $("#panel-content").inert = true;
  try {
    const response = await fetch("/api/ui/" + action, {
      method:"POST", headers:{"Content-Type":"application/json", "X-Tracker-UI":"1"},
      body: JSON.stringify({...data, request_id:token}), signal:AbortSignal.timeout(15000)
    });
    const result = await response.json();
    if (!response.ok) {
      error.textContent = result.error || "Не удалось записать изменения.";
      await refresh();
      return;
    }
    const showId = action === "create" || action === "edit" ? result.task.id : null;
    await refresh();
    hidePanel();
    if (showId && taskById(showId)) {
      if (action === "create") chooseView("board");
      openTask(taskById(showId));
    }
    notify(message + (showId ? " · " + showId : ""));
  } catch {
    error.textContent = "Ответ сервера не получен. Проверь соединение и повтори сохранение.";
  } finally {
    saving = false;
    if ($("#panel-content")) $("#panel-content").inert = false;
  }
}

function chooseView(next) {
  view = next;
  search.value = "";
  search.placeholder = view === "features" ? "Поиск по функциям" : "Поиск по задачам";
  attention.setAttribute("aria-pressed", "false");
  document.querySelectorAll("nav button").forEach(button => {
    if (button.dataset.view === next) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
  document.title = (next === "board" ? "Доска" : headings[next]) + " · ForeignWordsReader";
  $("#heading").textContent = headings[next];
  render();
  window.scrollTo(0,0);
}

function render() {
  const query = search.value.toLowerCase().trim();
  const matches = item => [item.id, item.title, item.description, item.domain, item.assignee,
    item.kind, item.platforms, item.priority, item.feature_id, item.android, item.ios, item.result]
    .join(" ").toLowerCase().includes(query);
  const count = state.tasks.filter(needsDecision).length;
  const waiting = attention.getAttribute("aria-pressed") === "true";
  attention.hidden = view !== "board" || (!count && !waiting);
  attention.textContent = "Ждут решения · " + count;
  $("#pending").hidden = !state.drafts.length;
  $("#pending").textContent = state.drafts.length;
  $("#pending").title = "Предложений к подтверждению";
  const tasks = state.tasks.filter(matches);
  const positions = Array.from(workspace.querySelectorAll(".stack"), node => node.scrollTop);
  const focused = workspace.contains(document.activeElement) && document.activeElement.dataset.key;
  workspace.replaceChildren();
  if (view === "board" && waiting) {
    for (const [status,name] of [["active","Согласование решения"],["review","Приёмка результата"]]) {
      const items = tasks.filter(t => t.status === status && needsDecision(t));
      if (!items.length) continue;
      items.sort((a,b) => a.updated_at.localeCompare(b.updated_at) || a.id.localeCompare(b.id));
      workspace.append(el("h2",{},name,text("total",items.length)),
        block("feature-grid", items.map(card)));
    }
    if (!count) workspace.append(block("empty","Все решения приняты."));
  } else if (view === "board") {
    const board = block("board");
    for (const [status,name] of Object.entries(statuses)) {
      const group = tasks.filter(t => t.status === status);
      group.sort(status === "backlog"
        ? (a,b) => (a.priority || "Z").localeCompare(b.priority || "Z") || a.id.localeCompare(b.id)
        : byRecent);
      const cards = block("stack", group.map(card));
      if (!group.length) {
        cards.append(block("empty", query ? "Нет совпадений" : {
          backlog:"Здесь появятся новые задачи", active:"Нет задач в работе",
          review:"Нечего проверять", done:"Здесь будут принятые задачи"
        }[status]));
      }
      board.append(el("section", {class:"column " + status},
        el("h2", {}, text("status",name), text("total",group.length)), cards));
    }
    workspace.append(board);
    workspace.querySelectorAll(".stack").forEach((node,i) => { node.scrollTop = positions[i] || 0; });
  } else if (view === "features") {
    for (const [title,list,draft] of [["Ждут подтверждения",state.drafts,true], ["Каталог",state.features,false]]) {
      const items = list.filter(matches);
      if (!items.length && (draft || query)) continue;
      workspace.append(el("h2",{},title,text("total",items.length)),
        block("feature-grid", items.map(f => featureCard(f,draft))));
      if (!items.length) workspace.append(block("empty","Здесь появятся подтверждённые функции."));
    }
  } else {
    const completed = tasks.filter(t => t.status === "done").sort(byRecent);
    if (completed.length) workspace.append(block("list",completed.map(taskRow)));
    else if (!query) workspace.append(block("empty","Пока нет принятых задач."));
  }
  if (!workspace.childElementCount) workspace.append(block("empty","Ничего не найдено"));
  if (focused) Array.from(workspace.querySelectorAll("[data-key]"))
    .find(node => node.dataset.key === focused)?.focus({preventScroll:true});
}

function card(t) {
  const waiting = t.stage === "approval";
  const info = [t.status === "active" && text(waiting ? "accent" : "", stage(t)),
    actorName(t.assignee) || t.domain || t.platforms];
  const b = button([
    block("row spread", code(t.id), block("row",
      t.priority && text("priority " + t.priority, t.priority),
      t.size && badge(t.size))),
    text("title", t.title),
    info.some(Boolean) && block("meta", info.filter(Boolean).flatMap((v,i) => i ? [" · ",v] : [v])),
    t.blocker && text("blocked","Есть препятствие")
  ], () => openTask(t), "card");
  b.dataset.key = t.id;
  return b;
}

function taskRow(t) {
  const b = button([code(t.id),text("title",t.title),
    t.status === "done" ? text("muted",date(t.closed_at)) : taskStatus(t)], () => openTask(t), "list-item");
  b.dataset.key = t.id;
  return b;
}

function featureCard(f, draft) {
  const b = button([
    block("row spread", code(f.id), f.domain && badge(f.domain)),
    text("title",f.title),text("preview",f.description),
    block("row muted", [f.android && "Android", f.ios && "iOS"].filter(Boolean).join(" · "),
      !draft && text("push","Задач · " + state.tasks.filter(t => t.feature_id === f.id).length))
  ],() => openFeature(f,draft),"card feature");
  b.dataset.key = f.id;
  return b;
}

function hidePanel() {
  opened = null;
  panel.close();
}

function dismiss() {
  if (saving || (opened?.dirty && !confirm("Закрыть карточку без сохранения правок?"))) return;
  hidePanel();
}

function showPanel(kind, record, title, body, footer, controls=[]) {
  opened = {kind, record, dirty:false};
  const close = button("×", dismiss, "close");
  close.setAttribute("aria-label", "Закрыть");
  const content = el("main", {id:"panel-content"},
    block("panel-bar",el("h2",{id:"panel-title"}, title),block("row push", controls, close)),
    el("div", {id:"stale", hidden:"", role:"alert"}),
    block("panel-body", body),
    footer
  );
  panel.replaceChildren(content, el("div", {id:"panel-error", role:"alert"}),
    el("div", {id:"panel-toast", role:"status"}));
  if (!panel.open) panel.showModal();
  panel.scrollTop = 0;
  close.focus({preventScroll:true});
}

function showLatest(record) {
  if (opened.kind === "draft") {
    const current = state.drafts.find(f => f.id === record.id);
    if (current) openFeature(current,true);
    else if (featureById(record.id)) openFeature(featureById(record.id),false);
    else hidePanel();
  } else if (opened.kind === "feature") {
    openFeature(featureById(record.id),false);
  } else {
    openTask(taskById(record.id));
  }
}

function checkFreshness() {
  if (!opened?.record) return;
  const {kind,record} = opened;
  const latest = kind === "feature" ? featureById(record.id) :
    kind === "draft" ? state.drafts.find(f => f.id === record.id) : taskById(record.id);
  if (latest?.version === record.version) {
    // A different task can publish a new version of this feature during review.
    if (kind === "task" && latest.proposal && featureById(latest.proposal.id)?.version !== opened.featureVersion) {
      opened.featureVersion = featureById(latest.proposal.id)?.version;
      panel.querySelector(".comparison").replaceWith(compareFeature(latest.proposal));
      panel.querySelectorAll(".footer .check input, .footer .check + div .primary").forEach(control => {
        control.disabled = true;
        if (control.type === "checkbox") control.checked = false;
      });
    }
    return;
  }
  const notice = $("#stale");
  notice.hidden = false;
  const footer = panel.querySelector(".footer");
  if (footer) footer.inert = true;
  panel.querySelectorAll(".panel-bar .btn").forEach(button => { button.disabled = true; });
  if (kind === "edit" && latest && latest.status !== "done") {
    const differences = Object.keys(labels)
      .filter(field => JSON.stringify(latest[field]) !== JSON.stringify(record[field]))
      .map(field => block("change",text("muted",labels[field]),block("prose", display(latest,field) || "—")));
    const rebase = button("Обновить, оставив мои правки", () => {
      const draft = editedFields(record);
      editTask(latest,draft);
      notify("Проверь правки до сохранения");
    });
    notice.replaceChildren("Задача изменилась. Сравни новые данные со своим черновиком.",
      block("changes",differences),rebase);
  } else {
    const reload = button("Показать актуальные данные", () => {
      if (!opened.dirty || confirm("Открыть новую версию без сохранения черновика?")) showLatest(record);
    });
    notice.replaceChildren("Запись изменилась. Перед принятием решения открой новую версию.", reload);
  }
}

function display(record, field) {
  if (field === "status") return statuses[record.status];
  if (field === "stage") return stages[record.stage];
  if (field === "dependencies") return (record[field] || []).join(", ");
  return record[field];
}

function detail(name, value) {
  if (!value) return null;
  return block("field", el("h3",{},name), block("prose", value));
}

function relatedLink(field, value) {
  const task = field === "dependencies";
  const record = task ? taskById(value) : featureById(value);
  return record
    ? button(value + " · " + record.title, () => {
        if (!opened.dirty || confirm("Перейти без сохранения замечания?")) {
          if (task) openTask(record);
          else openFeature(record,false);
        }
      }, "link")
    : code(value);
}

function history(t) {
  const items = (t.history || []).slice().reverse().map(event => {
    const fields = event.fields || ["result","checks","skipped","links","progress","blocker","comment",
      "description","plan","criteria","size"].filter(field => event[field]);
    return el("li", {},
      block("row spread",el("strong",{},actions[event.action] || event.action), text("muted",date(event.at))),
      block("meta",actorName(event.actor)),
      fields.map(field => detail(labels[field] || field, display(event, field) || "—")),
      event.proposal && detail("Предложение для каталога",event.proposal.title));
  });
  return el("details",{class:"events"},el("summary",{},"История изменений · " + items.length),
    el("ol",{},items));
}

const featureFields = {title:"Название", domain:"Область проекта", description:"Описание",
  ios:"iOS", android:"Android", source:"Источники"};

function compareFeature(proposal) {
  const current = featureById(proposal.id);
  const stale = current && proposal.version !== current.version;
  const changes = Object.entries(featureFields).map(([field,name]) => {
    if (current && current[field] === proposal[field]) return null;
    return block("field", el("h3",{},name),
      current && block("old prose",text("muted","Сейчас"), current[field] || "—"),
      block("new prose",current && text("muted","Предложено"),proposal[field] || "—"));
  });
  return block("notice comparison",
    el("h3",{},current ? "Изменения функции · " + current.title : "Новая функция"),
    stale && block("blocked","Функция уже изменилась. Верни задачу агенту, чтобы он сверил правки."),
    changes);
}

function taskActions(t) {
  const target = {id:t.id,version:t.version};
  const review = t.status === "review";
  const footer = block("footer");
  const release = button("Вернуть в бэклог", () => {
    if (confirm("Убедись, что прежний агент остановился. Освободить задачу и вернуть её в бэклог?")) {
      save("release",target,"Назначение снято");
    }
  }, "quiet");
  if (!needsDecision(t)) {
    if (t.status === "active") footer.append(release);
    return footer.hasChildNodes() ? footer : null;
  }

  const accept = button(review ? "Принять" : "Согласовать", () => {
    if (review) {
      save("accept",{...target,confirm_feature: Boolean(t.proposal)}, "Задача принята");
    } else save("approve",target,"Решение согласовано");
  }, "btn primary");
  const request = button(review ? "Вернуть в работу" : "Запросить изменения", () => {
    const comment = el("textarea", {name:"comment",rows:"3",required:""});
    const send = button("Вернуть с комментарием", () => {
      if (!comment.value.trim()) {
        comment.value = "";
        comment.reportValidity();
        return;
      }
      save(review ? "return" : "revise",{...target,comment:comment.value.trim()},"Замечание сохранено");
    }, "btn primary");
    const back = button("Отмена", () => {
      if (opened.dirty && !confirm("Отменить ввод комментария?")) return;
      opened.dirty = false;
      footer.replaceWith(taskActions(t));
    });
    footer.replaceChildren(el("label",{},review ? "Что нужно доработать" : "Что нужно уточнить",comment),
      block("row right",back,send));
    comment.focus();
  });
  if (review && t.proposal) {
    const current = featureById(t.proposal.id);
    const checkbox = el("input",{type:"checkbox"});
    accept.disabled = true;
    checkbox.disabled = Boolean(current && t.proposal.version !== current.version);
    checkbox.addEventListener("change", () => {accept.disabled = !checkbox.checked;});
    footer.append(el("label",{class:"row check"},checkbox,"Подтверждаю изменения в каталоге"));
  }
  footer.append(block("row right", !review && release, request, accept));
  return footer;
}

function openTask(t) {
  if (!t) return hidePanel();
  const copy = button("Копировать ID", async () => {
    try {
      await navigator.clipboard.writeText(t.id);
      notify("Скопирован " + t.id);
    } catch { notify("ID задачи · " + t.id); }
  }, "quiet");
  const chips = block("row",
    taskStatus(t),
    t.priority && badge(t.priority + " · " + priorities[t.priority], t.priority),
    t.size && badge(t.size),t.kind && badge(t.kind),t.domain && badge(t.domain),
    t.platforms && badge(t.platforms));
  const body = [
    chips, el("h2",{class:"task-title"},t.title),
    block("meta", t.assignee ? ["Исполнитель · ",actorName(t.assignee)] : "Без исполнителя",
      "  ·  Обновлено " + date(t.updated_at)),
    t.blocker && block("notice warning",detail("Что мешает",t.blocker)),
    t.comment && detail("Комментарий разработчика",t.comment),
    detail("Результат",t.result), detail("Проверки",t.checks), detail("Пропущенные проверки",t.skipped),
    detail("Последний шаг",t.progress), detail("Описание",t.description),detail("Предложенное решение",t.plan),
    detail("Критерии готовности",t.criteria),
    detail("Ссылки",t.links),
    t.feature_id && detail("Функция",relatedLink("feature_id",t.feature_id)),
    t.dependencies?.length > 0 && detail("Зависимости",block("related",t.dependencies.map(id => relatedLink("dependencies",id)))),
    t.proposal && t.status === "review" && compareFeature(t.proposal),
    history(t)
  ];
  const controls = [copy];
  if (t.status !== "done") controls.push(button("Изменить",() => {
    if (!opened.dirty || confirm("Открыть редактор без сохранения замечания?")) editTask(t);
  }));
  showPanel("task",t,code(t.id),body,taskActions(t),controls);
  opened.featureVersion = featureById(t.proposal?.id)?.version;
}

function openFeature(f,draft) {
  if (!f) return hidePanel();
  const tasks = state.tasks.filter(t => t.feature_id === f.id).sort(byRecent);
  const body = [
    block("row",badge(draft ? "Ждёт подтверждения" : "В каталоге"),f.domain && badge(f.domain)),
    el("h2",{class:"task-title"},f.title),block("prose",f.description),
    detail("iOS",f.ios),detail("Android",f.android),detail("Источники",f.source)
  ];
  if (!draft) {
    for (const [title,done] of [["Открытые задачи",false],["Выполненные задачи",true]]) {
      const group = tasks.filter(t => (t.status === "done") === done);
      if (group.length) body.push(el("h3",{},title),block("list",group.map(taskRow)));
    }
    if (!tasks.length) body.push(block("muted","Связанных задач пока нет."));
  }
  const target = {id:f.id,version:f.version};
  const footer = draft && block("footer",block("row right",
    button("Отклонить",() => {
      if (confirm("Отклонить черновик «" + f.title + "»?")) save("feature-reject",target,"Черновик отклонён");
    }),
    button("Подтвердить функцию",() => save("feature-accept",target,"Функция добавлена в каталог"),"btn primary")));
  showPanel(draft ? "draft" : "feature",f,code(f.id),body,footer);
}

function editedFields(base) {
  const values = {};
  for (const [field,input] of new FormData($("#task-form"))) {
    const value = field === "dependencies"
      ? input.toUpperCase().split(/[\s,;]+/).filter(Boolean)
      : input.trim();
    const before = base?.[field] ?? (field === "dependencies" ? [] : "");
    if (JSON.stringify(value) !== JSON.stringify(before)) values[field] = value;
  }
  return values;
}

function editTask(t, draft={}) {
  const readOnly = t?.status === "review" ? ["description","criteria","plan","platforms","feature_id"] : [];
  const values = {...t,...draft};
  function field(name, options) {
    const attrs = {name,id:"field-" + name};
    const input = options ? el("select",attrs,
      el("option",{value:""},"Не задано"),
      Object.entries(options).map(([v,label]) => el("option",{value:v},label)))
      : ["description","criteria","links","plan"].includes(name) ? el("textarea",{...attrs,rows:"3"})
      : el("input",{...attrs,type:"text"});
    input.value = display(values,name) || "";
    input.required = name === "title";
    input.disabled = readOnly.includes(name);
    if (name === "dependencies") input.placeholder = "ID через запятую";
    return el("label",{},labels[name],input);
  }
  const advanced = el("details",{},el("summary",{},"Контекст и решение"),
    block("fields",block("pair",field("kind"), field("domain")),field("platforms"),
      field("feature_id",Object.fromEntries(state.features.map(f => [f.id,f.title]))),
      field("dependencies"), field("plan"),field("links")));
  advanced.open = Boolean(t);
  const form = el("form",{id:"task-form",class:"fields",autocomplete:"off"},
    readOnly.length > 0 && block("notice","Чтобы изменить требования, сначала верни задачу в работу."),
    field("title"),
    block("pair",
      field("priority",Object.fromEntries(Object.entries(priorities).map(([p,label]) => [p,p+" · "+label]))),
      field("size",{XS:"XS · Мелкая правка",S:"S · Локальная задача",M:"M · Несколько изменений",
        L:"L · Несколько областей",XL:"XL · Стоит разделить"})),
    field("description"),field("criteria"),advanced);
  form.addEventListener("submit",event => {
    event.preventDefault();
    const updates = editedFields(t);
    if (!form.elements.title.value.trim()) {
      form.elements.title.value = "";
      form.reportValidity();
      return;
    }
    if (t && !Object.keys(updates).length) return openTask(t);
    if (t) save("edit",{id:t.id,version:t.version,...updates},"Изменения сохранены");
    else save("create",updates,"Задача создана");
  });
  const cancel = button("Отмена", () => {
    if (!t) return dismiss();
    if (!opened.dirty || confirm("Отменить несохранённые изменения?")) openTask(taskById(t.id));
  });
  const submit = el("button",{form:"task-form",type:"submit",class:"btn primary"},
    t ? "Сохранить" : "Создать задачу");
  showPanel("edit",t,t ? "Изменить " + t.id : "Новая задача",form,block("footer",block("row right",cancel,submit)));
  opened.dirty = Boolean(Object.keys(draft).length);
  form.elements.title.focus({preventScroll:true});
}

document.querySelectorAll("nav button").forEach(button => {
  button.addEventListener("click", () => chooseView(button.dataset.view));
});
search.addEventListener("input", render);
attention.addEventListener("click", () => {
  attention.setAttribute("aria-pressed", String(attention.getAttribute("aria-pressed") !== "true"));
  render();
});
$("#new").addEventListener("click", () => editTask(null));
panel.addEventListener("cancel", event => {event.preventDefault(); dismiss();});
panel.addEventListener("input", event => {
  $("#panel-error").textContent = "";
  if (event.target.type !== "checkbox") opened.dirty = true;
});
panel.addEventListener("click", event => {
  if (event.target === panel && event.clientX < panel.getBoundingClientRect().left) dismiss();
});
document.addEventListener("keydown",event => {
  if (!panel.open && (event.ctrlKey || event.metaKey) && event.code === "KeyK") {
    event.preventDefault();
    search.focus();
    search.select();
  }
});
document.addEventListener("visibilitychange",() => { if (!document.hidden && !saving) refresh(); });
window.addEventListener("beforeunload",event => {
  if (opened?.dirty) {
    event.preventDefault();
    event.returnValue = "";
  }
});
poll();

import { $, $$, api, closeDialogs, esc, formatDate, message, openDialog, runForm, sessionDialog, todayDate } from "/shared/ui.js";

const statuses = { todo: "To do", doing: "In progress", done: "Done" };
const priorities = { low: "Low", medium: "Medium", high: "High" };
const titles = { all: "My tasks", today: "Due today", overdue: "Overdue", done: "Completed" };
const state = { tasks: [], filter: "all", view: "board", editing: null };
const editor = $("#editor");
const confirmDelete = $("#confirm-delete");

function options(current) {
  return Object.entries(statuses).map(([value, label]) =>
    `<option value="${value}" ${current === value ? "selected" : ""}>${label}</option>`).join("");
}

function taskCard(task, date) {
  const overdue = task.status !== "done" && task.due_date && task.due_date < date;
  const due = task.due_date ? `<time class="due ${overdue ? "late" : ""}" datetime="${esc(task.due_date)}">${formatDate(task.due_date)}${overdue ? " · Overdue" : ""}</time>` : "";
  return `<article class="card">
    <div>
      <div class="card-head"><button class="task-title" data-edit="${task.id}">${esc(task.title)}</button>
        <span class="badge ${task.priority}">${priorities[task.priority]}</span></div>
      ${task.description ? `<p>${esc(task.description)}</p>` : ""}
    </div>
    <div class="card-foot">
      ${task.label ? `<span class="task-label">${esc(task.label)}</span>` : ""}
      ${due}
      <select class="move" data-move="${task.id}" aria-label="Status for ${esc(task.title)}">${options(task.status)}</select>
    </div>
  </article>`;
}

function visibleTasks(date) {
  const search = $("#search").value.trim().toLowerCase();
  const priority = $("#priority-filter").value;
  return state.tasks.filter(task => {
    if (priority && priority !== task.priority) return false;
    if (!`${task.title} ${task.description} ${task.label}`.toLowerCase().includes(search)) return false;
    if (state.filter === "today") return task.status !== "done" && task.due_date === date;
    if (state.filter === "overdue") return task.status !== "done" && task.due_date && task.due_date < date;
    if (state.filter === "done") return task.status === "done";
    return true;
  });
}

function render() {
  const date = todayDate();
  const tasks = visibleTasks(date);
  $("#page-title").textContent = titles[state.filter];
  $("#nav-count").textContent = state.tasks.length;
  $("#total-count").textContent = state.tasks.length;
  $("#doing-count").textContent = state.tasks.filter(task => task.status === "doing").length;
  $("#done-count").textContent = state.tasks.filter(task => task.status === "done").length;
  $$("[data-filter]").forEach(button => button.setAttribute("aria-current", button.dataset.filter === state.filter));
  $$("[data-view]").forEach(button => button.setAttribute("aria-pressed", button.dataset.view === state.view));
  const view = $("#task-view");
  if (state.view === "list") {
    view.className = "task-list";
    view.innerHTML = tasks.map(task => taskCard(task, date)).join("") || '<p class="empty">No matching tasks.</p>';
    return;
  }
  view.className = "board";
  view.innerHTML = Object.entries(statuses).map(([status, label]) => {
    const group = tasks.filter(task => task.status === status);
    return `<section class="column" aria-labelledby="heading-${status}">
      <div class="column-title"><span class="dot ${status}" aria-hidden="true"></span><h2 id="heading-${status}">${label}</h2>
        <span class="count">${group.length}</span>
        <button data-add="${status}" class="icon-button" aria-label="Add task to ${label}">+</button></div>
      <div class="cards">${group.map(task => taskCard(task, date)).join("") || '<p class="empty">No tasks here yet.</p>'}</div>
    </section>`;
  }).join("");
}

function setTask(task) {
  state.tasks = [task, ...state.tasks.filter(item => item.id !== task.id)];
  render();
}

async function showAccount(user) {
  if (user) {
    $("#user-name").textContent = user.name;
    $("#user-email").textContent = user.email.endsWith("@demo.invalid") ? "Sample workspace" : user.email;
    $("#avatar").textContent = user.name.slice(0, 1).toUpperCase();
    $("#current-date").textContent = new Date().toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric" });
    $("#workspace").hidden = false;
    $("#welcome").hidden = true;
    try {
      state.tasks = await api("/tasks");
      message($("#board-error"));
    } catch (error) {
      state.tasks = [];
      message($("#board-error"), error.message);
    }
    render();
  } else {
    state.tasks = [];
    state.filter = "all";
    $("#search").value = "";
    $("#priority-filter").value = "";
    $("#workspace").hidden = true;
    $("#welcome").hidden = false;
  }
}

function editTask(task, initialStatus = "todo") {
  const form = $("form", editor);
  form.reset();
  message($("[data-error]", editor));
  state.editing = task?.id ?? null;
  $("#editor-title").textContent = task ? "Edit task" : "New task";
  $("#delete-task").hidden = !task;
  form.elements.status.value = initialStatus;
  if (task) {
    for (const key of ["title", "description", "status", "priority", "due_date", "label"]) {
      form.elements[key].value = task[key];
    }
  }
  openDialog(editor);
}

const openAuth = sessionDialog($("#auth"), showAccount);
closeDialogs();
$("#register").addEventListener("click", () => openAuth(true));
$("#login").addEventListener("click", () => openAuth());
$("#demo").addEventListener("click", async event => {
  const button = event.currentTarget;
  button.disabled = true;
  message($("#demo-error"));
  try {
    const { user } = await api("/auth/demo", "POST", { app: "tasks" });
    await showAccount(user);
  } catch (error) {
    message($("#demo-error"), error.message);
  } finally {
    button.disabled = false;
  }
});
$("#logout").addEventListener("click", async () => {
  try {
    await api("/auth/logout", "POST");
    await showAccount(null);
  } catch (error) {
    message($("#board-error"), error.message);
  }
});
$("#new-task").addEventListener("click", () => editTask(null));
$$("[data-filter]").forEach(button => button.addEventListener("click", () => {
  state.filter = button.dataset.filter;
  render();
}));
$$("[data-view]").forEach(button => button.addEventListener("click", () => {
  state.view = button.dataset.view;
  render();
}));
$("#search").addEventListener("input", render);
$("#priority-filter").addEventListener("change", render);
$("#task-view").addEventListener("click", event => {
  const button = event.target.closest("button");
  if (button?.dataset.edit) editTask(state.tasks.find(task => task.id === Number(button.dataset.edit)));
  if (button?.dataset.add) editTask(null, button.dataset.add);
});
$("#task-view").addEventListener("change", async event => {
  const select = event.target.closest("[data-move]");
  if (!select) return;
  select.disabled = true;
  message($("#board-error"));
  try {
    const task = await api(`/tasks/${select.dataset.move}`, "PATCH", { status: select.value });
    setTask(task);
    $("[data-move='" + task.id + "']")?.focus();
    $("#announcer").textContent = `Moved ${task.title} to ${statuses[task.status]}.`;
  } catch (error) {
    render();
    message($("#board-error"), error.message);
  }
});
$("form", editor).addEventListener("submit", event => runForm(event, async data => {
  const id = state.editing;
  const task = await api(id ? `/tasks/${id}` : "/tasks", id ? "PUT" : "POST", data);
  setTask(task);
  editor.close();
  $("#announcer").textContent = `Saved ${task.title}.`;
}));
$("#delete-task").addEventListener("click", () => {
  const task = state.tasks.find(item => item.id === state.editing);
  if (!task) return;
  $("#delete-name").textContent = task.title;
  message($("[data-error]", confirmDelete));
  openDialog(confirmDelete);
});
$("form", confirmDelete).addEventListener("submit", event => runForm(event, async () => {
  const id = state.editing;
  await api(`/tasks/${id}`, "DELETE");
  state.tasks = state.tasks.filter(task => task.id !== id);
  confirmDelete.close();
  editor.close();
  render();
  $("#announcer").textContent = "Task deleted.";
}));

api("/auth/me").then(({ user }) => showAccount(user)).catch(error => {
  showAccount(null);
  message($("#demo-error"), error.message);
});

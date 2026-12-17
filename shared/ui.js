export const $ = (selector, parent = document) => parent.querySelector(selector);
export const $$ = (selector, parent = document) => [...parent.querySelectorAll(selector)];
const entities = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
export const esc = (value = "") => String(value).replace(/[&<>"']/g, character => entities[character]);

export async function api(path, method = "GET", body = {}) {
  const options = { method };
  if (method !== "GET") {
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(body);
  }
  const response = await fetch(`/api${path}`, options);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "Something went wrong.");
  return result;
}

export function formData(form) {
  return Object.fromEntries(new FormData(form));
}

export function message(node, value = "") {
  node.textContent = value;
  node.hidden = !value;
}

export function openDialog(dialog) {
  if (!dialog.open) dialog.showModal();
}

export function closeDialogs() {
  $$("[data-close]").forEach(button => {
    button.addEventListener("click", () => button.closest("dialog").close());
  });
}

export async function runForm(event, action) {
  event.preventDefault();
  const form = event.currentTarget;
  const button = $('button[type="submit"]', form);
  const error = $("[data-error]", form);
  if (button.disabled) return;
  button.disabled = true;
  message(error);
  try {
    await action(formData(form));
  } catch (failure) {
    message(error, failure.message);
  } finally {
    button.disabled = false;
  }
}

export function sessionDialog(dialog, onLogin) {
  const form = $("form", dialog);
  const name = form.elements.name;
  const toggle = $("[data-auth-toggle]", dialog);
  let register = false;
  function setMode(value) {
    register = value;
    name.required = value;
    name.closest("label").hidden = !value;
    form.elements.password.autocomplete = value ? "new-password" : "current-password";
    form.elements.password.minLength = value ? 8 : 1;
    $("[data-auth-title]", dialog).textContent = value ? "Create an account" : "Sign in";
    $('button[type="submit"]', form).textContent = value ? "Create account" : "Sign in";
    toggle.textContent = value ? "Already registered? Sign in" : "New here? Create an account";
    message($("[data-error]", form));
  }
  toggle.addEventListener("click", () => setMode(!register));
  form.addEventListener("submit", event => runForm(event, async data => {
    const { user } = await api(register ? "/auth/register" : "/auth/login", "POST", data);
    dialog.close();
    form.reset();
    await onLogin(user);
  }));
  return (mode = false) => {
    setMode(mode);
    openDialog(dialog);
  };
}

export const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
export const money = cents => usd.format(cents / 100);
export const formatDate = (value, options = { month: "short", day: "numeric" }) =>
  new Date(`${value.slice(0, 10)}T12:00:00`).toLocaleDateString(undefined, options);
export function todayDate(date = new Date()) {
  return [date.getFullYear(), date.getMonth() + 1, date.getDate()]
    .map(value => String(value).padStart(2, "0")).join("-");
}

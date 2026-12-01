import * as api from "./api.js";
import { onChange, escapeHtml } from "./state.js";
import { closeModal } from "./modal.js";
import { renderAuth } from "./auth.js";
import { renderOverview } from "./overview.js";
import { renderSchedulePage } from "./schedule-page.js";
import { renderAccounts } from "./accounts.js";
import { renderBudget } from "./budget.js";
import { renderSettings } from "./settings.js";
import { renderTransactions } from "./transactions.js";
import { renderForecast } from "./forecast.js";

const VIEWS = ["overview", "schedule", "accounts", "transactions", "budget", "forecast", "settings"];

const authView = document.getElementById("auth-view");
const appView = document.getElementById("app-view");

function currentView() {
  const hash = location.hash.replace("#", "");
  return VIEWS.includes(hash) ? hash : "overview";
}

function setKicker() {
  const d = new Date();
  const stamp = d.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }).toUpperCase();
  document.getElementById("masthead-kicker").textContent = `FA / AS AT ${stamp} / ${currentView().toUpperCase()}`;
}

async function render() {
  const view = currentView();
  VIEWS.forEach((v) => document.getElementById(`view-${v}`).classList.toggle("hidden", v !== view));
  document.querySelectorAll(".mainnav a").forEach((a) => {
    const active = a.dataset.view === view;
    a.classList.toggle("active", active);
    if (active) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  setKicker();

  const el = document.getElementById(`view-${view}`);
  try {
    if (view === "overview") await renderOverview(el);
    else if (view === "schedule") await renderSchedulePage(el);
    else if (view === "accounts") await renderAccounts(el);
    else if (view === "budget") await renderBudget(el);
    else if (view === "transactions") await renderTransactions(el);
    else if (view === "forecast") await renderForecast(el);
    else if (view === "settings") await renderSettings(el, { onSignOut: showAuth });
  } catch (err) {
    if (err.message !== "Signed out") {
      el.innerHTML = `<div class="notice red">Couldn't load this page: ${escapeHtml(err.message)}</div>`;
    }
  }
}

async function showAuth() {
  closeModal();
  appView.classList.add("hidden");
  authView.classList.remove("hidden");
  const status = await api.authStatus();
  renderAuth(authView, status, showApp);
}

function showApp() {
  authView.classList.add("hidden");
  authView.innerHTML = "";
  appView.classList.remove("hidden");
  render();
}

api.setUnauthorizedHandler(showAuth);
onChange(render);
window.addEventListener("hashchange", render);

document.addEventListener("DOMContentLoaded", async () => {
  const status = await api.authStatus();
  if (status.authenticated) showApp();
  else showAuth();
});

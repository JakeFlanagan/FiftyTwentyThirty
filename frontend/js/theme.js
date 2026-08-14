const STORAGE_KEY = "budgetTheme";

function isDarkMode() {
  const current = document.documentElement.getAttribute("data-theme");
  return current ? current === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
}

function updateIcon() {
  const dark = isDarkMode();
  document.getElementById("theme-icon-sun").classList.toggle("hidden", !dark);
  document.getElementById("theme-icon-moon").classList.toggle("hidden", dark);
}

export function initTheme() {
  const stored = localStorage.getItem(STORAGE_KEY);
  if (stored === "light" || stored === "dark") {
    document.documentElement.setAttribute("data-theme", stored);
  }

  updateIcon();

  const toggle = document.getElementById("theme-toggle");
  toggle.addEventListener("click", () => {
    const next = isDarkMode() ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem(STORAGE_KEY, next);
    updateIcon();
  });
}

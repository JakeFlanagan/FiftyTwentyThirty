const PROFILE_KEY = "budgetProfile";
const listeners = [];

export function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str;
  return div.innerHTML;
}

export function getProfile() {
  const raw = localStorage.getItem(PROFILE_KEY);
  return raw ? JSON.parse(raw) : null;
}

export function setProfile(id, name) {
  localStorage.setItem(PROFILE_KEY, JSON.stringify({ id, name }));
}

export function clearProfile() {
  localStorage.removeItem(PROFILE_KEY);
}

export function onChange(callback) {
  listeners.push(callback);
}

export function notifyChange() {
  listeners.forEach((callback) => callback());
}

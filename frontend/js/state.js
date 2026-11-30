const FOCUS_KEY = "faFocusPerson";
const listeners = [];

export function escapeHtml(value) {
  const div = document.createElement("div");
  div.textContent = value == null ? "" : String(value);
  return div.innerHTML;
}

// The person last opened on the Budget page, remembered per browser.
export function getFocusPerson() {
  try {
    const raw = localStorage.getItem(FOCUS_KEY);
    return raw ? parseInt(raw, 10) : null;
  } catch {
    return null;
  }
}

export function setFocusPerson(id) {
  try {
    localStorage.setItem(FOCUS_KEY, String(id));
  } catch {
    /* storage unavailable: nothing to remember */
  }
}

export function onChange(callback) {
  listeners.push(callback);
}

export function notifyChange() {
  listeners.forEach((callback) => callback());
}

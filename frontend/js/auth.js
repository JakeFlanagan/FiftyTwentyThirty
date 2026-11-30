import * as api from "./api.js";
import { escapeHtml } from "./state.js";

export function renderAuth(container, status, onSignedIn) {
  const setup = status.setup_required;
  container.innerHTML = `
    <form class="auth-box" novalidate>
      <div class="mono kicker">${setup ? "FIRST RUN" : "SIGN IN"}</div>
      <h1>Family Accounts</h1>
      ${
        setup && !status.setup_enabled
          ? '<div class="notice red">No password is set yet. Set SETUP_KEY in the server environment, restart, then reload this page.</div>'
          : ""
      }
      ${setup ? '<label class="field">Setup key<input type="password" id="au-key" autocomplete="off"></label>' : ""}
      <label class="field">${setup ? "New password (10+ characters)" : "Password"}<input type="password" id="au-password" autocomplete="${setup ? "new-password" : "current-password"}" autofocus></label>
      ${setup ? '<label class="field">Confirm password<input type="password" id="au-confirm" autocomplete="new-password"></label>' : ""}
      <div id="au-feedback"></div>
      <button type="submit" class="btn btn-primary" ${setup && !status.setup_enabled ? "disabled" : ""}>${setup ? "Set password" : "Sign in"}</button>
      ${setup ? "" : '<p class="section-note">Forgotten it? The server\'s SETUP_KEY can set a new one: <a href="#" id="au-reset">reset password</a>.</p>'}
    </form>`;

  const form = container.querySelector("form");
  const feedback = container.querySelector("#au-feedback");
  const fail = (msg) => (feedback.innerHTML = `<div class="notice red">${escapeHtml(msg)}</div>`);

  const reset = container.querySelector("#au-reset");
  if (reset) {
    reset.addEventListener("click", (e) => {
      e.preventDefault();
      renderAuth(container, { ...status, setup_required: true }, onSignedIn);
    });
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const password = container.querySelector("#au-password").value;
    try {
      if (setup) {
        if (password !== container.querySelector("#au-confirm").value) {
          fail("The passwords don't match.");
          return;
        }
        await api.setup(container.querySelector("#au-key").value, password);
      } else {
        await api.login(password);
      }
      onSignedIn();
    } catch (err) {
      fail(err.message);
    }
  });
}

import * as api from "./api.js";
import { getProfile, escapeHtml } from "./state.js";
import { openModal, closeModal } from "./modal.js";

export async function renderSettings(profileId, onProfileDeleted) {
  const container = document.getElementById("settings-card");
  const dangerZone = document.getElementById("danger-zone-card");
  const settings = await api.getSettings(profileId);

  container.innerHTML = `
    <h2>Settings</h2>
    <label>Payday (day of month)
      <input id="reset-day-input" type="number" min="1" max="31" value="${settings.reset_day}">
    </label>
    <p class="summary-sub">Day your income lands each month. Used to count down the wants
      spend-down shown on the dashboard.</p>
    <button class="primary-button" id="save-settings">Save</button>
    <div id="settings-feedback"></div>
    <p class="summary-sub">Theme follows the toggle in the header and is remembered on this device.</p>
  `;

  dangerZone.innerHTML = `
    <details>
      <summary>Danger zone</summary>
      <p class="summary-sub">Permanently deletes this profile and all of its data. Cannot be undone.</p>
      <button class="danger-button" id="delete-profile">Delete this profile</button>
    </details>
  `;

  const feedback = container.querySelector("#settings-feedback");

  container.querySelector("#save-settings").addEventListener("click", async () => {
    const resetDay = parseInt(container.querySelector("#reset-day-input").value, 10);
    try {
      await api.updateSettings(profileId, { reset_day: resetDay, theme: settings.theme });
      feedback.innerHTML = '<div class="feedback-banner green">Saved.</div>';
    } catch (err) {
      feedback.innerHTML = '<div class="feedback-banner red">Could not save. Try again.</div>';
    }
  });

  dangerZone.querySelector("#delete-profile").addEventListener("click", () => {
    const profile = getProfile();
    const name = profile ? escapeHtml(profile.name) : "this profile";
    openModal(
      `
        <h3>Delete ${name}?</h3>
        <p class="summary-sub">This permanently deletes ${name} and all of its income, bills,
          wants, savings, and pots. This cannot be undone.</p>
        <div class="modal-actions">
          <button class="secondary-button" id="delete-cancel">Cancel</button>
          <button class="danger-button" id="delete-confirm">Delete profile</button>
        </div>
      `,
      (body) => {
        body.querySelector("#delete-cancel").addEventListener("click", closeModal);
        body.querySelector("#delete-confirm").addEventListener("click", async () => {
          await api.deleteProfile(profileId);
          closeModal();
          onProfileDeleted();
        });
      }
    );
  });
}

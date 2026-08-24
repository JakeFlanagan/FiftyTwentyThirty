import * as api from "./api.js";
import { getProfile, escapeHtml } from "./state.js";
import { openModal, closeModal } from "./modal.js";
import { renderScheduleFields, readScheduleFields, formatNextDate } from "./schedule.js";
import { renderPinBoxes, readPinBoxes } from "./pin-input.js";

export async function renderSettings(profileId, onProfileDeleted) {
  const settings = await api.getSettings(profileId);

  renderResetCycleCard(profileId, settings);
  renderBudgetSplitCard(profileId, settings);
  renderBucketNamesCard(profileId, settings);
  renderPinLockCard(profileId, settings);
  renderDangerZoneCard(profileId, onProfileDeleted);
}

function renderResetCycleCard(profileId, settings) {
  const container = document.getElementById("reset-cycle-card");
  container.innerHTML = `
    <h2>Reset cycle</h2>
    <p class="summary-sub">Used to count down the wants spend-down shown on the dashboard.</p>
    <div id="reset-schedule-fields"></div>
    <p class="summary-sub" id="next-reset-line">Next reset: ${formatNextDate(settings.next_date)}</p>
    <button class="primary-button" id="save-reset-cycle">Save</button>
    <div id="reset-cycle-feedback"></div>
  `;

  renderScheduleFields(container.querySelector("#reset-schedule-fields"), settings.schedule);

  const feedback = container.querySelector("#reset-cycle-feedback");
  container.querySelector("#save-reset-cycle").addEventListener("click", async () => {
    const schedule = readScheduleFields(container.querySelector("#reset-schedule-fields"));
    try {
      const result = await api.updateSchedule(profileId, schedule);
      feedback.innerHTML = '<div class="feedback-banner green">Saved.</div>';
      container.querySelector("#next-reset-line").textContent = `Next reset: ${formatNextDate(result.next_date)}`;
    } catch (err) {
      feedback.innerHTML = '<div class="feedback-banner red">Could not save. Try again.</div>';
    }
  });
}

function renderBudgetSplitCard(profileId, settings) {
  const container = document.getElementById("budget-split-card");
  container.innerHTML = `
    <h2>Budget split</h2>
    <p class="summary-sub">How income is divided across the three buckets. Default is 50/30/20; must not add up to more than 100%.</p>
    <label>Needs %<input id="needs-pct-input" type="number" min="0" max="100" value="${Math.round(settings.needs_pct * 100)}"></label>
    <label>Wants %<input id="wants-pct-input" type="number" min="0" max="100" value="${Math.round(settings.wants_pct * 100)}"></label>
    <label>Savings %<input id="savings-pct-input" type="number" min="0" max="100" value="${Math.round(settings.savings_pct * 100)}"></label>
    <button class="primary-button" id="save-budget-split">Save</button>
    <div id="budget-split-feedback"></div>
  `;

  const feedback = container.querySelector("#budget-split-feedback");
  container.querySelector("#save-budget-split").addEventListener("click", async () => {
    const needsPct = parseInt(container.querySelector("#needs-pct-input").value, 10) || 0;
    const wantsPct = parseInt(container.querySelector("#wants-pct-input").value, 10) || 0;
    const savingsPct = parseInt(container.querySelector("#savings-pct-input").value, 10) || 0;
    if (needsPct + wantsPct + savingsPct > 100) {
      feedback.innerHTML = '<div class="feedback-banner red">Needs + Wants + Savings can\'t add up to more than 100%.</div>';
      return;
    }
    try {
      await api.updateBucketPercentages(profileId, {
        needs_pct: needsPct / 100, wants_pct: wantsPct / 100, savings_pct: savingsPct / 100,
      });
      feedback.innerHTML = '<div class="feedback-banner green">Saved.</div>';
    } catch (err) {
      feedback.innerHTML = '<div class="feedback-banner red">Could not save. Try again.</div>';
    }
  });
}

function renderBucketNamesCard(profileId, settings) {
  const container = document.getElementById("bucket-names-card");
  container.innerHTML = `
    <h2>Bucket names</h2>
    <p class="summary-sub">Rename the three buckets to whatever fits how you think about money. Leave blank to use the default.</p>
    <label>Needs<input id="needs-label-input" placeholder="Needs" value="${escapeHtml(settings.needs_label)}"></label>
    <label>Wants<input id="wants-label-input" placeholder="Wants" value="${escapeHtml(settings.wants_label)}"></label>
    <label>Savings<input id="savings-label-input" placeholder="Savings" value="${escapeHtml(settings.savings_label)}"></label>
    <button class="primary-button" id="save-bucket-names">Save</button>
    <div id="bucket-names-feedback"></div>
  `;

  const feedback = container.querySelector("#bucket-names-feedback");
  container.querySelector("#save-bucket-names").addEventListener("click", async () => {
    try {
      await api.updateBucketLabels(profileId, {
        needs_label: container.querySelector("#needs-label-input").value.trim(),
        wants_label: container.querySelector("#wants-label-input").value.trim(),
        savings_label: container.querySelector("#savings-label-input").value.trim(),
      });
      feedback.innerHTML = '<div class="feedback-banner green">Saved.</div>';
    } catch (err) {
      feedback.innerHTML = '<div class="feedback-banner red">Could not save. Try again.</div>';
    }
  });
}

function renderPinLockCard(profileId, settings) {
  const container = document.getElementById("pin-lock-card");
  container.innerHTML = `
    <h2>PIN lock</h2>
    <label class="pin-toggle-row">
      <input type="checkbox" id="pin-enabled-toggle" ${settings.pin_enabled ? "checked" : ""}>
      Require a 6-digit PIN to open this profile
    </label>
    <div id="pin-change-fields" class="${settings.pin_enabled ? "" : "hidden"}">
      <label>New PIN</label>
      <div id="pin-new-boxes"></div>
      <label>Confirm PIN</label>
      <div id="pin-confirm-boxes"></div>
      <button class="secondary-button" id="pin-save">Save PIN</button>
    </div>
    <div id="pin-feedback"></div>
  `;

  const pinFields = container.querySelector("#pin-change-fields");
  const pinFeedback = container.querySelector("#pin-feedback");
  const pinNewBoxes = container.querySelector("#pin-new-boxes");
  const pinConfirmBoxes = container.querySelector("#pin-confirm-boxes");
  renderPinBoxes(pinNewBoxes);
  renderPinBoxes(pinConfirmBoxes);

  container.querySelector("#pin-enabled-toggle").addEventListener("change", async (e) => {
    if (e.target.checked) {
      pinFields.classList.remove("hidden");
    } else {
      await api.clearPin(profileId);
      pinFields.classList.add("hidden");
      pinFeedback.innerHTML = '<div class="feedback-banner green">PIN removed.</div>';
    }
  });

  container.querySelector("#pin-save").addEventListener("click", async () => {
    const pin = readPinBoxes(pinNewBoxes);
    const confirm = readPinBoxes(pinConfirmBoxes);
    if (!/^\d{6}$/.test(pin)) {
      pinFeedback.innerHTML = '<div class="feedback-banner red">PIN must be exactly 6 digits.</div>';
      return;
    }
    if (pin !== confirm) {
      pinFeedback.innerHTML = '<div class="feedback-banner red">PINs do not match.</div>';
      return;
    }
    await api.setPin(profileId, pin);
    pinFeedback.innerHTML = '<div class="feedback-banner green">PIN saved.</div>';
  });
}

function renderDangerZoneCard(profileId, onProfileDeleted) {
  const dangerZone = document.getElementById("danger-zone-card");
  dangerZone.innerHTML = `
    <details>
      <summary>Danger zone</summary>
      <p class="summary-sub">Permanently deletes this profile and all of its data. Cannot be undone.</p>
      <button class="danger-button" id="delete-profile">Delete this profile</button>
    </details>
  `;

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

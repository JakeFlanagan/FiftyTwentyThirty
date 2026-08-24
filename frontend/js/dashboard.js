import * as api from "./api.js";
import { getProfile, setProfile, clearProfile, onChange, escapeHtml } from "./state.js";
import { renderPinBoxes, readPinBoxes, clearPinBoxes } from "./pin-input.js";
import { initTheme } from "./theme.js";
import { renderIncome } from "./income.js";
import { renderBuckets } from "./buckets.js";
import { renderPots } from "./pots.js";
import { renderNoticeBoard } from "./notice-board.js";
import { renderSettings } from "./settings.js";
import { renderImportExport } from "./import.js";
import { openModal, closeModal } from "./modal.js";
import { openBurnCalcModal } from "./burn-calc.js";

let currentProfileId = null;

async function showProfilePicker() {
  const picker = document.getElementById("profile-picker");
  const choice = document.getElementById("profile-choice");
  const profiles = await api.getProfiles();
  choice.innerHTML = "";
  profiles.forEach((profile) => {
    const button = document.createElement("button");
    button.textContent = profile.pin_enabled ? `🔒 ${profile.name}` : profile.name;
    button.addEventListener("click", () => {
      if (profile.pin_enabled) {
        openPinEntryModal(profile);
      } else {
        enterProfile(profile);
      }
    });
    choice.appendChild(button);
  });
  const addButton = document.createElement("button");
  addButton.className = "profile-add-button";
  addButton.setAttribute("aria-label", "Add profile");
  addButton.textContent = "+";
  addButton.addEventListener("click", openAddProfileModal);
  choice.appendChild(addButton);
  picker.classList.remove("hidden");
}

function enterProfile(profile) {
  setProfile(profile.id, profile.name);
  document.getElementById("profile-picker").classList.add("hidden");
  startDashboard(profile.id, profile.name);
}

function openPinEntryModal(profile) {
  openModal(
    `
      <div class="pin-unlock-body">
        <h3>Enter PIN for ${escapeHtml(profile.name)}</h3>
        <div id="pin-entry-boxes"></div>
        <div id="pin-entry-feedback"></div>
        <p class="summary-sub modal-footer-links">
          <a href="#" id="pin-forgot-link">Forgot PIN?</a> &middot;
          <a href="#" id="pin-switch-link">Not ${escapeHtml(profile.name)}? Switch profile</a>
        </p>
      </div>
    `,
    (body) => {
      const boxesContainer = body.querySelector("#pin-entry-boxes");
      const feedback = body.querySelector("#pin-entry-feedback");

      const submit = async () => {
        const pin = readPinBoxes(boxesContainer);
        const result = await api.verifyPin(profile.id, pin);
        if (result.ok) {
          closeModal();
          enterProfile(profile);
        } else {
          feedback.innerHTML = '<div class="feedback-banner red">Incorrect PIN.</div>';
          clearPinBoxes(boxesContainer);
        }
      };

      renderPinBoxes(boxesContainer, { autofocus: true, onComplete: submit });
      body.querySelector("#pin-forgot-link").addEventListener("click", (e) => {
        e.preventDefault();
        openPinResetModal(profile);
      });
      body.querySelector("#pin-switch-link").addEventListener("click", (e) => {
        e.preventDefault();
        closeModal();
      });
    }
  );
}

function openPinResetModal(profile) {
  openModal(
    `
      <h3>Reset PIN for ${escapeHtml(profile.name)}</h3>
      <p class="summary-sub">Enter the admin reset key configured for this server.</p>
      <label>Reset key<input id="pin-reset-key" type="password"></label>
      <div id="pin-reset-feedback"></div>
      <div class="modal-actions">
        <button class="secondary-button" id="pin-reset-cancel">Cancel</button>
        <button class="primary-button" id="pin-reset-submit">Reset PIN</button>
      </div>
    `,
    (body) => {
      const feedback = body.querySelector("#pin-reset-feedback");
      body.querySelector("#pin-reset-cancel").addEventListener("click", closeModal);
      body.querySelector("#pin-reset-submit").addEventListener("click", async () => {
        const resetKey = body.querySelector("#pin-reset-key").value;
        try {
          await api.resetPin(profile.id, resetKey);
          closeModal();
          enterProfile(profile);
        } catch (err) {
          feedback.innerHTML = `<div class="feedback-banner red">${err.message}</div>`;
        }
      });
    }
  );
}

function openAddProfileModal() {
  openModal(
    `
      <h3>Add profile</h3>
      <label>Name<input id="new-profile-name"></label>
      <label class="pin-toggle-row"><input type="checkbox" id="new-profile-pin-toggle"> Set a 6-digit PIN</label>
      <div id="new-profile-pin-fields" class="hidden">
        <label>PIN</label>
        <div id="new-profile-pin-boxes"></div>
        <label>Confirm PIN</label>
        <div id="new-profile-pin-confirm-boxes"></div>
      </div>
      <div id="new-profile-feedback"></div>
      <div class="modal-actions">
        <button class="secondary-button" id="new-profile-cancel">Cancel</button>
        <button class="primary-button" id="new-profile-save">Save</button>
      </div>
    `,
    (body) => {
      const pinFields = body.querySelector("#new-profile-pin-fields");
      const feedback = body.querySelector("#new-profile-feedback");
      const pinBoxes = body.querySelector("#new-profile-pin-boxes");
      const pinConfirmBoxes = body.querySelector("#new-profile-pin-confirm-boxes");
      renderPinBoxes(pinBoxes);
      renderPinBoxes(pinConfirmBoxes);
      body.querySelector("#new-profile-pin-toggle").addEventListener("change", (e) => {
        pinFields.classList.toggle("hidden", !e.target.checked);
      });
      body.querySelector("#new-profile-cancel").addEventListener("click", closeModal);
      body.querySelector("#new-profile-save").addEventListener("click", async () => {
        const name = body.querySelector("#new-profile-name").value.trim();
        if (!name) return;
        const wantsPin = body.querySelector("#new-profile-pin-toggle").checked;
        let pin = null;
        if (wantsPin) {
          pin = readPinBoxes(pinBoxes);
          const confirm = readPinBoxes(pinConfirmBoxes);
          if (!/^\d{6}$/.test(pin)) {
            feedback.innerHTML = '<div class="feedback-banner red">PIN must be exactly 6 digits.</div>';
            return;
          }
          if (pin !== confirm) {
            feedback.innerHTML = '<div class="feedback-banner red">PINs do not match.</div>';
            return;
          }
        }
        const created = await api.createProfile(name);
        if (wantsPin) {
          await api.setPin(created.id, pin);
        }
        closeModal();
        showProfilePicker();
      });
    }
  );
}

function returnToPicker() {
  currentProfileId = null;
  clearProfile();
  TABS.forEach((tab) => document.getElementById(`${tab}-view`).classList.add("hidden"));
  showProfilePicker();
}

const TABS = ["dashboard", "budget", "savings", "investments", "settings"];

function wireNav() {
  TABS.forEach((tab) => {
    document.getElementById(`nav-${tab}`).addEventListener("click", () => {
      TABS.forEach((other) => {
        document.getElementById(`nav-${other}`).classList.toggle("active", other === tab);
        document.getElementById(`${other}-view`).classList.toggle("hidden", other !== tab);
      });
    });
  });
  document.getElementById("switch-profile").addEventListener("click", returnToPicker);
  document.getElementById("calculator-toggle").addEventListener("click", () => {
    if (currentProfileId) openBurnCalcModal(currentProfileId);
  });
}

function resetToDashboardTab() {
  TABS.forEach((tab) => {
    document.getElementById(`nav-${tab}`).classList.toggle("active", tab === "dashboard");
    document.getElementById(`${tab}-view`).classList.toggle("hidden", tab !== "dashboard");
  });
}

function renderProfileSubtitle(name) {
  document.getElementById("profile-subtitle").textContent = `Profile: ${name}`;
}

async function refreshDashboard() {
  if (!currentProfileId) return;
  // renderBuckets injects the summary strip into a slot inside the income
  // card's markup, so the income card must exist in the DOM first.
  await renderIncome(currentProfileId);
  await Promise.all([
    renderBuckets(currentProfileId),
    renderPots(currentProfileId),
    renderNoticeBoard(currentProfileId),
  ]);
}

function startDashboard(id, name) {
  currentProfileId = id;
  renderProfileSubtitle(name);
  document.getElementById("profile-picker").classList.add("hidden");
  resetToDashboardTab();
  refreshDashboard();
  renderSettings(id, returnToPicker);
  renderImportExport(id);
}

document.addEventListener("DOMContentLoaded", async () => {
  initTheme();
  wireNav();
  onChange(refreshDashboard);

  const saved = getProfile();
  if (saved) {
    const profiles = await api.getProfiles();
    const match = profiles.find((p) => p.id === saved.id);
    if (match && match.pin_enabled) {
      clearProfile();
      await showProfilePicker();
      openPinEntryModal(match);
    } else if (match) {
      startDashboard(saved.id, saved.name);
    } else {
      clearProfile();
      await showProfilePicker();
    }
  } else {
    await showProfilePicker();
  }
});

import * as api from "./api.js";
import { getProfile, setProfile, clearProfile, onChange } from "./state.js";
import { initTheme } from "./theme.js";
import { renderIncome } from "./income.js";
import { renderBuckets } from "./buckets.js";
import { renderPots } from "./pots.js";
import { renderSettings } from "./settings.js";
import { renderImportExport } from "./import.js";
import { openModal, closeModal } from "./modal.js";

let currentProfileId = null;

async function showProfilePicker() {
  const picker = document.getElementById("profile-picker");
  const choice = document.getElementById("profile-choice");
  const profiles = await api.getProfiles();
  choice.innerHTML = "";
  profiles.forEach((profile) => {
    const button = document.createElement("button");
    button.textContent = profile.name;
    button.addEventListener("click", () => {
      setProfile(profile.id, profile.name);
      picker.classList.add("hidden");
      startDashboard(profile.id, profile.name);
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

function openAddProfileModal() {
  openModal(
    `
      <h3>Add profile</h3>
      <label>Name<input id="new-profile-name"></label>
      <div class="modal-actions">
        <button class="secondary-button" id="new-profile-cancel">Cancel</button>
        <button class="primary-button" id="new-profile-save">Save</button>
      </div>
    `,
    (body) => {
      body.querySelector("#new-profile-cancel").addEventListener("click", closeModal);
      body.querySelector("#new-profile-save").addEventListener("click", async () => {
        const name = body.querySelector("#new-profile-name").value.trim();
        if (!name) return;
        await api.createProfile(name);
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
  await Promise.all([renderIncome(currentProfileId), renderBuckets(currentProfileId), renderPots(currentProfileId)]);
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
    startDashboard(saved.id, saved.name);
  } else {
    await showProfilePicker();
  }
});

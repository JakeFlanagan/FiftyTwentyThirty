import * as api from "./api.js";
import { notifyChange, escapeHtml } from "./state.js";
import { openModal, closeModal } from "./modal.js";

export async function renderPots(profileId) {
  const pots = await api.getPots(profileId);
  const container = document.getElementById("pots-section");

  container.innerHTML = `
    <h2>Saving Pots</h2>
    <div class="pots-grid" id="pots-grid"></div>
    <button class="add-button" id="add-pot">+ Add pot</button>
  `;

  const grid = container.querySelector("#pots-grid");
  pots.forEach((pot) => grid.appendChild(renderPotTile(profileId, pot)));

  container.querySelector("#add-pot").addEventListener("click", () => openPotModal(profileId, null));
}

function renderPotTile(profileId, pot) {
  const tile = document.createElement("div");
  tile.className = "pot-tile";

  const balanceClass = pot.balance < 0 ? "negative" : pot.target && pot.balance > pot.target ? "amber" : "";
  const pct = pot.target ? Math.max(0, Math.min((pot.balance / pot.target) * 100, 100)) : 0;
  const barClass = pot.balance < 0 ? "red" : pot.target && pot.balance > pot.target ? "amber" : "";
  const meta = pot.target
    ? `£${pot.balance.toFixed(2)} / £${pot.target.toFixed(2)}`
    : "No target set";

  tile.innerHTML = `
    <div class="pot-name">${escapeHtml(pot.name)}</div>
    <div class="pot-balance ${balanceClass}">£${pot.balance.toFixed(2)}</div>
    <div class="pot-progress-area">
      <div class="progress-track"><div class="progress-fill ${barClass}" style="width: ${pct}%"></div></div>
      <div class="pot-meta ${pot.target ? "" : "pot-meta-hidden"}">${meta}</div>
    </div>
  `;

  tile.addEventListener("click", () => openPotModal(profileId, pot));

  return tile;
}

function openPotModal(profileId, existing) {
  openModal(
    `
      <h3>${existing ? "Edit" : "Add"} pot</h3>
      <label>Name<input id="pot-name" value="${existing ? escapeHtml(existing.name) : ""}"></label>
      <label>Balance (£)<input id="pot-balance" type="number" step="0.01" value="${existing ? existing.balance : "0"}"></label>
      <label>Target (£, optional)<input id="pot-target" type="number" step="0.01" value="${existing && existing.target ? existing.target : ""}"></label>
      <div class="modal-actions">
        ${existing && !existing.is_general ? '<button class="danger-button" id="pot-delete">Delete</button>' : ""}
        <button class="secondary-button" id="pot-cancel">Cancel</button>
        <button class="primary-button" id="pot-save">Save</button>
      </div>
    `,
    (body) => {
      body.querySelector("#pot-cancel").addEventListener("click", closeModal);
      if (existing && !existing.is_general) {
        body.querySelector("#pot-delete").addEventListener("click", async () => {
          await api.deletePot(profileId, existing.id);
          closeModal();
          notifyChange();
        });
      }
      body.querySelector("#pot-save").addEventListener("click", async () => {
        const targetRaw = body.querySelector("#pot-target").value;
        const data = {
          name: body.querySelector("#pot-name").value.trim(),
          balance: parseFloat(body.querySelector("#pot-balance").value || "0"),
          target: targetRaw === "" ? null : parseFloat(targetRaw),
        };
        if (existing) {
          await api.updatePot(profileId, existing.id, data);
        } else {
          await api.createPot(profileId, data);
        }
        closeModal();
        notifyChange();
      });
    }
  );
}

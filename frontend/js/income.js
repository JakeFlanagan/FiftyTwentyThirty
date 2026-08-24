import * as api from "./api.js";
import { notifyChange, escapeHtml } from "./state.js";
import { openModal, closeModal } from "./modal.js";
import { renderScheduleFields, readScheduleFields, describeSchedule, formatNextDate } from "./schedule.js";

export async function renderIncome(profileId) {
  const container = document.getElementById("income-card");
  const income = await api.getIncome(profileId);
  const total = income.reduce((sum, src) => sum + src.amount, 0);

  container.innerHTML = `
    <div class="income-header">
      <div>
        <h2>Income</h2>
        <div class="income-total">£${total.toFixed(2)}</div>
      </div>
      <div class="income-summary" id="income-summary-slot"></div>
    </div>
    <div class="income-list" id="income-list"></div>
    <button class="add-button" id="add-income">+ Add income source</button>
  `;

  const list = container.querySelector("#income-list");
  income.forEach((src) => {
    const row = document.createElement("div");
    row.className = "income-row";
    row.innerHTML = `
      <span class="income-name">
        📅 ${escapeHtml(src.name)}
        <span class="item-schedule">${describeSchedule(src.schedule)}</span>
        <span class="item-next">Next: ${formatNextDate(src.next_date)}</span>
      </span>
      <span class="income-amount">£${src.amount.toFixed(2)}</span>
    `;
    row.addEventListener("click", () => openIncomeModal(profileId, src));
    list.appendChild(row);
  });

  container.querySelector("#add-income").addEventListener("click", () => openIncomeModal(profileId, null));
}

function openIncomeModal(profileId, existing) {
  openModal(
    `
      <h3>${existing ? "Edit" : "Add"} income source</h3>
      <label>Name<input id="income-name" value="${existing ? escapeHtml(existing.name) : ""}"></label>
      <label>Amount (£)<input id="income-amount" type="number" step="0.01" value="${existing ? existing.amount : ""}"></label>
      <div id="income-schedule-fields"></div>
      <div class="modal-actions">
        ${existing ? '<button class="danger-button" id="income-delete">Delete</button>' : ""}
        <button class="secondary-button" id="income-cancel">Cancel</button>
        <button class="primary-button" id="income-save">Save</button>
      </div>
    `,
    (body) => {
      renderScheduleFields(body.querySelector("#income-schedule-fields"), existing ? existing.schedule : null);

      body.querySelector("#income-cancel").addEventListener("click", closeModal);
      if (existing) {
        body.querySelector("#income-delete").addEventListener("click", async () => {
          await api.deleteIncome(profileId, existing.id);
          closeModal();
          notifyChange();
        });
      }
      body.querySelector("#income-save").addEventListener("click", async () => {
        const data = {
          name: body.querySelector("#income-name").value.trim(),
          amount: parseFloat(body.querySelector("#income-amount").value),
          schedule: readScheduleFields(body.querySelector("#income-schedule-fields")),
        };
        if (existing) {
          await api.updateIncome(profileId, existing.id, data);
        } else {
          await api.createIncome(profileId, data);
        }
        closeModal();
        notifyChange();
      });
    }
  );
}

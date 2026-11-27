import * as api from "./api.js";
import { notifyChange, escapeHtml } from "./state.js";
import { openModal, closeModal } from "./modal.js";
import { renderScheduleFields, readScheduleFields, describeSchedule, formatNextDate } from "./schedule.js";

const BUCKET_SUBTITLES = {
  needs: "Bills and essentials",
  wants: "Fun and flexible spending",
  savings: "Building your future",
};

export async function renderBuckets(profileId) {
  const [summary, lineItems, settings] = await Promise.all([
    api.getSummary(profileId),
    api.getLineItems(profileId),
    api.getSettings(profileId),
  ]);
  const labels = { needs: settings.needs_label, wants: settings.wants_label, savings: settings.savings_label };

  renderSummaryStrip(summary, labels);

  Object.keys(BUCKET_SUBTITLES).forEach((bucket) => {
    renderBucketCard(
      profileId,
      bucket,
      labels[bucket],
      summary.buckets[bucket],
      lineItems.filter((item) => item.bucket === bucket)
    );
  });
}

function renderSummaryStrip(summary, labels) {
  const container = document.getElementById("income-summary-slot");
  const freeClass = summary.free < 0 ? "negative" : "";
  container.innerHTML = `
    <div class="summary-headline ${freeClass}">£${summary.free.toFixed(2)} Unallocated</div>
    <div class="summary-sub">£${summary.used.toFixed(2)} used of £${summary.total_income.toFixed(2)} income</div>
    <div class="summary-sub">
      ${escapeHtml(labels.needs)} ${(summary.buckets.needs.pct * 100).toFixed(0)}% &middot;
      ${escapeHtml(labels.wants)} ${(summary.buckets.wants.pct * 100).toFixed(0)}% &middot;
      ${escapeHtml(labels.savings)} ${(summary.buckets.savings.pct * 100).toFixed(0)}%
    </div>
  `;
}

function savingsGoalReached(data) {
  return data.target > 0 && data.actual >= data.target;
}

function progressColorClass(bucket, data) {
  if (bucket === "savings") {
    return savingsGoalReached(data) ? "" : "red";
  }
  if (data.available < 0) return "red";
  if (data.available === 0) return "amber";
  return "";
}

function spendLabel(bucket, data) {
  if (bucket === "savings") {
    if (savingsGoalReached(data)) {
      const over = data.actual > data.target ? ` &middot; £${(data.actual - data.target).toFixed(2)} over` : "";
      return { text: `£${data.actual.toFixed(2)} saved${over}`, tone: "positive" };
    }
    return { text: `£${data.actual.toFixed(2)} saved &middot; £${data.available.toFixed(2)} left`, tone: "neutral" };
  }
  if (data.available < 0) {
    return { text: `£${data.actual.toFixed(2)} spent &middot; £${Math.abs(data.available).toFixed(2)} over`, tone: "negative" };
  }
  return { text: `£${data.actual.toFixed(2)} spent &middot; £${data.available.toFixed(2)} left`, tone: "neutral" };
}

function renderBucketCard(profileId, bucket, label, data, items) {
  const container = document.getElementById(`bucket-${bucket}`);
  const subtitle = BUCKET_SUBTITLES[bucket];
  const pct = data.target > 0 ? data.actual / data.target : 0;
  const colorClass = progressColorClass(bucket, data);
  const spend = spendLabel(bucket, data);

  container.innerHTML = `
    <h2>${escapeHtml(label)}</h2>
    <div class="bucket-meta">${subtitle} &middot; target £${data.target.toFixed(2)} (${Math.round(data.target_pct * 100)}% of income)</div>
    <div class="progress-track"><div class="progress-fill ${colorClass}" style="width: ${Math.min(pct * 100, 100)}%"></div></div>
    <div class="spend-label ${spend.tone}">${spend.text}</div>
    <div class="line-item-list" id="line-items-${bucket}"></div>
  `;

  const list = container.querySelector(`#line-items-${bucket}`);
  const totalRow = document.createElement("div");
  totalRow.className = "line-item line-item-total";
  totalRow.innerHTML = `
    <span class="line-item-name">Total</span>
    <span class="line-item-amount">£${data.actual.toFixed(2)}</span>
  `;
  list.appendChild(totalRow);

  const addButton = document.createElement("button");
  addButton.className = "add-button";
  addButton.textContent = `+ Add ${label.toLowerCase()} item`;
  addButton.addEventListener("click", () => openLineItemModal(profileId, bucket, label, null));
  list.appendChild(addButton);

  items.forEach((item) => list.appendChild(renderLineItemRow(profileId, bucket, label, item)));
}

function renderLineItemRow(profileId, bucket, label, item) {
  const row = document.createElement("div");
  row.className = `line-item ${item.status}`;
  const showSchedule = bucket !== "savings" && item.schedule.type !== "none";
  row.innerHTML = `
    <span class="line-item-name">
      ${escapeHtml(item.name)}
      ${showSchedule ? `<span class="item-schedule">${describeSchedule(item.schedule)}</span>` : ""}
      ${showSchedule ? `<span class="item-next">Next: ${formatNextDate(item.next_date)}</span>` : ""}
    </span>
    <span class="line-item-amount">£${item.amount.toFixed(2)}</span>
  `;
  row.addEventListener("click", () => openLineItemModal(profileId, bucket, label, item));
  return row;
}

function openLineItemModal(profileId, bucket, label, existing) {
  const status = existing ? existing.status : "normal";
  const isSavings = bucket === "savings";
  openModal(
    `
      <h3>${existing ? "Edit" : "Add"} ${label.toLowerCase()} item</h3>
      <label>Name<input id="item-name" value="${existing ? escapeHtml(existing.name) : ""}"></label>
      <label>Amount (£)<input id="item-amount" type="number" step="0.01" value="${existing ? existing.amount : ""}"></label>
      <label>Status
        <select id="item-status">
          <option value="normal" ${status === "normal" ? "selected" : ""}>Normal</option>
          <option value="warning" ${status === "warning" ? "selected" : ""}>Warning</option>
          <option value="urgent" ${status === "urgent" ? "selected" : ""}>Urgent</option>
        </select>
      </label>
      ${isSavings ? "" : `
        <div id="item-schedule-fields"></div>
        <label class="pin-toggle-row hidden" id="item-board-toggle">
          <input type="checkbox" id="item-show-on-board" ${existing && existing.show_on_board ? "checked" : ""}>
          Show on Notice Board
        </label>
      `}
      <div id="item-feedback"></div>
      <div class="modal-actions">
        ${existing ? '<button class="danger-button" id="item-delete">Delete</button>' : ""}
        <button class="secondary-button" id="item-cancel">Cancel</button>
        <button class="primary-button" id="item-save">Save</button>
      </div>
    `,
    (body) => {
      let boardToggle = null;
      if (!isSavings) {
        renderScheduleFields(body.querySelector("#item-schedule-fields"), existing ? existing.schedule : null, { allowNone: true });
        boardToggle = body.querySelector("#item-board-toggle");
        const schedTypeSelect = body.querySelector("#sched-type");
        const syncBoardToggle = () => boardToggle.classList.toggle("hidden", schedTypeSelect.value !== "none");
        syncBoardToggle();
        schedTypeSelect.addEventListener("change", syncBoardToggle);
      }

      body.querySelector("#item-cancel").addEventListener("click", closeModal);
      if (existing) {
        body.querySelector("#item-delete").addEventListener("click", async () => {
          await api.deleteLineItem(profileId, existing.id);
          closeModal();
          notifyChange();
        });
      }
      body.querySelector("#item-save").addEventListener("click", async () => {
        const data = {
          bucket,
          name: body.querySelector("#item-name").value.trim(),
          amount: parseFloat(body.querySelector("#item-amount").value),
          status: body.querySelector("#item-status").value,
          schedule: isSavings ? { type: "none" } : readScheduleFields(body.querySelector("#item-schedule-fields")),
          show_on_board: isSavings ? false : body.querySelector("#item-show-on-board").checked,
        };
        try {
          if (existing) {
            await api.updateLineItem(profileId, existing.id, data);
          } else {
            await api.createLineItem(profileId, data);
          }
        } catch (err) {
          body.querySelector("#item-feedback").innerHTML = `<div class="feedback-banner red">${escapeHtml(err.message)}</div>`;
          return;
        }
        closeModal();
        notifyChange();
      });
    }
  );
}

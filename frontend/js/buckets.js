import * as api from "./api.js";
import { notifyChange, escapeHtml } from "./state.js";
import { openModal, closeModal } from "./modal.js";

const BUCKET_CONFIG = {
  needs: { label: "Needs", subtitle: "Bills and essentials", pct: 0.5 },
  wants: { label: "Wants", subtitle: "Fun and flexible spending", pct: 0.3 },
  savings: { label: "Savings", subtitle: "Building your future", pct: 0.2 },
};

export async function renderBuckets(profileId) {
  const [summary, lineItems] = await Promise.all([api.getSummary(profileId), api.getLineItems(profileId)]);

  renderSummaryStrip(summary);
  renderBurnCalcCard(summary.wants_burn_rate);

  Object.keys(BUCKET_CONFIG).forEach((bucket) => {
    renderBucketCard(
      profileId,
      bucket,
      summary.buckets[bucket],
      lineItems.filter((item) => item.bucket === bucket)
    );
  });
}

function renderSummaryStrip(summary) {
  const container = document.getElementById("summary-strip");
  const freeClass = summary.free < 0 ? "negative" : "";
  container.innerHTML = `
    <div>
      <div class="summary-headline ${freeClass}">£${summary.free.toFixed(2)} Unallocated</div>
      <div class="summary-sub">£${summary.used.toFixed(2)} used of £${summary.total_income.toFixed(2)} income</div>
    </div>
    <div class="summary-sub">
      Needs ${(summary.buckets.needs.pct * 100).toFixed(0)}% &middot;
      Wants ${(summary.buckets.wants.pct * 100).toFixed(0)}% &middot;
      Savings ${(summary.buckets.savings.pct * 100).toFixed(0)}%
    </div>
  `;
}

function progressColorClass(bucket, pct) {
  if (bucket === "savings") {
    if (pct >= 1) return "";
    if (pct >= 0.9) return "amber";
    return "red";
  }
  if (pct >= 1) return "red";
  if (pct >= 0.9) return "amber";
  return "";
}

function bucketFeedback(bucket, data, pct) {
  if (bucket === "savings") {
    if (data.target > 0 && data.actual >= data.target) {
      return { type: "green", text: "You've hit your savings goal!" };
    }
    return null;
  }
  const label = BUCKET_CONFIG[bucket].label;
  if (data.available < 0) {
    return {
      type: "red",
      text: `You're £${Math.abs(data.available).toFixed(2)} over your ${label} budget this month`,
    };
  }
  if (pct >= 0.9) {
    return { type: "amber", text: `You're getting close to your ${label} budget` };
  }
  return null;
}

function renderBucketCard(profileId, bucket, data, items) {
  const container = document.getElementById(`bucket-${bucket}`);
  const config = BUCKET_CONFIG[bucket];
  const pct = data.target > 0 ? data.actual / data.target : 0;
  const colorClass = progressColorClass(bucket, pct);
  const feedback = bucketFeedback(bucket, data, pct);
  const availableClass = data.available < 0 ? "negative" : "";

  container.innerHTML = `
    <h2>${config.label}</h2>
    <div class="bucket-meta">${config.subtitle} &middot; target £${data.target.toFixed(2)} (${Math.round(config.pct * 100)}% of income)</div>
    <div class="progress-track"><div class="progress-fill ${colorClass}" style="width: ${Math.min(pct * 100, 100)}%"></div></div>
    ${feedback ? `<div class="feedback-banner ${feedback.type}">${feedback.text}</div>` : ""}
    <div class="available-headline ${availableClass}">£${data.available.toFixed(2)} available to spend</div>
    <div class="line-item-list" id="line-items-${bucket}"></div>
    <button class="add-button" id="add-item-${bucket}">+ Add ${config.label.toLowerCase()} item</button>
  `;

  const list = container.querySelector(`#line-items-${bucket}`);
  items.forEach((item) => list.appendChild(renderLineItemRow(profileId, bucket, item)));

  container.querySelector(`#add-item-${bucket}`).addEventListener("click", () => openLineItemModal(profileId, bucket, null));
}

function renderBurnCalcCard(burnRate) {
  const container = document.getElementById("burn-calc-card");
  container.innerHTML = `
    <h2>Calculator - Burn Rate</h2>
    <div class="burn-calc">
      <label>Spending money left (£)<input type="number" step="0.01" min="0" id="burn-calc-input" placeholder="0.00"></label>
      <div class="burn-rate">
        <div><span id="burn-calc-daily">£0.00</span><small>per day</small></div>
        <div><span id="burn-calc-weekly">£0.00</span><small>per week</small></div>
        <div><span>${burnRate.days_remaining}</span><small>days left</small></div>
      </div>
    </div>
  `;

  const input = container.querySelector("#burn-calc-input");
  const dailyEl = container.querySelector("#burn-calc-daily");
  const weeklyEl = container.querySelector("#burn-calc-weekly");
  input.addEventListener("input", () => {
    const amount = parseFloat(input.value);
    if (!amount || amount <= 0 || burnRate.days_remaining <= 0) {
      dailyEl.textContent = "£0.00";
      weeklyEl.textContent = "£0.00";
      return;
    }
    const daily = amount / burnRate.days_remaining;
    const weekly = Math.min(daily * 7, amount);
    dailyEl.textContent = `£${daily.toFixed(2)}`;
    weeklyEl.textContent = `£${weekly.toFixed(2)}`;
  });
}

function renderLineItemRow(profileId, bucket, item) {
  const row = document.createElement("div");
  row.className = `line-item ${item.status}`;
  row.innerHTML = `
    <span class="line-item-name">${escapeHtml(item.name)}</span>
    <span class="line-item-amount">£${item.amount.toFixed(2)}</span>
  `;
  row.addEventListener("click", () => openLineItemModal(profileId, bucket, item));
  return row;
}

function openLineItemModal(profileId, bucket, existing) {
  const status = existing ? existing.status : "normal";
  openModal(
    `
      <h3>${existing ? "Edit" : "Add"} ${BUCKET_CONFIG[bucket].label.toLowerCase()} item</h3>
      <label>Name<input id="item-name" value="${existing ? escapeHtml(existing.name) : ""}"></label>
      <label>Amount (£)<input id="item-amount" type="number" step="0.01" value="${existing ? existing.amount : ""}"></label>
      <label>Status
        <select id="item-status">
          <option value="normal" ${status === "normal" ? "selected" : ""}>Normal</option>
          <option value="warning" ${status === "warning" ? "selected" : ""}>Warning</option>
          <option value="urgent" ${status === "urgent" ? "selected" : ""}>Urgent</option>
        </select>
      </label>
      <div class="modal-actions">
        ${existing ? '<button class="danger-button" id="item-delete">Delete</button>' : ""}
        <button class="secondary-button" id="item-cancel">Cancel</button>
        <button class="primary-button" id="item-save">Save</button>
      </div>
    `,
    (body) => {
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
        };
        if (existing) {
          await api.updateLineItem(profileId, existing.id, data);
        } else {
          await api.createLineItem(profileId, data);
        }
        closeModal();
        notifyChange();
      });
    }
  );
}

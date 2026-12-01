// Edit dialogs shared by every page: income, bills/spending/savings items,
// accounts, pots and balances.
import * as api from "./api.js";
import { escapeHtml, notifyChange } from "./state.js";
import { openModal, closeModal } from "./modal.js";
import { renderScheduleFields, readScheduleFields } from "./schedule.js";
import { ROLE_LABELS, money } from "./format.js";

const DEFAULT_ROLE = { income: "income", needs: "bills", wants: "spending", savings: "savings" };

function personSelect(profiles, selectedId, label = "Person") {
  return `
    <label class="field">${label}
      <select id="ed-person">
        ${profiles.map((p) => `<option value="${p.id}" ${p.id === selectedId ? "selected" : ""}>${escapeHtml(p.name)}</option>`).join("")}
      </select>
    </label>`;
}

function accountOptions(accounts, profiles, selectedId) {
  const groups = profiles
    .map((p) => {
      const own = accounts.filter((a) => a.profile_id === p.id);
      if (!own.length) return "";
      return `<optgroup label="${escapeHtml(p.name)}">${own
        .map((a) => `<option value="${a.id}" ${a.id === selectedId ? "selected" : ""}>${escapeHtml(p.name)} ${escapeHtml(a.name)}${a.bank ? ` (${escapeHtml(a.bank)})` : ""}</option>`)
        .join("")}</optgroup>`;
    })
    .join("");
  return `<option value="">No account</option>${groups}`;
}

function guessAccount(accounts, profileId, kind) {
  const role = DEFAULT_ROLE[kind];
  const match = accounts.find((a) => a.profile_id === profileId && a.role === role);
  return match ? match.id : null;
}

function readNumber(body, selector) {
  const raw = body.querySelector(selector).value.trim();
  if (raw === "") return NaN;
  return parseFloat(raw.replace(/[£,\s]/g, ""));
}

function showError(body, message) {
  body.querySelector("#ed-feedback").innerHTML = `<div class="notice red">${escapeHtml(message)}</div>`;
}

async function guarded(body, fn) {
  try {
    await fn();
    closeModal();
    notifyChange();
  } catch (err) {
    showError(body, err.message);
  }
}

function actions(existing, deleteLabel = "Delete") {
  return `
    <div id="ed-feedback"></div>
    <div class="form-actions">
      ${existing ? `<button type="button" class="btn btn-danger" id="ed-delete">${deleteLabel}</button><span class="spacer"></span>` : ""}
      <button type="button" class="btn" id="ed-cancel">Cancel</button>
      <button type="submit" class="btn btn-primary" id="ed-save">Save</button>
    </div>`;
}

function wire(body, { onSave, onDelete }) {
  body.querySelector("#ed-cancel").addEventListener("click", closeModal);
  const del = body.querySelector("#ed-delete");
  if (del && onDelete) {
    del.addEventListener("click", () => {
      if (del.dataset.armed) {
        guarded(body, onDelete);
      } else {
        del.dataset.armed = "1";
        del.textContent = "Click again to delete";
      }
    });
  }
  body.querySelector("form").addEventListener("submit", (e) => {
    e.preventDefault();
    guarded(body, onSave);
  });
}

export function openIncomeModal({ profiles, accounts, profileId, existing = null, choosePerson = false }) {
  const accountId = existing ? existing.account_id : guessAccount(accounts, profileId, "income");
  openModal(
    `
    <h3>${existing ? "Edit" : "Add"} income</h3>
    <form class="form" novalidate>
      ${choosePerson || existing ? personSelect(profiles, profileId, "Whose income") : ""}
      <label class="field">Name<input id="ed-name" value="${existing ? escapeHtml(existing.name) : ""}" required></label>
      <div class="form-row">
        <label class="field">Amount £<input id="ed-amount" class="num-input" inputmode="decimal" value="${existing ? existing.amount.toFixed(2) : ""}"></label>
        <label class="field">Lands in<select id="ed-account">${accountOptions(accounts, profiles, accountId)}</select></label>
      </div>
      <div id="ed-schedule" class="form"></div>
      ${actions(existing)}
    </form>`,
    (body) => {
      renderScheduleFields(body.querySelector("#ed-schedule"), existing ? existing.schedule : null);
      const pidOf = () => (body.querySelector("#ed-person") ? parseInt(body.querySelector("#ed-person").value, 10) : profileId);
      wire(body, {
        onSave: async () => {
          const data = {
            name: body.querySelector("#ed-name").value.trim(),
            amount: readNumber(body, "#ed-amount"),
            schedule: readScheduleFields(body.querySelector("#ed-schedule")),
            account_id: body.querySelector("#ed-account").value ? parseInt(body.querySelector("#ed-account").value, 10) : null,
            profile_id: pidOf(),
          };
          if (!data.name) throw new Error("Give it a name.");
          if (Number.isNaN(data.amount)) throw new Error("Enter an amount.");
          if (existing) await api.updateIncome(profileId, existing.id, data);
          else await api.createIncome(pidOf(), data);
        },
        onDelete: existing ? () => api.deleteIncome(profileId, existing.id) : null,
      });
    }
  );
}

export function openLineItemModal({ profiles, accounts, profileId, bucket, labels, existing = null, choosePerson = false }) {
  const isSavings = bucket === "savings";
  const accountId = existing ? existing.account_id : guessAccount(accounts, profileId, bucket);
  const status = existing ? existing.status : "normal";
  const label = (labels && labels[bucket]) || { needs: "Bill", wants: "Spending item", savings: "Savings item" }[bucket];
  openModal(
    `
    <h3>${existing ? "Edit" : "Add"} item <span class="muted">· ${escapeHtml(label)}</span></h3>
    <form class="form" novalidate>
      <div class="form-row">
        ${choosePerson || existing ? personSelect(profiles, profileId, "Who it's for") : ""}
        ${isSavings ? "" : `<label class="field">Counts as
          <select id="ed-bucket">
            <option value="needs" ${bucket === "needs" ? "selected" : ""}>${escapeHtml((labels && labels.needs) || "Needs")}</option>
            <option value="wants" ${bucket === "wants" ? "selected" : ""}>${escapeHtml((labels && labels.wants) || "Wants")}</option>
          </select></label>`}
      </div>
      <label class="field">Name<input id="ed-name" value="${existing ? escapeHtml(existing.name) : ""}"></label>
      <div class="form-row">
        <label class="field">Amount £<input id="ed-amount" class="num-input" inputmode="decimal" value="${existing ? existing.amount.toFixed(2) : ""}"></label>
        <label class="field">${isSavings ? "Goes to" : "Paid from"}<select id="ed-account">${accountOptions(accounts, profiles, accountId)}</select></label>
      </div>
      ${isSavings ? "" : `<label class="check"><input type="checkbox" id="ed-essential" ${existing && existing.essential ? "checked" : ""}> Essential: must be paid whatever happens</label>`}
      <label class="field">Flag
        <select id="ed-status">
          <option value="normal" ${status === "normal" ? "selected" : ""}>Normal</option>
          <option value="warning" ${status === "warning" ? "selected" : ""}>Warning</option>
          <option value="urgent" ${status === "urgent" ? "selected" : ""}>Urgent</option>
        </select>
      </label>
      ${isSavings ? '<p class="section-note">Savings are allocations, so they carry no date and stay off the timeline.</p>' : '<div id="ed-schedule" class="form"></div>'}
      ${actions(existing)}
    </form>`,
    (body) => {
      if (!isSavings) {
        renderScheduleFields(body.querySelector("#ed-schedule"), existing ? existing.schedule : null, { allowNone: true });
      }
      const pidOf = () => (body.querySelector("#ed-person") ? parseInt(body.querySelector("#ed-person").value, 10) : profileId);
      wire(body, {
        onSave: async () => {
          const data = {
            bucket: body.querySelector("#ed-bucket") ? body.querySelector("#ed-bucket").value : bucket,
            essential: !!(body.querySelector("#ed-essential") && body.querySelector("#ed-essential").checked),
            profile_id: pidOf(),
            name: body.querySelector("#ed-name").value.trim(),
            amount: readNumber(body, "#ed-amount"),
            status: body.querySelector("#ed-status").value,
            schedule: isSavings ? { type: "none" } : readScheduleFields(body.querySelector("#ed-schedule")),
            show_on_board: false,
            account_id: body.querySelector("#ed-account").value ? parseInt(body.querySelector("#ed-account").value, 10) : null,
          };
          if (!data.name) throw new Error("Give it a name.");
          if (Number.isNaN(data.amount)) throw new Error("Enter an amount.");
          if (existing) await api.updateLineItem(profileId, existing.id, data);
          else await api.createLineItem(pidOf(), data);
        },
        onDelete: existing ? () => api.deleteLineItem(profileId, existing.id) : null,
      });
    }
  );
}

export function openAccountModal({ profiles, profileId, existing = null }) {
  const role = existing ? existing.role : "bills";
  openModal(
    `
    <h3>${existing ? "Edit" : "Add"} account</h3>
    <form class="form" novalidate>
      ${personSelect(profiles, existing ? existing.profile_id : profileId)}
      <div class="form-row">
        <label class="field">Name<input id="ed-name" value="${existing ? escapeHtml(existing.name) : ""}" placeholder="Bills"></label>
        <label class="field">Bank<input id="ed-bank" value="${existing ? escapeHtml(existing.bank) : ""}" placeholder="Starling"></label>
      </div>
      <div class="form-row">
        <label class="field">Role
          <select id="ed-role">
            ${Object.entries(ROLE_LABELS).map(([k, v]) => `<option value="${k}" ${k === role ? "selected" : ""}>${v}</option>`).join("")}
          </select>
        </label>
        <label class="field">Balance £<input id="ed-balance" class="num-input" inputmode="decimal" value="${existing ? existing.balance.toFixed(2) : "0.00"}"></label>
      </div>
      <label class="check"><input type="checkbox" id="ed-private" ${existing && existing.private ? "checked" : ""}> Private: don't track this account's balance or spending</label>
      <p class="section-note">For someone's own spending card. Money sent to it counts as spent, and the app never asks for its balance.</p>
      ${actions(existing, "Delete account")}
    </form>`,
    (body) => {
      wire(body, {
        onSave: async () => {
          const data = {
            name: body.querySelector("#ed-name").value.trim(),
            bank: body.querySelector("#ed-bank").value.trim(),
            role: body.querySelector("#ed-role").value,
            balance: readNumber(body, "#ed-balance"),
            profile_id: parseInt(body.querySelector("#ed-person").value, 10),
            private: body.querySelector("#ed-private").checked,
          };
          if (!data.name) throw new Error("Give the account a name.");
          if (data.private && Number.isNaN(data.balance)) data.balance = 0;
          if (Number.isNaN(data.balance)) throw new Error("Enter a balance.");
          if (existing) await api.updateAccount(existing.id, data);
          else await api.createAccount(data.profile_id, data);
        },
        onDelete: existing ? () => api.deleteAccount(existing.id) : null,
      });
    }
  );
}

export function openBalanceModal(account) {
  openModal(
    `
    <h3>Balance: ${escapeHtml(account.owner)} ${escapeHtml(account.name)}</h3>
    <form class="form" novalidate>
      <p class="section-note">Currently ${money(account.balance)}, last confirmed ${account.balance_updated ? escapeHtml(account.balance_updated) : "never"}. Saving marks it as checked today even if the figure hasn't changed.</p>
      <label class="field">Balance £<input id="ed-balance" class="num-input" inputmode="decimal" value="${account.balance.toFixed(2)}"></label>
      ${actions(null)}
    </form>`,
    (body) => {
      const input = body.querySelector("#ed-balance");
      input.focus();
      input.select();
      wire(body, {
        onSave: async () => {
          const balance = readNumber(body, "#ed-balance");
          if (Number.isNaN(balance)) throw new Error("Enter a balance.");
          await api.confirmBalance(account.id, balance);
        },
      });
    }
  );
}

export function openPotModal({ profileId, existing = null }) {
  const canDelete = existing && !existing.is_general;
  openModal(
    `
    <h3>${existing ? "Edit" : "Add"} pot</h3>
    <form class="form" novalidate>
      <label class="field">Name<input id="ed-name" value="${existing ? escapeHtml(existing.name) : ""}"></label>
      <div class="form-row">
        <label class="field">Balance £<input id="ed-balance" class="num-input" inputmode="decimal" value="${existing ? existing.balance.toFixed(2) : "0.00"}"></label>
        <label class="field">Target £<input id="ed-target" class="num-input" inputmode="decimal" value="${existing && existing.target != null ? existing.target.toFixed(2) : ""}" placeholder="optional"></label>
      </div>
      ${actions(canDelete)}
    </form>`,
    (body) => {
      wire(body, {
        onSave: async () => {
          const target = readNumber(body, "#ed-target");
          const data = {
            name: body.querySelector("#ed-name").value.trim(),
            balance: readNumber(body, "#ed-balance"),
            target: Number.isNaN(target) ? null : target,
          };
          if (!data.name) throw new Error("Give the pot a name.");
          if (Number.isNaN(data.balance)) throw new Error("Enter a balance.");
          if (existing) await api.updatePot(profileId, existing.id, data);
          else await api.createPot(profileId, data);
        },
        onDelete: canDelete ? () => api.deletePot(profileId, existing.id) : null,
      });
    }
  );
}

// prefill: { from_account_id, to_account_id, amount, date } for a suggested one-off top-up.
export function openTransferModal({ profiles, accounts, existing = null, prefill = null }) {
  const from = existing ? existing.from_account_id : prefill ? prefill.from_account_id : null;
  const to = existing ? existing.to_account_id : prefill ? prefill.to_account_id : null;
  const amount = existing ? existing.amount : prefill ? prefill.amount : null;
  const mode = existing ? existing.amount_mode || "fixed" : "fixed";
  const schedule = existing ? existing.schedule : prefill ? { type: "once", anchor_date: prefill.date } : null;
  openModal(
    `
    <h3>${existing ? "Edit" : "Plan"} transfer</h3>
    <form class="form" novalidate>
      <div class="form-row">
        <label class="field">From<select id="ed-from">${accountOptions(accounts, profiles, from).replace('<option value="">No account</option>', '<option value="">Choose…</option>')}</select></label>
        <label class="field">To<select id="ed-to">${accountOptions(accounts, profiles, to).replace('<option value="">No account</option>', '<option value="">Choose…</option>')}</select></label>
      </div>
      <div class="choice">
        <label><input type="radio" name="ed-mode" value="fixed" ${mode === "fixed" ? "checked" : ""}> <span>Fixed amount</span></label>
        <label><input type="radio" name="ed-mode" value="wants_weekly" ${mode === "wants_weekly" ? "checked" : ""}> <span>Their share of Wants<br><span class="muted tiny">The receiver's share of the household Wants, less their own Wants items, spread over the days to the next reset. Recalculated each time; a week that runs past the reset takes those days from the next month.</span></span></label>
        <label><input type="radio" name="ed-mode" value="line_weekly" ${mode === "line_weekly" ? "checked" : ""}> <span>Pay for bill lines<br><span class="muted tiny">For a food or fuel card: the monthly total of the lines ticked below, spread the same way. Those lines then come off the timeline, since this top-up stands in for them.</span></span></label>
      </div>
      <div id="ed-lines" class="hidden"></div>
      <div class="form-row">
        <label class="field" id="ed-amount-field">Amount £<input id="ed-amount" class="num-input" inputmode="decimal" value="${amount ? amount.toFixed(2) : ""}"></label>
        <label class="field">Label<input id="ed-name" value="${existing ? escapeHtml(existing.custom_name || "") : ""}" placeholder="optional"></label>
      </div>
      <div id="ed-schedule" class="form"></div>
      <p class="section-note">Moves between two of one person's accounts don't change their budget. Regular moves to someone else's account count as money out for one and in for the other.</p>
      ${actions(existing)}
    </form>`,
    (body) => {
      renderScheduleFields(body.querySelector("#ed-schedule"), schedule, { allowOnce: true });
      const modeNow = () => body.querySelector('input[name="ed-mode"]:checked').value;
      const linesBox = body.querySelector("#ed-lines");
      const chosen = new Set(existing ? existing.line_item_ids || [] : []);
      let linesLoaded = false;
      const loadLines = async () => {
        if (linesLoaded) return;
        linesLoaded = true;
        linesBox.innerHTML = '<p class="section-note">Loading bill lines…</p>';
        try {
          const hb = await api.getHousehold();
          const lines = hb.lines.filter((l) => l.bucket !== "savings").sort((a, b) => a.person.localeCompare(b.person) || a.name.localeCompare(b.name));
          linesBox.innerHTML = `<div class="field">Lines this top-up pays for<div class="checks">${lines
            .map((l) => `<label class="check"><input type="checkbox" data-line="${l.id}" ${chosen.has(l.id) ? "checked" : ""}> ${escapeHtml(l.person)}: ${escapeHtml(l.name)} <span class="muted mono">£${money(l.monthly)}/month</span></label>`)
            .join("")}</div></div>`;
        } catch (err) {
          linesBox.innerHTML = `<div class="notice red">${escapeHtml(err.message || err)}</div>`;
        }
      };
      const syncMode = () => {
        body.querySelector("#ed-amount-field").classList.toggle("hidden", modeNow() !== "fixed");
        linesBox.classList.toggle("hidden", modeNow() !== "line_weekly");
        if (modeNow() === "line_weekly") loadLines();
      };
      body.querySelectorAll('input[name="ed-mode"]').forEach((r) => r.addEventListener("change", syncMode));
      syncMode();
      wire(body, {
        onSave: async () => {
          const pick = (sel) => (body.querySelector(sel).value ? parseInt(body.querySelector(sel).value, 10) : null);
          const data = {
            name: body.querySelector("#ed-name").value.trim(),
            amount_mode: modeNow(),
            line_item_ids: [...body.querySelectorAll("[data-line]:checked")].map((c) => parseInt(c.dataset.line, 10)),
            amount: modeNow() === "fixed" ? readNumber(body, "#ed-amount") : null,
            from_account_id: pick("#ed-from"),
            to_account_id: pick("#ed-to"),
            schedule: readScheduleFields(body.querySelector("#ed-schedule")),
          };
          if (!data.from_account_id || !data.to_account_id) throw new Error("Choose both accounts.");
          if (data.from_account_id === data.to_account_id) throw new Error("From and to must be different accounts.");
          if (data.amount_mode === "fixed" && (Number.isNaN(data.amount) || data.amount <= 0)) throw new Error("Enter an amount.");
          if (data.amount_mode === "line_weekly" && !data.line_item_ids.length) throw new Error("Tick the lines this top-up pays for.");
          if (data.amount_mode !== "fixed" && data.schedule.type === "once") throw new Error("A worked-out amount needs a repeating schedule, e.g. every 1 week.");
          if (existing) await api.updateTransfer(existing.id, data);
          else await api.createTransfer(data);
        },
        onDelete: existing ? () => api.deleteTransfer(existing.id) : null,
      });
    }
  );
}

// Open the right editor for a timeline event.
export async function openEventEditor(event, profiles, accounts) {
  if (event.source.type === "transfer") {
    const list = await api.getTransfers();
    const existing = list.find((x) => x.id === event.source.id);
    if (existing) openTransferModal({ profiles, accounts, existing });
  } else if (event.source.type === "income") {
    const list = await api.getIncome(event.profile_id);
    const existing = list.find((x) => x.id === event.source.id);
    if (existing) openIncomeModal({ profiles, accounts, profileId: event.profile_id, existing });
  } else {
    const [list, settings] = await Promise.all([api.getLineItems(event.profile_id), api.getSettings(event.profile_id)]);
    const existing = list.find((x) => x.id === event.source.id);
    const labels = { needs: settings.needs_label, wants: settings.wants_label, savings: settings.savings_label };
    if (existing) openLineItemModal({ profiles, accounts, profileId: event.profile_id, bucket: existing.bucket, labels, existing });
  }
}

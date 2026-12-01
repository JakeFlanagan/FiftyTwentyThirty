import * as api from "./api.js";
import { escapeHtml, getFocusPerson, setFocusPerson } from "./state.js";
import { money, pct, sectionHead, shortDate } from "./format.js";
import { describeSchedule } from "./schedule.js";
import { openIncomeModal, openLineItemModal, openPotModal, openTransferModal } from "./editors.js";
import { renderHouseholdBudget } from "./household-budget.js";

const BUCKETS = ["needs", "wants", "savings"];

export async function renderBudget(container) {
  const [profiles, accounts] = await Promise.all([api.getProfiles(), api.getAccounts()]);
  let pid = getFocusPerson();
  if (!profiles.some((p) => p.id === pid)) pid = profiles[0].id;
  const person = profiles.find((p) => p.id === pid);
  const tabs = `
    <div class="person-tabs" role="group" aria-label="Person">
      ${profiles.map((p) => `<button type="button" data-person="${p.id}" aria-pressed="${p.id === pid}">${escapeHtml(p.name)}</button>`).join("")}
    </div>`;
  const wireTabs = () =>
    container.querySelectorAll("[data-person]").forEach((b) =>
      b.addEventListener("click", () => {
        setFocusPerson(parseInt(b.dataset.person, 10));
        renderBudget(container);
      })
    );
  if (person.kind === "household") {
    await renderHouseholdBudget(container, { profiles, accounts, pid, tabs });
    wireTabs();
    return;
  }

  const [income, items, pots, settings, summary, allTransfers] = await Promise.all([
    api.getIncome(pid), api.getLineItems(pid), api.getPots(pid), api.getSettings(pid), api.getSummary(pid), api.getTransfers(),
  ]);
  const transfers = allTransfers.filter((t) => t.from_profile_id === pid || t.to_profile_id === pid);
  const labels = { needs: settings.needs_label, wants: settings.wants_label, savings: settings.savings_label };
  const accName = new Map(accounts.map((a) => [a.id, `${a.owner} ${a.name}`]));
  const accCell = (id) => (id ? escapeHtml(accName.get(id) || "") : '<span class="amber">none</span>');

  container.innerHTML = `
    <div class="person-tabs" role="group" aria-label="Person">
      ${profiles.map((p) => `<button type="button" data-person="${p.id}" aria-pressed="${p.id === pid}">${escapeHtml(p.name)}</button>`).join("")}
    </div>

    <section class="section">
      ${sectionHead(1, `Income, ${escapeHtml(person.name)}`, '<div class="section-tools"><button type="button" class="btn" id="bd-add-income">Add income</button></div>')}
      <div class="scroll-x"><table class="lt">
        <thead><tr><th>Source</th><th>Repeats</th><th>Next</th><th>Lands in</th><th class="num">Amount £</th></tr></thead>
        <tbody>
          ${income.length ? income.map((x, i) => `
            <tr class="clickable" data-income="${i}">
              <td>${escapeHtml(x.name)}</td><td class="muted">${describeSchedule(x.schedule)}</td>
              <td class="mono">${shortDate(x.next_date)}</td><td>${accCell(x.account_id)}</td><td class="num">${money(x.amount)}</td>
            </tr>`).join("") : '<tr><td colspan="5" class="muted">No income yet.</td></tr>'}
          <tr class="tot"><td colspan="4">Total income for the cycle</td><td class="num">${money(summary.total_income)}</td></tr>
        </tbody>
      </table></div>
    </section>

    <section class="section">
      ${sectionHead(2, "Allocation")}
      <div class="scroll-x"><table class="lt">
        <thead><tr><th>Bucket</th><th class="num">Target %</th><th class="num">Target £</th><th class="num">Planned £</th><th class="num">Planned %</th><th class="num">Room left £</th></tr></thead>
        <tbody>
          ${BUCKETS.map((b) => {
            const s = summary.buckets[b];
            const over = b === "savings" ? s.actual < s.target : s.actual > s.target;
            return `<tr><td>${escapeHtml(labels[b])}</td><td class="num">${pct(s.target_pct, 0)}</td><td class="num">${money(s.target)}</td>
              <td class="num">${money(s.actual)}</td><td class="num ${over ? (b === "savings" ? "amber" : "red") : ""}">${pct(s.pct)}</td>
              <td class="num ${s.available < 0 ? "red" : ""}">${money(s.available)}</td></tr>`;
          }).join("")}
          ${summary.transfers_in ? `<tr><td colspan="3">From others (regular transfers)</td><td class="num">${money(summary.transfers_in, { sign: true })}</td><td colspan="2"></td></tr>` : ""}
          ${summary.transfers_out ? `<tr><td colspan="3">To others (regular transfers)</td><td class="num">${money(-summary.transfers_out)}</td><td colspan="2"></td></tr>` : ""}
          <tr class="tot"><td colspan="3">Unallocated</td><td class="num ${summary.free < 0 ? "red" : ""}">${money(summary.free)}</td><td colspan="2"></td></tr>
        </tbody>
      </table></div>
    </section>

    ${BUCKETS.map((b, n) => `
    <section class="section">
      ${sectionHead(3 + n, escapeHtml(labels[b]), `<div class="section-tools"><button type="button" class="btn" data-add-bucket="${b}">Add ${escapeHtml(labels[b].toLowerCase())} item</button></div>`)}
      <div class="scroll-x"><table class="lt">
        <thead><tr><th>Item</th>${b === "savings" ? "" : "<th>Repeats</th><th>Next</th>"}<th>${b === "savings" ? "Goes to" : "Paid from"}</th><th class="num">Amount £</th></tr></thead>
        <tbody>
          ${items.filter((x) => x.bucket === b).map((x) => `
            <tr class="clickable" data-item="${x.id}">
              <td>${escapeHtml(x.name)}${x.status !== "normal" ? ` <span class="${x.status === "urgent" ? "red" : "amber"} strong">${x.status}</span>` : ""}</td>
              ${b === "savings" ? "" : `<td class="muted">${describeSchedule(x.schedule)}</td><td class="mono">${x.next_date ? shortDate(x.next_date) : ""}</td>`}
              <td>${accCell(x.account_id)}</td><td class="num">${money(x.amount)}</td>
            </tr>`).join("") || `<tr><td colspan="${b === "savings" ? 3 : 5}" class="muted">Nothing here yet.</td></tr>`}
          <tr class="tot"><td colspan="${b === "savings" ? 2 : 4}">Total</td><td class="num">${money(summary.buckets[b].actual)}</td></tr>
        </tbody>
      </table></div>
    </section>`).join("")}

    <section class="section">
      ${sectionHead(6, "Transfers", '<div class="section-tools"><button type="button" class="btn" id="bd-add-transfer">Add transfer</button></div>')}
      <p class="section-note">Moves in and out of ${escapeHtml(person.name)}'s accounts. Only regular moves to or from someone else change the budget above.</p>
      <div class="scroll-x"><table class="lt">
        <thead><tr><th>From</th><th>To</th><th>Repeats</th><th>Next</th><th class="num">Amount £</th></tr></thead>
        <tbody>
          ${transfers.map((t) => {
            const out = t.from_profile_id === pid && t.to_profile_id !== pid;
            const inn = t.to_profile_id === pid && t.from_profile_id !== pid;
            return `<tr class="clickable" data-transfer="${t.id}">
              <td>${escapeHtml(t.from_name)}</td><td>${escapeHtml(t.to_name)}</td>
              <td class="muted">${describeSchedule(t.schedule)}</td><td class="mono">${t.next_date ? shortDate(t.next_date) : '<span class="muted">done</span>'}</td>
              <td class="num">${t.amount_mode !== "fixed" ? '<span class="muted">worked out</span>' : out ? money(-t.amount) : inn ? money(t.amount, { sign: true }) : money(t.amount)}</td>
            </tr>`;
          }).join("") || '<tr><td colspan="5" class="muted">No transfers.</td></tr>'}
        </tbody>
      </table></div>
    </section>

    <section class="section">
      ${sectionHead(7, "Savings pots", '<div class="section-tools"><button type="button" class="btn" id="bd-add-pot">Add pot</button></div>')}
      <div class="scroll-x"><table class="lt">
        <thead><tr><th>Pot</th><th class="num">Balance £</th><th class="num">Target £</th><th style="width:30%">Progress</th></tr></thead>
        <tbody>
          ${pots.map((p) => {
            const frac = p.target ? Math.max(0, Math.min(1, p.balance / p.target)) : 0;
            return `<tr class="clickable" data-pot="${p.id}">
              <td>${escapeHtml(p.name)}</td><td class="num ${p.balance < 0 ? "red" : ""}">${money(p.balance)}</td>
              <td class="num">${p.target != null ? money(p.target) : ""}</td>
              <td>${p.target ? `<div class="bar" style="margin-top:6px" role="img" aria-label="${pct(frac, 0)}% of target"><div class="bar-fill" style="width:${(frac * 100).toFixed(1)}%"></div></div>` : '<span class="muted">No target</span>'}</td>
            </tr>`;
          }).join("")}
          <tr class="tot"><td>Total</td><td class="num">${money(pots.reduce((s, p) => s + p.balance, 0))}</td><td colspan="2"></td></tr>
        </tbody>
      </table></div>
    </section>`;

  container.querySelectorAll("[data-person]").forEach((b) =>
    b.addEventListener("click", () => {
      setFocusPerson(parseInt(b.dataset.person, 10));
      renderBudget(container);
    })
  );
  container.querySelector("#bd-add-income").addEventListener("click", () => openIncomeModal({ profiles, accounts, profileId: pid }));
  container.querySelectorAll("[data-income]").forEach((tr) =>
    tr.addEventListener("click", () => openIncomeModal({ profiles, accounts, profileId: pid, existing: income[parseInt(tr.dataset.income, 10)] }))
  );
  container.querySelectorAll("[data-add-bucket]").forEach((btn) =>
    btn.addEventListener("click", () => openLineItemModal({ profiles, accounts, profileId: pid, bucket: btn.dataset.addBucket, labels }))
  );
  const itemById = new Map(items.map((x) => [x.id, x]));
  container.querySelectorAll("[data-item]").forEach((tr) =>
    tr.addEventListener("click", () => {
      const existing = itemById.get(parseInt(tr.dataset.item, 10));
      openLineItemModal({ profiles, accounts, profileId: pid, bucket: existing.bucket, labels, existing });
    })
  );
  container.querySelector("#bd-add-transfer").addEventListener("click", () => openTransferModal({ profiles, accounts }));
  const transferById = new Map(transfers.map((t) => [t.id, t]));
  container.querySelectorAll("[data-transfer]").forEach((tr) =>
    tr.addEventListener("click", () => openTransferModal({ profiles, accounts, existing: transferById.get(parseInt(tr.dataset.transfer, 10)) }))
  );
  container.querySelector("#bd-add-pot").addEventListener("click", () => openPotModal({ profileId: pid }));
  const potById = new Map(pots.map((p) => [p.id, p]));
  container.querySelectorAll("[data-pot]").forEach((tr) =>
    tr.addEventListener("click", () => openPotModal({ profileId: pid, existing: potById.get(parseInt(tr.dataset.pot, 10)) }))
  );
}

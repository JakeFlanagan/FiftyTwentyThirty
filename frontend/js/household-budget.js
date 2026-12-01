// The Household tab of the Budget page: one budget for everyone's money,
// with each bill still showing who it's for and what it counts as.
import * as api from "./api.js";
import { escapeHtml } from "./state.js";
import { money, pct, sectionHead } from "./format.js";
import { describeSchedule } from "./schedule.js";
import { openIncomeModal, openLineItemModal, openTransferModal } from "./editors.js";

const BUCKETS = ["needs", "wants", "savings"];
let filter = "all"; // "all", "essential" or a profile id

const weekly = (monthly) => (monthly * 12) / 52;

export async function renderHouseholdBudget(container, { profiles, accounts, pid, tabs }) {
  const [hb, transfers] = await Promise.all([api.getHousehold(), api.getTransfers()]);
  const labels = Object.fromEntries(BUCKETS.map((b) => [b, hb.buckets[b].label]));
  const accName = new Map(accounts.map((a) => [a.id, `${a.owner} ${a.name}`]));
  const accCell = (id) => (id ? escapeHtml(accName.get(id) || "") : '<span class="amber">none</span>');
  const people = hb.people.filter((p) => p.kind === "person");

  const shown = hb.lines
    .filter((l) => (filter === "all" ? true : filter === "essential" ? l.essential : l.profile_id === filter))
    .sort((a, b) => BUCKETS.indexOf(a.bucket) - BUCKETS.indexOf(b.bucket) || b.monthly - a.monthly);
  const sum = (rows) => rows.reduce((s, l) => s + l.monthly, 0);
  const autoTransfers = transfers.filter((t) => t.amount_mode !== "fixed");

  container.innerHTML = `
    ${tabs}
    ${hb.enabled ? "" : '<div class="notice amber">Give each person a share of the Wants in Settings to run one budget for the household. Until then the figures below are a preview.</div>'}

    <section class="section">
      ${sectionHead(1, "Household budget")}
      <p class="section-note">Everyone's income in one pot, per month. Anything paid every 4 weeks counts as 13/12 of a payment, and weekly as 52/12.</p>
      <div class="scroll-x"><table class="lt">
        <thead><tr><th>Bucket</th><th class="num">Target %</th><th class="num">Target £</th><th class="num">Planned £</th><th class="num">Planned %</th><th class="num">Room left £</th></tr></thead>
        <tbody>
          <tr class="grp"><td colspan="5">Income</td><td class="num">${money(hb.income)}</td></tr>
          ${BUCKETS.map((b) => {
            const s = hb.buckets[b];
            const over = b === "wants" ? false : s.room < 0;
            return `<tr><td>${escapeHtml(s.label)}</td><td class="num">${pct(s.target_pct, 0)}</td><td class="num">${money(s.target)}</td>
              <td class="num">${money(s.planned)}</td><td class="num">${pct(s.pct)}</td>
              <td class="num ${over ? "red" : ""}">${b === "wants" ? '<span class="muted">shared out below</span>' : money(s.room)}</td></tr>`;
          }).join("")}
          <tr class="tot"><td colspan="3">Essentials, the minimum each month</td><td class="num">${money(hb.essential)}</td><td class="num">${pct(hb.income ? hb.essential / hb.income : 0)}</td><td></td></tr>
        </tbody>
      </table></div>
    </section>

    <section class="section">
      ${sectionHead(2, `${escapeHtml(labels.wants)}, shared out`)}
      <p class="section-note">The ${escapeHtml(labels.wants.toLowerCase())} pot (£${money(hb.buckets.wants.target)} a month) is split by share first. Each person's own ${escapeHtml(labels.wants.toLowerCase())} items are paid from Household Bills out of their share; the rest goes on their card.</p>
      <div class="scroll-x"><table class="lt">
        <thead><tr><th>Person</th><th class="num">Share</th><th class="num">Their share £</th><th class="num">Own items £</th><th class="num">Card a month £</th><th class="num">About a week £</th></tr></thead>
        <tbody>
          ${people.map((p) => `<tr>
            <td>${escapeHtml(p.name)}</td><td class="num">${pct(p.wants_share, 0)}</td><td class="num">${money(p.wants_allowance)}</td>
            <td class="num">${money(p.wants)}</td><td class="num ${p.over ? "red" : ""}">${p.over ? `over by ${money(p.over)}` : money(p.card)}</td>
            <td class="num">${p.wants_share ? money(weekly(p.card)) : ""}</td></tr>`).join("")}
        </tbody>
      </table></div>
    </section>

    <section class="section">
      ${sectionHead(3, "Income", '<div class="section-tools"><button type="button" class="btn" id="hh-add-income">Add income</button></div>')}
      <div class="scroll-x"><table class="lt">
        <thead><tr><th>Whose</th><th>Source</th><th>Repeats</th><th>Lands in</th><th class="num">Amount £</th><th class="num">A month £</th></tr></thead>
        <tbody>
          ${hb.income_lines.map((x) => `<tr class="clickable" data-income="${x.id}">
            <td>${escapeHtml(x.person)}</td><td>${escapeHtml(x.name)}</td><td class="muted">${describeSchedule(x.schedule)}</td>
            <td>${accCell(x.account_id)}</td><td class="num">${money(x.amount)}</td><td class="num">${money(x.monthly)}</td></tr>`).join("") || '<tr><td colspan="6" class="muted">No income yet.</td></tr>'}
          <tr class="tot"><td colspan="5">Income a month</td><td class="num">${money(hb.income)}</td></tr>
        </tbody>
      </table></div>
    </section>

    <section class="section">
      ${sectionHead(4, "Bills and spending", '<div class="section-tools"><button type="button" class="btn" id="hh-add-bill">Add bill</button></div>')}
      <div class="filter-chips" role="group" aria-label="Show">
        <button type="button" data-filter="all" aria-pressed="${filter === "all"}">Everyone</button>
        ${hb.people.map((p) => `<button type="button" data-filter="${p.id}" aria-pressed="${filter === p.id}">${escapeHtml(p.name)}</button>`).join("")}
        <button type="button" data-filter="essential" aria-pressed="${filter === "essential"}">Essentials only</button>
      </div>
      <div class="scroll-x"><table class="lt">
        <thead><tr><th>For</th><th>Item</th><th>Counts as</th><th>Repeats</th><th>Paid from</th><th>Essential</th><th class="num">Amount £</th><th class="num">A month £</th></tr></thead>
        <tbody>
          ${shown.map((l) => `<tr class="clickable" data-line="${l.id}">
            <td>${escapeHtml(l.person)}</td><td>${escapeHtml(l.name)}</td><td>${escapeHtml(labels[l.bucket])}</td>
            <td class="muted">${describeSchedule(l.schedule)}</td><td>${accCell(l.account_id)}</td>
            <td>${l.essential ? '<span class="pill ok">Essential</span>' : ""}</td>
            <td class="num">${money(l.amount)}</td><td class="num">${money(l.monthly)}</td></tr>`).join("") || '<tr><td colspan="8" class="muted">Nothing here.</td></tr>'}
          <tr class="tot"><td colspan="7">Total${filter === "all" ? "" : " shown"}</td><td class="num">${money(sum(shown))}</td></tr>
          <tr class="sub"><td colspan="7">Of which essential</td><td class="num">${money(sum(shown.filter((l) => l.essential)))}</td></tr>
        </tbody>
      </table></div>
    </section>

    <section class="section">
      ${sectionHead(5, "Top-ups", '<div class="section-tools"><button type="button" class="btn" id="hh-add-transfer">Add top-up</button></div>')}
      <p class="section-note">Transfers that work out their own amount: a share of ${escapeHtml(labels.wants)}, or the bill lines a card pays for.</p>
      <div class="scroll-x"><table class="lt">
        <thead><tr><th>From</th><th>To</th><th>Repeats</th><th>Pays for</th></tr></thead>
        <tbody>
          ${autoTransfers.map((t) => `<tr class="clickable" data-transfer="${t.id}">
            <td>${escapeHtml(t.from_name)}</td><td>${escapeHtml(t.to_name)}</td><td class="muted">${describeSchedule(t.schedule)}</td>
            <td>${t.amount_mode === "wants_weekly" ? `Share of ${escapeHtml(labels.wants)}` : t.line_item_ids.map((id) => escapeHtml((hb.lines.find((l) => l.id === id) || {}).name || "?")).join(", ")}</td></tr>`).join("") || '<tr><td colspan="4" class="muted">No top-ups yet.</td></tr>'}
        </tbody>
      </table></div>
    </section>`;

  const rerender = () => renderHouseholdBudget(container, { profiles, accounts, pid, tabs });
  container.querySelectorAll("[data-filter]").forEach((b) =>
    b.addEventListener("click", () => {
      const v = b.dataset.filter;
      filter = v === "all" || v === "essential" ? v : parseInt(v, 10);
      rerender();
    })
  );
  container.querySelector("#hh-add-income").addEventListener("click", () => openIncomeModal({ profiles, accounts, profileId: pid, choosePerson: true }));
  container.querySelectorAll("[data-income]").forEach((tr) =>
    tr.addEventListener("click", () => {
      const x = hb.income_lines.find((i) => i.id === parseInt(tr.dataset.income, 10));
      openIncomeModal({ profiles, accounts, profileId: x.profile_id, existing: x });
    })
  );
  container.querySelector("#hh-add-bill").addEventListener("click", () =>
    openLineItemModal({ profiles, accounts, profileId: typeof filter === "number" ? filter : pid, bucket: "needs", labels, choosePerson: true })
  );
  container.querySelectorAll("[data-line]").forEach((tr) =>
    tr.addEventListener("click", () => {
      const l = hb.lines.find((i) => i.id === parseInt(tr.dataset.line, 10));
      openLineItemModal({ profiles, accounts, profileId: l.profile_id, bucket: l.bucket, labels, existing: l });
    })
  );
  container.querySelector("#hh-add-transfer").addEventListener("click", () => openTransferModal({ profiles, accounts }));
  container.querySelectorAll("[data-transfer]").forEach((tr) =>
    tr.addEventListener("click", () =>
      openTransferModal({ profiles, accounts, existing: transfers.find((t) => t.id === parseInt(tr.dataset.transfer, 10)) })
    )
  );
}

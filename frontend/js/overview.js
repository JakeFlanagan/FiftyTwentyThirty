import * as api from "./api.js";
import { escapeHtml, notifyChange } from "./state.js";
import { money, pct, shortDate, sectionHead, ROLE_LABELS } from "./format.js";
import { renderTimeline } from "./timeline.js";
import { openBalanceModal, openAccountModal, openEventEditor, openTransferModal } from "./editors.js";

const STATUS = {
  action: { label: "Action", cls: "status-action", color: "red" },
  check: { label: "Check", cls: "status-check", color: "amber" },
  ok: { label: "On track", cls: "status-ok", color: "blue" },
};
const LEVEL = { action: "red", check: "amber", info: "muted" };

export function flattenAccounts(overview) {
  return overview.people.flatMap((p) => p.accounts);
}

export async function renderOverview(container) {
  const ov = await api.getOverview(14);
  const profiles = ov.people.map(({ id, name, kind }) => ({ id, name, kind }));
  const accounts = flattenAccounts(ov);

  container.innerHTML = `
    <section class="cards" id="ov-cards"></section>
    <section class="section">${sectionHead(1, "Exceptions")}<div id="ov-exceptions"></div></section>
    <section class="section">${sectionHead(2, "Timeline, next 14 days", '<a href="#schedule">Open full schedule</a>')}<div id="ov-timeline" class="section"></div></section>
    <section class="section">${sectionHead(3, "Balances", '<a href="#accounts">Manage accounts</a>')}<div id="ov-balances"></div></section>
    <section class="section">${sectionHead(4, "Cycle budget", '<a href="#budget">Edit budget</a>')}
      <p class="section-note">Share of each person's income planned per bucket. Bar is the plan, tick is the target split.</p>
      <div id="ov-budget"></div>
    </section>`;

  renderCards(container.querySelector("#ov-cards"), ov);
  renderExceptions(container.querySelector("#ov-exceptions"), ov, profiles, accounts);
  renderTimeline(container.querySelector("#ov-timeline"), ov, {
    onEventClick: (e) => openEventEditor(e, profiles, accounts),
  });
  renderBalances(container.querySelector("#ov-balances"), ov, profiles);
  renderBudget(container.querySelector("#ov-budget"), ov);
  return ov;
}

function renderCards(el, ov) {
  el.innerHTML = ov.people
    .map((p) => {
      const s = STATUS[p.status];
      const bits = [];
      if (p.counts.action) bits.push(`${p.counts.action} to act on`);
      if (p.counts.check) bits.push(`${p.counts.check} to check`);
      if (!bits.length) bits.push(p.accounts.length ? "Nothing outstanding" : "No accounts yet");
      bits.push(`cycle resets ${shortDate(p.next_reset)}`);
      return `
        <div class="card ${s.cls}">
          <div class="card-top"><span>${escapeHtml(p.name)}</span><span class="${s.color} strong">${s.label}</span></div>
          <div class="card-figure">£${money(p.balance)}</div>
          <div class="card-note">${bits.join(" · ")}</div>
        </div>`;
    })
    .join("");
}

function renderExceptions(el, ov, profiles, accounts) {
  if (!ov.exceptions.length) {
    el.innerHTML = '<div class="empty">No exceptions. Every account covers what is due from it in the next 14 days.</div>';
    return;
  }
  el.innerHTML = `
    <div class="scroll-x">
      <table class="lt">
        <thead><tr><th style="width:40px" class="num">#</th><th style="width:130px">Type</th><th style="width:110px">Person</th><th>Detail</th><th>Suggested action</th><th class="num" style="width:110px">Figure £</th></tr></thead>
        <tbody>
          ${ov.exceptions
            .map(
              (x, i) => `
            <tr>
              <td class="num">${i + 1}</td>
              <td class="type ${LEVEL[x.level]}">${escapeHtml(x.type)}</td>
              <td>${escapeHtml(x.person)}</td>
              <td>${escapeHtml(x.detail)}</td>
              <td class="muted">${escapeHtml(x.action)}${x.suggestion ? ` <button type="button" class="btn btn-small" data-plan="${i}">Plan it</button>` : ""}${
                x.dismiss_key ? ` <button type="button" class="btn btn-small" data-dismiss="${i}">Dismiss</button>` : ""
              }</td>
              <td class="num ${LEVEL[x.level]}">${x.figure != null ? money(x.figure) : escapeHtml(x.figure_text || "")}</td>
            </tr>`
            )
            .join("")}
        </tbody>
      </table>
    </div>`;
  el.querySelectorAll("[data-dismiss]").forEach((b) =>
    b.addEventListener("click", async () => {
      await api.dismiss(ov.exceptions[parseInt(b.dataset.dismiss, 10)].dismiss_key);
      notifyChange();
    })
  );
  el.querySelectorAll("[data-plan]").forEach((b) =>
    b.addEventListener("click", () =>
      openTransferModal({ profiles, accounts, prefill: ov.exceptions[parseInt(b.dataset.plan, 10)].suggestion })
    )
  );
}

function nextText(a) {
  if (a.shortfall) return `<span class="red strong">Short ${money(-a.shortfall.balance)} by ${shortDate(a.shortfall.date)}</span>`;
  if (a.next) return `${shortDate(a.next.date)}, ${escapeHtml(a.next.name)} ${money(a.next.amount, { sign: true })}`;
  return "None in next 14 days";
}

function renderBalances(el, ov, profiles) {
  const withAccounts = ov.people.filter((p) => p.accounts.length);
  if (!withAccounts.length) {
    el.innerHTML = '<div class="empty">No accounts yet. <button type="button" class="btn btn-small" id="ov-add-account">Add the first account</button></div>';
    el.querySelector("#ov-add-account").addEventListener("click", () =>
      openAccountModal({ profiles, profileId: profiles[0] && profiles[0].id })
    );
    return;
  }
  el.innerHTML = `
    <div class="scroll-x">
      <table class="bk">
        <thead><tr><th>Account</th><th>Role</th><th>Bank</th><th class="num">Balance £</th><th class="num" title="The lowest the balance gets in the window shown: the float it needs">Lowest ahead £</th><th class="next">Next movement</th></tr></thead>
        <tbody>
          ${withAccounts
            .map(
              (p) => `
            <tr class="grp"><td colspan="6">${escapeHtml(p.name)}</td></tr>
            ${p.accounts
              .map(
                (a) => `
              <tr class="clickable" data-acc="${a.id}" title="Update balance">
                <td class="indent">${escapeHtml(a.name)}</td>
                <td>${ROLE_LABELS[a.role]}</td>
                <td>${escapeHtml(a.bank)}</td>
                <td class="num ${a.shortfall ? "red strong" : ""}">${a.private ? '<span class="muted">private</span>' : money(a.balance)}</td>
                <td class="num ${a.lowest && a.lowest.balance < 0 ? "red" : ""}" title="${a.lowest ? `${escapeHtml(a.lowest.name)} on ${a.lowest.date}` : ""}">${a.lowest && !a.private ? money(a.lowest.balance) : ""}</td>
                <td class="next">${nextText(a)}</td>
              </tr>`
              )
              .join("")}
            <tr class="sub"><td class="indent" colspan="3">Subtotal</td><td class="num">${money(p.balance)}</td><td></td><td></td></tr>`
            )
            .join("")}
          <tr class="tot"><td colspan="3">All accounts</td><td class="num">${money(ov.totals.balance)}</td><td></td><td></td></tr>
        </tbody>
      </table>
    </div>`;
  const byId = new Map(flattenAccounts(ov).map((a) => [a.id, a]));
  el.querySelectorAll("[data-acc]").forEach((row) =>
    row.addEventListener("click", () => openBalanceModal(byId.get(parseInt(row.dataset.acc, 10))))
  );
}

function bucketColor(bucket, b) {
  if (bucket === "savings") return b.pct + 1e-9 < b.target_pct ? "var(--amber)" : "var(--ink)";
  return b.pct > b.target_pct + 1e-9 ? "var(--red)" : "var(--ink)";
}

export function splitCard(title, budget) {
  const all = Object.values(budget.buckets).flatMap((b) => [b.pct, b.target_pct]);
  const scale = Math.min(1, Math.max(0.7, ...all.map((x) => x + 0.05)));
  const rows = ["needs", "wants", "savings"]
    .map((k) => {
      const b = budget.buckets[k];
      const color = bucketColor(k, b);
      return `
        <div class="split-row">
          <div class="split-label"><span>${escapeHtml(b.label)} <span class="mono muted">£${money(b.amount)}</span></span><span class="mono" style="color:${color}">${pct(b.pct)}% <span class="muted">/ ${pct(b.target_pct, 0)}</span></span></div>
          <div class="bar" role="img" aria-label="${escapeHtml(b.label)} ${pct(b.pct)}% of income against a ${pct(b.target_pct, 0)}% target">
            <div class="bar-fill" style="width:${Math.min(100, (b.pct / scale) * 100).toFixed(1)}%;background:${color}"></div>
            <div class="bar-tick" style="left:${Math.min(100, (b.target_pct / scale) * 100).toFixed(1)}%"></div>
          </div>
        </div>`;
    })
    .join("");
  return `
    <div class="split-card">
      <div class="split-head"><strong>${escapeHtml(title)}</strong><span class="mono">£${money(budget.income)}</span></div>
      ${rows}
      ${budget.transfers_in ? `<div class="split-label"><span>From others</span><span class="mono">+£${money(budget.transfers_in)}</span></div>` : ""}
      ${budget.transfers_out ? `<div class="split-label"><span>To others</span><span class="mono">\u2212£${money(budget.transfers_out)}</span></div>` : ""}
      <div class="split-foot"><span>Unallocated</span><span class="mono ${budget.free < 0 ? "red" : ""}">£${money(budget.free)}</span></div>
    </div>`;
}

function renderBudget(el, ov) {
  const planned = ov.people.filter(
    (p) => p.budget.income > 0 || p.budget.transfers_in > 0 || Object.values(p.budget.buckets).some((b) => b.amount > 0)
  );
  if (!planned.length) {
    el.innerHTML = '<div class="empty">No income or items planned yet. Add them on the Budget page.</div>';
    return;
  }
  el.innerHTML = `<div class="split-cards">${planned.map((p) => splitCard(p.name, p.budget)).join("")}${
    planned.length > 1 ? splitCard("Household total", ov.totals.budget) : ""
  }</div>`;
}

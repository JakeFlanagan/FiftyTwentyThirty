// Every stored transaction, month by month, with filters. History is kept
// for good, so the month list grows back as far as the data goes.
import * as api from "./api.js";
import { escapeHtml } from "./state.js";
import { money, sectionHead, shortDate } from "./format.js";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const monthName = (key) => `${MONTHS[parseInt(key.slice(5, 7), 10) - 1]} ${key.slice(0, 4)}`;
const lastDay = (key) => {
  const [y, m] = key.split("-").map(Number);
  return new Date(Date.UTC(y, m, 0)).toISOString().slice(0, 10);
};

// Filters survive moving between pages within a visit.
const state = { from: null, to: null, account: "", person: "", q: "", dir: "", hideMoves: true };

export async function renderTransactions(container) {
  const [index, accounts, profiles] = await Promise.all([api.getTransactionMonths(), api.getAccounts(), api.getProfiles()]);
  if (!index.length) {
    container.innerHTML = `<section class="section">${sectionHead(1, "Transactions")}<div class="empty">No transactions yet. Link a bank or import a statement on the Accounts page.</div></section>`;
    return;
  }
  const keys = index.map((m) => m.month); // newest first
  if (!state.to || !keys.includes(state.to)) state.to = keys[0];
  if (!state.from || !keys.includes(state.from)) state.from = keys[Math.min(2, keys.length - 1)];

  const monthOptions = (selected) => keys.map((k) => `<option value="${k}" ${k === selected ? "selected" : ""}>${monthName(k)}</option>`).join("");
  container.innerHTML = `
    <section class="section">
      ${sectionHead(1, "Transactions")}
      <p class="section-note">Everything from linked banks and imported statements, kept for good. Held: ${monthName(keys[keys.length - 1])} to ${monthName(keys[0])}, ${index.reduce((s, m) => s + m.count, 0).toLocaleString("en-GB")} transactions. A move between two of our accounts shows on both, so it's marked and left out of the totals.</p>
      <form class="filters" id="tx-filters">
        <label class="field">From<select id="tx-from">${monthOptions(state.from)}</select></label>
        <label class="field">To<select id="tx-to">${monthOptions(state.to)}</select></label>
        <label class="field">Person<select id="tx-person"><option value="">Everyone</option>${profiles
          .map((p) => `<option value="${p.id}" ${String(p.id) === state.person ? "selected" : ""}>${escapeHtml(p.name)}</option>`)
          .join("")}</select></label>
        <label class="field">Account<select id="tx-account"><option value="">All accounts</option>${accounts
          .filter((a) => !a.private)
          .map((a) => `<option value="${a.id}" ${String(a.id) === state.account ? "selected" : ""}>${escapeHtml(a.owner)} ${escapeHtml(a.name)}</option>`)
          .join("")}</select></label>
        <label class="field">Money<select id="tx-dir">
          <option value="" ${state.dir === "" ? "selected" : ""}>In and out</option>
          <option value="in" ${state.dir === "in" ? "selected" : ""}>In only</option>
          <option value="out" ${state.dir === "out" ? "selected" : ""}>Out only</option></select></label>
        <label class="field grow">Search<input id="tx-q" value="${escapeHtml(state.q)}" placeholder="e.g. Tesco, Spotify, DWP"></label>
        <label class="check"><input type="checkbox" id="tx-hide" ${state.hideMoves ? "checked" : ""}> Hide moves between our accounts</label>
      </form>
    </section>
    <div id="tx-results"><p class="section-note">Loading…</p></div>`;

  const results = container.querySelector("#tx-results");
  const load = async () => {
    let [from, to] = [state.from, state.to];
    if (from > to) [from, to] = [to, from];
    const data = await api.searchTransactions({
      from: `${from}-01`, to: lastDay(to), accounts: state.account, people: state.person,
      q: state.q, dir: state.dir, hide_moves: state.hideMoves ? "1" : "",
    });
    if (!data.months.length) {
      results.innerHTML = '<div class="empty">Nothing matches these filters.</div>';
      return;
    }
    const tot = data.months.reduce((t, m) => ({ in: t.in + m.in, out: t.out + m.out }), { in: 0, out: 0 });
    results.innerHTML = `
      ${data.truncated ? `<div class="notice amber">Showing the newest ${data.count.toLocaleString("en-GB")}. Narrow the dates or search to see the rest.</div>` : ""}
      <div class="scroll-x" style="margin-bottom:28px"><table class="lt">
        <thead><tr><th>Month</th><th class="num">Transactions</th><th class="num">In £</th><th class="num">Out £</th><th class="num">Net £</th></tr></thead>
        <tbody>
          ${data.months.map((m) => `<tr class="clickable" data-jump="${m.month}"><td>${monthName(m.month)}</td><td class="num">${m.count}</td>
            <td class="num blue">${money(m.in)}</td><td class="num">${money(-m.out)}</td><td class="num ${m.net < 0 ? "red" : ""}">${money(m.net, { sign: true })}</td></tr>`).join("")}
          <tr class="tot"><td>Total</td><td class="num">${data.count}</td><td class="num">${money(tot.in)}</td><td class="num">${money(-tot.out)}</td><td class="num">${money(tot.in - tot.out, { sign: true })}</td></tr>
        </tbody>
      </table></div>
      ${data.months
        .map(
          (m, i) => `
        <section class="section" id="tx-${m.month}">
          ${sectionHead(i + 2, monthName(m.month), `<div class="section-tools mono tiny">in ${money(m.in)} · out ${money(m.out)}${m.moved ? ` · moved ${money(m.moved)}` : ""}</div>`)}
          <div class="scroll-x"><table class="lt">
            <thead><tr><th>Date</th><th>Account</th><th>Description</th><th class="num">Amount £</th></tr></thead>
            <tbody>${m.transactions
              .map(
                (t) => `<tr class="${t.internal ? "muted" : ""}">
                <td class="mono">${shortDate(t.date)}</td><td>${escapeHtml(t.owner)} ${escapeHtml(t.account)}</td>
                <td>${escapeHtml(t.description)}${t.internal ? ' <span class="pill">moved</span>' : ""}${t.status === "pending" ? ' <span class="pill warn">pending</span>' : ""}</td>
                <td class="num ${t.amount > 0 ? "blue" : ""}">${money(t.amount, { sign: true })}</td></tr>`
              )
              .join("")}</tbody>
          </table></div>
        </section>`
        )
        .join("")}`;
    results.querySelectorAll("[data-jump]").forEach((tr) =>
      tr.addEventListener("click", () => document.getElementById(`tx-${tr.dataset.jump}`).scrollIntoView({ behavior: "smooth" }))
    );
  };

  let timer = null;
  const changed = () => {
    state.from = container.querySelector("#tx-from").value;
    state.to = container.querySelector("#tx-to").value;
    state.person = container.querySelector("#tx-person").value;
    state.account = container.querySelector("#tx-account").value;
    state.dir = container.querySelector("#tx-dir").value;
    state.q = container.querySelector("#tx-q").value.trim();
    state.hideMoves = container.querySelector("#tx-hide").checked;
    clearTimeout(timer);
    timer = setTimeout(() => load().catch((err) => (results.innerHTML = `<div class="notice red">${escapeHtml(err.message)}</div>`)), 200);
  };
  const form = container.querySelector("#tx-filters");
  form.addEventListener("change", changed);
  form.querySelector("#tx-q").addEventListener("input", changed);
  form.addEventListener("submit", (e) => e.preventDefault());
  await load();
}

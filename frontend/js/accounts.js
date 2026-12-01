import * as api from "./api.js";
import { escapeHtml, notifyChange } from "./state.js";
import { money, sectionHead, ROLE_LABELS, daysBetween, shortDate, todayIso } from "./format.js";
import { openAccountModal, openBalanceModal } from "./editors.js";
import { openConnectModal, openLinkModal, openImportModal, openTransactionsModal, statusPill } from "./banks.js";

const STALE_DAYS = 7;
const SOURCE = { manual: "Typed in", import: "Statement", enablebanking: "Enable Banking", starling: "Starling", monzo: "Monzo" };

function ageText(updated, today) {
  if (!updated) return '<span class="amber">never</span>';
  const age = daysBetween(updated, today);
  const text = age === 0 ? "today" : age === 1 ? "yesterday" : `${age} days ago`;
  return age > STALE_DAYS ? `<span class="amber">${text}</span>` : text;
}

// Messages handed back in the URL after a bank login redirect.
function takeUrlNotice() {
  const params = new URLSearchParams(location.search);
  const error = params.get("connect_error");
  const connected = params.get("connected");
  if (error || connected) history.replaceState(null, "", `/${location.hash}`);
  return { error, connected: connected ? parseInt(connected, 10) : null };
}

export async function renderAccounts(container) {
  const notice = takeUrlNotice();
  const [profiles, accounts, connections] = await Promise.all([api.getProfiles(), api.getAccounts(), api.getConnections()]);
  const today = todayIso();
  const groups = profiles.map((p) => ({ ...p, accounts: accounts.filter((a) => a.profile_id === p.id) }));
  const connById = new Map(connections.map((c) => [c.id, c]));

  const sourceCell = (a) => {
    const c = a.connection_id ? connById.get(a.connection_id) : null;
    if (c) return `${escapeHtml(c.label)} ${c.status === "active" ? "" : statusPill(c.status)}`;
    return SOURCE[a.balance_source] || "Typed in";
  };

  container.innerHTML = `
    ${notice.error ? `<div class="notice red">Bank connection didn't finish: ${escapeHtml(notice.error)}</div>` : ""}
    <section class="section">
      ${sectionHead(1, "Accounts", '<div class="section-tools"><button type="button" class="btn btn-primary" id="acc-add">Add account</button></div>')}
      <p class="section-note">Balances come from a linked bank, an imported statement, or are typed in. "Data to" is the newest transaction held, which can trail the last sync when a bank is slow to report. Payments are only called missed once the data reaches past them.</p>
      <div class="scroll-x">
        <table class="lt">
          <thead><tr><th>Account</th><th>Role</th><th>Bank</th><th>Source</th><th class="num">Balance £</th><th>Updated</th><th>Data to</th><th style="width:1%"></th></tr></thead>
          <tbody>
            ${groups
              .map(
                (g) => `
              <tr class="grp"><td colspan="4">${escapeHtml(g.name)}</td><td class="num">${money(g.accounts.reduce((s, a) => s + (a.private ? 0 : a.balance), 0))}</td><td colspan="3"></td></tr>
              ${
                g.accounts.length
                  ? g.accounts
                      .map(
                        (a) => `
                <tr>
                  <td style="padding-left:20px">${escapeHtml(a.name)}</td>
                  <td>${ROLE_LABELS[a.role]}</td>
                  <td>${escapeHtml(a.bank)}</td>
                  ${a.private ? `
                  <td class="tiny" colspan="4"><span class="pill">Private</span> <span class="muted">not tracked; money sent here counts as spent</span></td>
                  <td style="white-space:nowrap">` : `
                  <td class="tiny">${sourceCell(a)}</td>
                  <td class="num">${money(a.balance)}</td>
                  <td title="${a.balance_updated ? shortDate(a.balance_updated) : ""}">${ageText(a.balance_updated, today)}</td>
                  <td class="mono tiny" title="${a.txn_through ? `Last synced or imported ${shortDate(a.txn_through)}` : ""}">${a.data_through ? shortDate(a.data_through) : '<span class="muted">none</span>'}</td>
                  <td style="white-space:nowrap">
                    ${a.connection_id ? "" : `<button type="button" class="btn btn-small" data-balance="${a.id}">Balance</button>`}
                    <button type="button" class="btn btn-small" data-import="${a.id}">Import</button>
                    <button type="button" class="btn btn-small" data-txns="${a.id}">Transactions</button>`}
                    <button type="button" class="btn btn-small" data-edit="${a.id}">Edit</button>
                  </td>
                </tr>`
                      )
                      .join("")
                  : `<tr><td colspan="8" class="muted" style="padding-left:20px">No accounts. <button type="button" class="btn btn-small" data-add-for="${g.id}">Add one for ${escapeHtml(g.name)}</button></td></tr>`
              }`
              )
              .join("")}
            <tr class="tot"><td colspan="4">All accounts</td><td class="num">${money(accounts.reduce((s, a) => s + (a.private ? 0 : a.balance), 0))}</td><td colspan="3"></td></tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="section">
      ${sectionHead(
        2,
        "Bank connections",
        `<div class="section-tools">
          ${connections.length ? '<button type="button" class="btn" id="cn-sync-all">Sync all</button>' : ""}
          <button type="button" class="btn btn-primary" id="cn-add">Connect a bank</button>
        </div>`
      )}
      <p class="section-note">Each connection is one login at one bank: yours and Lisa's are separate. Open Banking consent lasts about 90 days; renewing takes a minute in the bank's app. Banks sync every six hours in the background.</p>
      <div id="cn-feedback"></div>
      ${
        connections.length
          ? `<div class="scroll-x"><table class="lt">
        <thead><tr><th>Connection</th><th>Via</th><th>Status</th><th>Expires</th><th>Last sync</th><th>Feeds</th><th style="width:1%"></th></tr></thead>
        <tbody>
          ${connections
            .map((c) => {
              const until = c.valid_until ? c.valid_until.slice(0, 10) : null;
              const days = until ? daysBetween(today, until) : null;
              return `<tr>
                <td>${escapeHtml(c.label)}${c.last_error ? `<div class="tiny red">${escapeHtml(c.last_error)}</div>` : ""}</td>
                <td>${escapeHtml({ enablebanking: "Enable Banking", starling: "Starling", monzo: "Monzo" }[c.provider])}</td>
                <td>${statusPill(c.status)}</td>
                <td class="mono tiny ${days != null && days <= 14 ? "amber" : ""}">${until ? `${shortDate(until)} (${days}d)` : "no expiry"}</td>
                <td class="mono tiny">${c.last_sync ? escapeHtml(c.last_sync.slice(0, 16).replace("T", " ")) : "never"}</td>
                <td class="tiny">${c.linked.length ? c.linked.map((a) => `${escapeHtml(a.owner)} ${escapeHtml(a.name)}`).join("<br>") : '<span class="amber">nothing linked</span>'}</td>
                <td style="white-space:nowrap">
                  ${c.status === "awaiting_approval" ? `<button type="button" class="btn btn-small" data-check="${c.id}">Check access</button>` : ""}
                  ${c.status === "active" || c.status === "error" ? `<button type="button" class="btn btn-small" data-sync="${c.id}">Sync</button>` : ""}
                  <button type="button" class="btn btn-small" data-link="${c.id}">Link</button>
                  ${c.provider !== "starling" ? `<button type="button" class="btn btn-small" data-renew="${c.id}">Renew</button>` : ""}
                  <button type="button" class="btn btn-small btn-danger" data-remove="${c.id}">Remove</button>
                </td>
              </tr>`;
            })
            .join("")}
        </tbody>
      </table></div>`
          : '<div class="empty">No banks connected. Balances are typed in or imported from statements until you connect one.</div>'
      }
    </section>`;

  const byId = new Map(accounts.map((a) => [a.id, a]));
  const feedback = container.querySelector("#cn-feedback");
  const run = async (btn, fn) => {
    btn.disabled = true;
    feedback.innerHTML = "";
    try {
      await fn();
      notifyChange();
    } catch (err) {
      btn.disabled = false;
      feedback.innerHTML = `<div class="notice red">${escapeHtml(err.message)}</div>`;
    }
  };
  const on = (sel, fn) => container.querySelectorAll(sel).forEach((b) => b.addEventListener("click", () => fn(b)));

  container.querySelector("#acc-add").addEventListener("click", () => openAccountModal({ profiles, profileId: profiles[0].id }));
  on("[data-add-for]", (b) => openAccountModal({ profiles, profileId: parseInt(b.dataset.addFor, 10) }));
  on("[data-balance]", (b) => openBalanceModal(byId.get(parseInt(b.dataset.balance, 10))));
  on("[data-edit]", (b) => openAccountModal({ profiles, existing: byId.get(parseInt(b.dataset.edit, 10)) }));
  on("[data-import]", (b) => openImportModal(byId.get(parseInt(b.dataset.import, 10))));
  on("[data-txns]", (b) => openTransactionsModal(byId.get(parseInt(b.dataset.txns, 10))));

  container.querySelector("#cn-add").addEventListener("click", openConnectModal);
  const syncAll = container.querySelector("#cn-sync-all");
  if (syncAll) syncAll.addEventListener("click", () => run(syncAll, api.syncAll));
  on("[data-sync]", (b) =>
    run(b, async () => {
      const r = await api.syncConnection(parseInt(b.dataset.sync, 10));
      if (!r.ok) throw new Error(r.error);
    })
  );
  on("[data-check]", (b) => run(b, () => api.refreshRemoteAccounts(parseInt(b.dataset.check, 10)).then((c) => openLinkModal(c.id))));
  on("[data-link]", (b) => openLinkModal(parseInt(b.dataset.link, 10)));
  on("[data-renew]", (b) =>
    run(b, async () => {
      const r = await api.renewConnection(parseInt(b.dataset.renew, 10), {});
      if (r.redirect) window.location.href = r.redirect;
    })
  );
  on("[data-remove]", (b) => {
    if (b.dataset.armed) {
      run(b, () => api.deleteConnection(parseInt(b.dataset.remove, 10)));
    } else {
      b.dataset.armed = "1";
      b.textContent = "Click again";
    }
  });

  if (notice.connected) openLinkModal(notice.connected);
}

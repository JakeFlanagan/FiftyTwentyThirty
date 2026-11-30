import * as api from "./api.js";
import { escapeHtml } from "./state.js";
import { money, sectionHead, ROLE_LABELS, daysBetween, shortDate, todayIso } from "./format.js";
import { openAccountModal, openBalanceModal } from "./editors.js";

const STALE_DAYS = 7;

function ageText(updated, today) {
  if (!updated) return '<span class="amber">never</span>';
  const age = daysBetween(updated, today);
  const text = age === 0 ? "today" : age === 1 ? "yesterday" : `${age} days ago`;
  return age > STALE_DAYS ? `<span class="amber">${text}</span>` : text;
}

export async function renderAccounts(container) {
  const [profiles, accounts] = await Promise.all([api.getProfiles(), api.getAccounts()]);
  const today = todayIso();

  const groups = profiles.map((p) => ({ ...p, accounts: accounts.filter((a) => a.profile_id === p.id) }));

  container.innerHTML = `
    <section class="section">
      ${sectionHead(1, "Accounts", '<div class="section-tools"><button type="button" class="btn btn-primary" id="acc-add">Add account</button></div>')}
      <p class="section-note">Each account belongs to one person or the household and has a role. Balances are typed in until bank sync arrives; confirming one marks it checked today.</p>
      <div class="scroll-x">
        <table class="lt">
          <thead><tr><th>Account</th><th>Role</th><th>Bank</th><th class="num">Balance £</th><th>Confirmed</th><th style="width:1%"></th></tr></thead>
          <tbody>
            ${groups
              .map(
                (g) => `
              <tr class="grp"><td colspan="3">${escapeHtml(g.name)}</td><td class="num">${money(g.accounts.reduce((s, a) => s + a.balance, 0))}</td><td colspan="2"></td></tr>
              ${
                g.accounts.length
                  ? g.accounts
                      .map(
                        (a) => `
                <tr>
                  <td style="padding-left:20px">${escapeHtml(a.name)}</td>
                  <td>${ROLE_LABELS[a.role]}</td>
                  <td>${escapeHtml(a.bank)}</td>
                  <td class="num">${money(a.balance)}</td>
                  <td title="${a.balance_updated ? shortDate(a.balance_updated) : ""}">${ageText(a.balance_updated, today)}</td>
                  <td style="white-space:nowrap">
                    <button type="button" class="btn btn-small" data-balance="${a.id}">Balance</button>
                    <button type="button" class="btn btn-small" data-edit="${a.id}">Edit</button>
                  </td>
                </tr>`
                      )
                      .join("")
                  : `<tr><td colspan="6" class="muted" style="padding-left:20px">No accounts. <button type="button" class="btn btn-small" data-add-for="${g.id}">Add one for ${escapeHtml(g.name)}</button></td></tr>`
              }`
              )
              .join("")}
            <tr class="tot"><td colspan="3">All accounts</td><td class="num">${money(accounts.reduce((s, a) => s + a.balance, 0))}</td><td colspan="2"></td></tr>
          </tbody>
        </table>
      </div>
    </section>`;

  const byId = new Map(accounts.map((a) => [a.id, a]));
  container.querySelector("#acc-add").addEventListener("click", () => openAccountModal({ profiles, profileId: profiles[0].id }));
  container.querySelectorAll("[data-add-for]").forEach((b) =>
    b.addEventListener("click", () => openAccountModal({ profiles, profileId: parseInt(b.dataset.addFor, 10) }))
  );
  container.querySelectorAll("[data-balance]").forEach((b) =>
    b.addEventListener("click", () => openBalanceModal(byId.get(parseInt(b.dataset.balance, 10))))
  );
  container.querySelectorAll("[data-edit]").forEach((b) =>
    b.addEventListener("click", () => openAccountModal({ profiles, existing: byId.get(parseInt(b.dataset.edit, 10)) }))
  );
}

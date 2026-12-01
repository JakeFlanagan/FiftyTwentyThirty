// Bank connections, account linking, statement import and transaction lists.
import * as api from "./api.js";
import { escapeHtml, notifyChange } from "./state.js";
import { openModal, closeModal } from "./modal.js";
import { money, shortDate, ROLE_LABELS } from "./format.js";

const STATUS = {
  active: ["ok", "Connected"],
  pending: ["warn", "Not finished"],
  awaiting_approval: ["warn", "Approve in app"],
  expired: ["bad", "Expired"],
  error: ["bad", "Error"],
};

export function statusPill(status) {
  const [cls, text] = STATUS[status] || ["", status];
  return `<span class="pill ${cls}">${text}</span>`;
}

function fail(el, err) {
  el.innerHTML = `<div class="notice red">${escapeHtml(err.message || err)}</div>`;
}

// --- Connect ----------------------------------------------------------------

export async function openConnectModal() {
  const providers = await api.getProviders();
  openModal(
    `
    <h3>Connect a bank</h3>
    <form class="form" novalidate>
      <div class="choice">
        ${providers
          .map(
            (p) => `
          <label class="${p.available ? "" : "disabled"}">
            <input type="radio" name="cn-provider" value="${p.id}" ${p.available ? "" : "disabled"}>
            <span><strong>${escapeHtml(p.label)}</strong><br><span class="muted tiny">${escapeHtml(p.note)}${
              p.available ? "" : `<br>Not set up on the server: set ${escapeHtml(p.missing.join(", "))}.`
            }</span></span>
          </label>`
          )
          .join("")}
      </div>
      <div id="cn-fields" class="form"></div>
      <div id="ed-feedback"></div>
      <div class="form-actions">
        <button type="button" class="btn" id="cn-cancel">Cancel</button>
        <button type="submit" class="btn btn-primary" id="cn-go" disabled>Continue</button>
      </div>
    </form>`,
    (body) => {
      const fields = body.querySelector("#cn-fields");
      const go = body.querySelector("#cn-go");
      const feedback = body.querySelector("#ed-feedback");
      let provider = null;
      body.querySelector("#cn-cancel").addEventListener("click", closeModal);

      body.querySelectorAll('input[name="cn-provider"]').forEach((r) =>
        r.addEventListener("change", async () => {
          provider = r.value;
          go.disabled = false;
          feedback.innerHTML = "";
          if (provider === "enablebanking") {
            fields.innerHTML = '<p class="section-note">Loading banks…</p>';
            try {
              const banks = await api.getBanks();
              fields.innerHTML = `
                <label class="field">Bank<select id="cn-bank">${banks
                  .map((b) => `<option value="${escapeHtml(b.name)}" data-days="${b.max_days}">${escapeHtml(b.name)}</option>`)
                  .join("")}</select></label>
                <label class="field">Name it<input id="cn-label" placeholder="e.g. Lisa Barclays"></label>
                <p class="section-note">You'll go to the bank to log in and choose which accounts to share. Log in as whoever owns the accounts.</p>`;
            } catch (err) {
              fields.innerHTML = "";
              fail(feedback, err);
              go.disabled = true;
            }
          } else if (provider === "starling") {
            fields.innerHTML = `
              <label class="field">Personal access token<input id="cn-token" type="password" autocomplete="off"></label>
              <label class="field">Name it<input id="cn-label" placeholder="e.g. Jake Starling"></label>
              <p class="section-note">developer.starlingbank.com, Personal Access, Create Token, with account, balance, transaction and savings-goal/space read scopes. Link the account by scanning the QR code in the Starling app first.</p>`;
          } else if (provider === "simplefin") {
            fields.innerHTML = `
              <label class="field">Setup token<input id="cn-token" type="password" autocomplete="off"></label>
              <label class="field">Name it<input id="cn-label" placeholder="e.g. BankSync"></label>
              <p class="section-note">In BankSync: Settings, Developers, SimpleFIN, then create access and choose the accounts. The token works once, so paste it here and nowhere else. One connection covers every bank linked there.</p>`;
          } else {
            fields.innerHTML = `
              <label class="field">Name it<input id="cn-label" placeholder="e.g. Jake Monzo"></label>
              <p class="section-note">You'll log in with Monzo's email link, then approve access in the Monzo app. Come back here afterwards and press "Check access".</p>`;
          }
        })
      );

      body.querySelector("form").addEventListener("submit", async (e) => {
        e.preventDefault();
        if (!provider) return;
        const label = (body.querySelector("#cn-label") || {}).value || "";
        const params = { label: label.trim() };
        if (provider === "enablebanking") {
          const sel = body.querySelector("#cn-bank");
          params.bank = sel.value;
          params.max_days = parseInt(sel.selectedOptions[0].dataset.days, 10) || 90;
          if (!params.label) params.label = sel.value;
        }
        if (provider === "starling" || provider === "simplefin") params.token = body.querySelector("#cn-token").value.trim();
        go.disabled = true;
        try {
          const result = await api.createConnection(provider, params);
          if (result.redirect) {
            window.location.href = result.redirect;
            return;
          }
          closeModal();
          openLinkModal(result.id);
        } catch (err) {
          go.disabled = false;
          fail(feedback, err);
        }
      });
    }
  );
}

// --- Link remote accounts to local ones -------------------------------------------

export async function openLinkModal(connectionId) {
  const [connections, accounts, profiles] = await Promise.all([api.getConnections(), api.getAccounts(), api.getProfiles()]);
  const c = connections.find((x) => x.id === connectionId);
  if (!c) return;
  const linkedTo = new Map(accounts.filter((a) => a.connection_id === c.id).map((a) => [a.external_id, a.id]));
  const others = accounts.filter((a) => a.connection_id == null || a.connection_id === c.id);

  const options = (remote) => {
    const current = linkedTo.get(remote.id);
    return `
      <option value="">Don't use</option>
      ${others
        .map((a) => `<option value="${a.id}" ${a.id === current ? "selected" : ""}>${escapeHtml(a.owner)} ${escapeHtml(a.name)}</option>`)
        .join("")}
      <option value="new">New account…</option>`;
  };
  const guessRole = (r) => (r.kind === "pot" || r.kind === "space" ? "savings" : "other");

  openModal(
    `
    <h3>Link accounts: ${escapeHtml(c.label)}</h3>
    ${
      c.remote_accounts.length
        ? `<form class="form" novalidate>
        <p class="section-note">Pick which of your accounts each one feeds. Linked accounts get their balance and transactions from the bank from now on.</p>
        <div class="scroll-x"><table class="lt">
          <thead><tr><th>At the bank</th><th>Feeds</th></tr></thead>
          <tbody>
          ${c.remote_accounts
            .map(
              (r, i) => `
            <tr>
              <td>${escapeHtml(r.name)}${r.transactions ? "" : ' <span class="pill">balance only</span>'}</td>
              <td>
                <select data-remote="${i}">${options(r)}</select>
                <div class="form-row hidden" data-new="${i}" style="margin-top:8px">
                  <select data-new-person="${i}">${profiles.map((p) => `<option value="${p.id}">${escapeHtml(p.name)}</option>`).join("")}</select>
                  <select data-new-role="${i}">${Object.entries(ROLE_LABELS)
                    .map(([k, v]) => `<option value="${k}" ${k === guessRole(r) ? "selected" : ""}>${v}</option>`)
                    .join("")}</select>
                  <input data-new-name="${i}" value="${escapeHtml((r.account_name || r.name).replace(/^(Pot|Space): /, ""))}">
                </div>
              </td>
            </tr>`
            )
            .join("")}
          </tbody>
        </table></div>
        <div id="ed-feedback"></div>
        <div class="form-actions">
          <button type="button" class="btn" id="ln-cancel">Cancel</button>
          <button type="submit" class="btn btn-primary">Save and sync</button>
        </div>
      </form>`
        : `<p class="section-note">The bank isn't sharing any accounts yet. ${
            c.status === "awaiting_approval" ? "Approve access in the app, then press Check access on the Accounts page." : ""
          }</p><div class="form-actions"><button type="button" class="btn" id="ln-cancel">Close</button></div>`
    }`,
    (body) => {
      body.querySelector("#ln-cancel").addEventListener("click", closeModal);
      const form = body.querySelector("form");
      if (!form) return;
      body.querySelectorAll("[data-remote]").forEach((sel) =>
        sel.addEventListener("change", () => {
          body.querySelector(`[data-new="${sel.dataset.remote}"]`).classList.toggle("hidden", sel.value !== "new");
        })
      );
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          for (const sel of body.querySelectorAll("[data-remote]")) {
            const i = sel.dataset.remote;
            const remote = c.remote_accounts[i];
            const current = linkedTo.get(remote.id);
            if (sel.value === "") {
              if (current) await api.unlinkAccount(current);
            } else if (sel.value === "new") {
              await api.linkRemote(c.id, {
                remote_id: remote.id,
                new: {
                  profile_id: parseInt(body.querySelector(`[data-new-person="${i}"]`).value, 10),
                  role: body.querySelector(`[data-new-role="${i}"]`).value,
                  name: body.querySelector(`[data-new-name="${i}"]`).value.trim(),
                  bank: remote.bank || undefined,
                },
              });
            } else if (parseInt(sel.value, 10) !== current) {
              await api.linkRemote(c.id, { remote_id: remote.id, account_id: parseInt(sel.value, 10) });
            }
          }
          await api.syncConnection(c.id);
          closeModal();
          notifyChange();
        } catch (err) {
          fail(body.querySelector("#ed-feedback"), err);
        }
      });
    },
    { wide: true }
  );
}

// --- Statement import -------------------------------------------------------------

function mappingForm(preview) {
  const m = preview.mapping || {};
  const cols = preview.headers.map((h, i) => `<option value="${i}">${escapeHtml(h || `Column ${i + 1}`)}</option>`).join("");
  const sel = (id, value, allowNone = true) =>
    `<select id="${id}">${allowNone ? '<option value="">None</option>' : ""}${cols}</select>`.replace(
      `value="${value}"`,
      `value="${value}" selected`
    );
  const desc = new Set(m.description || []);
  return `
    <div class="panel">
      <h3>Which column is which?</h3>
      <div class="form-row">
        <label class="field">Date${sel("mp-date", m.date, false)}</label>
        <label class="field">Date order
          <select id="mp-order">
            <option value="dmy" ${m.date_order === "dmy" ? "selected" : ""}>Day/month/year</option>
            <option value="mdy" ${m.date_order === "mdy" ? "selected" : ""}>Month/day/year</option>
            <option value="ymd" ${m.date_order === "ymd" ? "selected" : ""}>Year-month-day</option>
          </select>
        </label>
      </div>
      <div class="form-row">
        <label class="field">Amount (one column)${sel("mp-amount", m.amount)}</label>
        <label class="field">or Money out${sel("mp-debit", m.debit)}</label>
        <label class="field">and Money in${sel("mp-credit", m.credit)}</label>
      </div>
      <div class="form-row">
        <label class="field">Balance (optional)${sel("mp-balance", m.balance)}</label>
        <label class="check" style="align-self:end"><input type="checkbox" id="mp-invert" ${m.invert ? "checked" : ""}> Spending shows as positive</label>
      </div>
      <div class="field">Description columns
        <div class="section-tools">${preview.headers
          .map((h, i) => `<label class="check tiny"><input type="checkbox" data-desc="${i}" ${desc.has(i) ? "checked" : ""}> ${escapeHtml(h || `Column ${i + 1}`)}</label>`)
          .join("")}</div>
      </div>
      ${
        preview.sample.length
          ? `<div class="scroll-x"><table class="lt tiny"><thead><tr>${preview.headers.map((h) => `<th>${escapeHtml(h)}</th>`).join("")}</tr></thead>
        <tbody>${preview.sample.map((r) => `<tr>${preview.headers.map((_, i) => `<td>${escapeHtml(r[i] ?? "")}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`
          : ""
      }
      <div class="form-actions"><button type="button" class="btn" id="mp-apply">Re-read with these columns</button></div>
    </div>`;
}

function readMapping(body) {
  const num = (id) => {
    const v = body.querySelector(id).value;
    return v === "" ? null : parseInt(v, 10);
  };
  return {
    date: num("#mp-date"),
    date_order: body.querySelector("#mp-order").value,
    amount: num("#mp-amount"),
    debit: num("#mp-debit"),
    credit: num("#mp-credit"),
    balance: num("#mp-balance"),
    invert: body.querySelector("#mp-invert").checked,
    description: [...body.querySelectorAll("[data-desc]:checked")].map((x) => parseInt(x.dataset.desc, 10)),
  };
}

export function openImportModal(account) {
  let text = null;
  let mapping = null;
  openModal(
    `
    <h3>Import statement: ${escapeHtml(account.owner)} ${escapeHtml(account.name)}</h3>
    <div class="form">
      <label class="field">Statement file (CSV, OFX or QFX)<input type="file" id="im-file" accept=".csv,.ofx,.qfx,text/csv"></label>
      <div id="im-body"></div>
      <div id="ed-feedback"></div>
    </div>`,
    (body) => {
      const out = body.querySelector("#im-body");
      const feedback = body.querySelector("#ed-feedback");

      const render = (p) => {
        feedback.innerHTML = "";
        const summary = p.count
          ? `<div class="notice green">${p.count} transactions, ${shortDate(p.first)} to ${shortDate(p.last)}${
              p.known ? ". Recognised this bank's layout." : ""
            }${p.error_count ? ` ${p.error_count} rows skipped.` : ""}</div>`
          : `<div class="notice red">${escapeHtml(p.errors.join(" ") || "Nothing could be read.")}</div>`;
        out.innerHTML = `
          ${summary}
          ${p.kind === "csv" && (p.needs_mapping || !p.known) ? mappingForm(p) : ""}
          ${
            p.count
              ? `<div class="scroll-x"><table class="lt"><thead><tr><th>Date</th><th>Description</th><th class="num">£</th></tr></thead><tbody>
              ${p.preview.map((t) => `<tr><td class="mono">${shortDate(t.date)}</td><td>${escapeHtml(t.description)}</td><td class="num">${money(t.amount, { sign: true })}</td></tr>`).join("")}
              </tbody></table></div>
              ${
                p.balance
                  ? `<label class="check"><input type="checkbox" id="im-balance" checked> Set the balance to ${money(p.balance.amount)} (from the statement${p.balance.date ? `, ${shortDate(p.balance.date)}` : ""})</label>`
                  : '<p class="section-note">No balance in this file; confirm the balance separately.</p>'
              }
              ${p.kind === "csv" && !p.known ? '<label class="field">Remember this layout as<input id="im-format" placeholder="e.g. Barclays CSV"></label>' : ""}
              <div class="form-actions"><button type="button" class="btn btn-primary" id="im-go">Import ${p.count} transactions</button></div>`
              : ""
          }`;
        const apply = out.querySelector("#mp-apply");
        if (apply) {
          apply.addEventListener("click", async () => {
            mapping = readMapping(body);
            try {
              render(await api.previewStatement(account.id, { text, mapping }));
            } catch (err) {
              fail(feedback, err);
            }
          });
        }
        const go = out.querySelector("#im-go");
        if (go) {
          go.addEventListener("click", async () => {
            go.disabled = true;
            try {
              const res = await api.importStatement(account.id, {
                text,
                mapping,
                use_balance: !!(out.querySelector("#im-balance") && out.querySelector("#im-balance").checked),
                format_name: (out.querySelector("#im-format") || {}).value || "",
              });
              out.innerHTML = `<div class="notice green">Imported: ${res.new} new, ${res.imported - res.new} already here. Data now runs to ${shortDate(res.through)}.</div>
                <div class="form-actions"><button type="button" class="btn btn-primary" id="im-done">Done</button></div>`;
              out.querySelector("#im-done").addEventListener("click", () => {
                closeModal();
                notifyChange();
              });
            } catch (err) {
              go.disabled = false;
              fail(feedback, err);
            }
          });
        }
      };

      body.querySelector("#im-file").addEventListener("change", async (e) => {
        const file = e.target.files[0];
        if (!file) return;
        text = await file.text();
        mapping = null;
        out.innerHTML = '<p class="section-note">Reading…</p>';
        try {
          render(await api.previewStatement(account.id, { text }));
        } catch (err) {
          out.innerHTML = "";
          fail(feedback, err);
        }
      });
    },
    { wide: true }
  );
}

// --- Transactions -------------------------------------------------------------------

export async function openTransactionsModal(account) {
  const rows = await api.getTransactions(account.id, 100);
  openModal(
    `
    <h3>Transactions: ${escapeHtml(account.owner)} ${escapeHtml(account.name)}</h3>
    ${
      rows.length
        ? `<div class="scroll-x"><table class="lt">
      <thead><tr><th>Date</th><th>Description</th><th>Source</th><th class="num">£</th></tr></thead>
      <tbody>${rows
        .map(
          (t) => `<tr><td class="mono">${shortDate(t.date)}</td><td>${escapeHtml(t.description)}${
            t.status === "pending" ? ' <span class="pill warn">pending</span>' : ""
          }</td><td class="muted">${escapeHtml(t.source)}</td><td class="num ${t.amount > 0 ? "blue" : ""}">${money(t.amount, { sign: true })}</td></tr>`
        )
        .join("")}</tbody>
    </table></div>`
        : '<p class="section-note">No transactions yet. Import a statement or link the account to a bank.</p>'
    }
    <div class="form-actions"><button type="button" class="btn" id="tx-close">Close</button></div>`,
    (body) => body.querySelector("#tx-close").addEventListener("click", closeModal),
    { wide: true }
  );
}

import * as api from "./api.js";
import { escapeHtml, getFocusPerson, setFocusPerson, notifyChange } from "./state.js";
import { openModal, closeModal } from "./modal.js";
import { renderScheduleFields, readScheduleFields } from "./schedule.js";
import { sectionHead, shortDate, money } from "./format.js";

function flash(el, ok, message) {
  el.innerHTML = `<div class="notice ${ok ? "green" : "red"}">${escapeHtml(message)}</div>`;
}

export async function renderSettings(container, { onSignOut }) {
  const profiles = await api.getProfiles();
  let pid = getFocusPerson();
  if (!profiles.some((p) => p.id === pid)) pid = profiles[0].id;
  const person = profiles.find((p) => p.id === pid);
  const settings = await api.getSettings(pid);

  container.innerHTML = `
    <section class="section">
      ${sectionHead(1, "People")}
      <p class="section-note">Everyone whose money you look after, plus the household for joint accounts and bills.</p>
      <div class="scroll-x"><table class="lt">
        <thead><tr><th>Name</th><th>Kind</th><th class="num">Share of Wants %</th><th style="width:1%"></th></tr></thead>
        <tbody>
          ${profiles.map((p) => `
            <tr>
              <td>${escapeHtml(p.name)}</td>
              <td>${p.kind === "household" ? "Household (joint)" : "Person"}</td>
              <td class="num">${p.kind === "household" ? "" : `<input class="num-input" style="max-width:80px" data-share="${p.id}" inputmode="numeric" value="${Math.round((p.wants_share || 0) * 100)}" aria-label="${escapeHtml(p.name)}'s share of Wants">`}</td>
              <td style="white-space:nowrap">
                <button type="button" class="btn btn-small" data-rename="${p.id}">Rename</button>
                ${p.kind === "household" ? "" : `<button type="button" class="btn btn-small btn-danger" data-delete="${p.id}">Remove</button>`}
              </td>
            </tr>`).join("")}
        </tbody>
      </table></div>
      <form class="form-row" id="st-add-person" style="align-items:end;max-width:520px">
        <label class="field">New person<input id="st-new-name" placeholder="Arthur"></label>
        <div><button type="submit" class="btn btn-primary">Add person</button></div>
      </form>
      <div class="form-actions" style="justify-content:flex-start"><button type="button" class="btn" id="st-save-shares">Save shares</button></div>
      <p class="section-note">Shares run one budget for the household: everyone's income in one pot, split by the Household's percentages and reset day below, with the Wants divided by these shares. Leave everyone at 0 to keep separate budgets.</p>
      <div id="st-people-feedback"></div>
    </section>

    <section class="section">
      ${sectionHead(2, "Cycle and split")}
      <div class="person-tabs" role="group" aria-label="Person">
        ${profiles.map((p) => `<button type="button" data-person="${p.id}" aria-pressed="${p.id === pid}">${escapeHtml(p.name)}</button>`).join("")}
      </div>
      <div class="two-col">
        <form class="panel" id="st-cycle">
          <h3>Budget cycle, ${escapeHtml(person.name)}</h3>
          <p class="section-note">When ${escapeHtml(person.name)}'s month starts again, usually payday or the UC assessment date. Next reset: <span class="mono" id="st-next-reset">${shortDate(settings.next_date)}</span>.</p>
          <div id="st-cycle-fields" class="form"></div>
          <div class="form-actions"><button type="submit" class="btn btn-primary">Save cycle</button></div>
          <div id="st-cycle-feedback"></div>
        </form>
        <form class="panel" id="st-split">
          <h3>Split and bucket names</h3>
          ${["needs", "wants", "savings"].map((b) => `
            <div class="form-row">
              <label class="field">Name<input id="st-${b}-label" value="${escapeHtml(settings[`${b}_label`])}"></label>
              <label class="field">Target %<input id="st-${b}-pct" class="num-input" inputmode="numeric" value="${Math.round(settings[`${b}_pct`] * 100)}"></label>
            </div>`).join("")}
          <div class="form-actions"><button type="submit" class="btn btn-primary">Save split</button></div>
          <div id="st-split-feedback"></div>
        </form>
      </div>
    </section>

    <section class="section">
      ${sectionHead(3, "Import and export")}
      <div class="panel">
        <p class="section-note">CSV of ${escapeHtml(person.name)}'s income, items and pots. The format is the same as v1, so old exports still import. Accounts and dates aren't in the CSV yet.</p>
        <div class="section-tools">
          <a class="btn" href="${api.exportCsvUrl(pid)}" download>Export ${escapeHtml(person.name)}</a>
          <a class="btn" href="${api.templateCsvUrl()}" download>Blank template</a>
          <a class="btn" href="${api.exampleCsvUrl()}" download>Example</a>
          <button type="button" class="btn" id="st-import">Import CSV into ${escapeHtml(person.name)}</button>
        </div>
      </div>
    </section>

    <section class="section">
      ${sectionHead(4, "Login")}
      <div class="two-col">
        <form class="panel" id="st-password">
          <h3>Change password</h3>
          <label class="field">Current password<input type="password" id="st-pw-current" autocomplete="current-password"></label>
          <label class="field">New password (10+ characters)<input type="password" id="st-pw-new" autocomplete="new-password"></label>
          <div class="form-actions"><button type="submit" class="btn btn-primary">Change password</button></div>
          <div id="st-pw-feedback"></div>
        </form>
        <div class="panel">
          <h3>Session</h3>
          <p class="section-note">Changing the password signs out every other browser. Signing in lasts 30 days.</p>
          <div class="section-tools"><button type="button" class="btn" id="st-signout">Sign out</button></div>
        </div>
      </div>
    </section>`;

  // People
  const peopleFeedback = container.querySelector("#st-people-feedback");
  container.querySelector("#st-save-shares").addEventListener("click", async () => {
    const shares = {};
    let total = 0;
    for (const input of container.querySelectorAll("[data-share]")) {
      const v = parseFloat(input.value);
      if (Number.isNaN(v) || v < 0 || v > 100) return flash(peopleFeedback, false, "Each share is a percentage from 0 to 100.");
      shares[input.dataset.share] = v / 100;
      total += v;
    }
    if (total > 100.01) return flash(peopleFeedback, false, `Shares add up to ${total}%; they can't be more than 100%.`);
    try {
      await api.setShares(shares);
      notifyChange();
      flash(peopleFeedback, true, total ? "Shares saved. The Budget page's Household tab now shows the household budget." : "Shares cleared.");
    } catch (err) {
      flash(peopleFeedback, false, err.message);
    }
  });
  container.querySelector("#st-add-person").addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = container.querySelector("#st-new-name").value.trim();
    if (!name) return;
    try {
      await api.createProfile(name);
      notifyChange();
    } catch (err) {
      flash(peopleFeedback, false, err.message);
    }
  });
  container.querySelectorAll("[data-rename]").forEach((b) =>
    b.addEventListener("click", () => openRenameModal(profiles.find((p) => p.id === parseInt(b.dataset.rename, 10))))
  );
  container.querySelectorAll("[data-delete]").forEach((b) =>
    b.addEventListener("click", () => openDeleteModal(profiles.find((p) => p.id === parseInt(b.dataset.delete, 10))))
  );

  // Cycle and split
  container.querySelectorAll("[data-person]").forEach((b) =>
    b.addEventListener("click", () => {
      setFocusPerson(parseInt(b.dataset.person, 10));
      renderSettings(container, { onSignOut });
    })
  );
  renderScheduleFields(container.querySelector("#st-cycle-fields"), settings.schedule);
  container.querySelector("#st-cycle").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fb = container.querySelector("#st-cycle-feedback");
    try {
      const result = await api.updateSchedule(pid, readScheduleFields(container.querySelector("#st-cycle-fields")));
      container.querySelector("#st-next-reset").textContent = shortDate(result.next_date);
      flash(fb, true, "Saved.");
    } catch (err) {
      flash(fb, false, err.message);
    }
  });
  container.querySelector("#st-split").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fb = container.querySelector("#st-split-feedback");
    const read = (b) => parseInt(container.querySelector(`#st-${b}-pct`).value, 10) || 0;
    const pcts = { needs: read("needs"), wants: read("wants"), savings: read("savings") };
    if (pcts.needs + pcts.wants + pcts.savings > 100) {
      flash(fb, false, "The three targets can't add up to more than 100%.");
      return;
    }
    try {
      await api.updateBucketPercentages(pid, { needs_pct: pcts.needs / 100, wants_pct: pcts.wants / 100, savings_pct: pcts.savings / 100 });
      await api.updateBucketLabels(pid, {
        needs_label: container.querySelector("#st-needs-label").value.trim(),
        wants_label: container.querySelector("#st-wants-label").value.trim(),
        savings_label: container.querySelector("#st-savings-label").value.trim(),
      });
      flash(fb, true, "Saved.");
    } catch (err) {
      flash(fb, false, err.message);
    }
  });

  container.querySelector("#st-import").addEventListener("click", () => openImportModal(person));

  // Login
  container.querySelector("#st-password").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fb = container.querySelector("#st-pw-feedback");
    try {
      await api.changePassword(container.querySelector("#st-pw-current").value, container.querySelector("#st-pw-new").value);
      container.querySelector("#st-pw-current").value = "";
      container.querySelector("#st-pw-new").value = "";
      flash(fb, true, "Password changed. Other browsers are signed out.");
    } catch (err) {
      flash(fb, false, err.message);
    }
  });
  container.querySelector("#st-signout").addEventListener("click", async () => {
    await api.logout();
    onSignOut();
  });
}

function openRenameModal(profile) {
  openModal(
    `<h3>Rename ${escapeHtml(profile.name)}</h3>
     <form class="form" novalidate>
       <label class="field">Name<input id="rn-name" value="${escapeHtml(profile.name)}"></label>
       <div id="rn-feedback"></div>
       <div class="form-actions"><button type="button" class="btn" id="rn-cancel">Cancel</button><button type="submit" class="btn btn-primary">Save</button></div>
     </form>`,
    (body) => {
      body.querySelector("#rn-cancel").addEventListener("click", closeModal);
      body.querySelector("form").addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          await api.renameProfile(profile.id, body.querySelector("#rn-name").value.trim());
          closeModal();
          notifyChange();
        } catch (err) {
          flash(body.querySelector("#rn-feedback"), false, err.message);
        }
      });
    }
  );
}

function openDeleteModal(profile) {
  openModal(
    `<h3>Remove ${escapeHtml(profile.name)}?</h3>
     <p class="section-note">This permanently deletes ${escapeHtml(profile.name)}'s accounts, income, items and pots. It can't be undone. Export a CSV first if you might want it back.</p>
     <form class="form" novalidate>
       <label class="field">Type ${escapeHtml(profile.name)} to confirm<input id="del-confirm" autocomplete="off"></label>
       <div id="del-feedback"></div>
       <div class="form-actions"><button type="button" class="btn" id="del-cancel">Cancel</button><button type="submit" class="btn btn-danger">Remove</button></div>
     </form>`,
    (body) => {
      body.querySelector("#del-cancel").addEventListener("click", closeModal);
      body.querySelector("form").addEventListener("submit", async (e) => {
        e.preventDefault();
        if (body.querySelector("#del-confirm").value.trim() !== profile.name) {
          flash(body.querySelector("#del-feedback"), false, "The name doesn't match.");
          return;
        }
        try {
          await api.deleteProfile(profile.id);
          closeModal();
          notifyChange();
        } catch (err) {
          flash(body.querySelector("#del-feedback"), false, err.message);
        }
      });
    }
  );
}

function openImportModal(person) {
  openModal(
    `<h3>Import CSV into ${escapeHtml(person.name)}</h3>
     <div class="form">
       <label class="field">CSV file<input type="file" id="im-file" accept=".csv,text/csv"></label>
       <div class="form-row">
         <label class="check"><input type="radio" name="im-mode" value="append" checked> Add to what's there</label>
         <label class="check"><input type="radio" name="im-mode" value="replace"> Replace ${escapeHtml(person.name)}'s items</label>
       </div>
       <div class="form-actions"><button type="button" class="btn" id="im-preview">Preview</button></div>
       <div id="im-results"></div>
     </div>`,
    (body) => {
      const results = body.querySelector("#im-results");
      body.querySelector("#im-preview").addEventListener("click", async () => {
        const file = body.querySelector("#im-file").files[0];
        if (!file) return;
        const text = await file.text();
        const result = await api.previewCsv(person.id, text);
        if (result.errors.length) {
          results.innerHTML = `<div class="notice red">${result.errors.length} row${result.errors.length === 1 ? "" : "s"} need fixing first:</div>
            <ul>${result.errors.map((x) => `<li>${escapeHtml(x)}</li>`).join("")}</ul>`;
          return;
        }
        results.innerHTML = `
          <div class="notice green">${result.rows.length} rows ready.</div>
          <div class="scroll-x"><table class="lt"><thead><tr><th>Type</th><th>Name</th><th class="num">£</th></tr></thead><tbody>
            ${result.rows.map((r) => `<tr><td>${escapeHtml(r.type)}</td><td>${escapeHtml(r.name)}</td><td class="num">${money(r.amount ?? r.balance)}</td></tr>`).join("")}
          </tbody></table></div>
          <div class="form-actions"><button type="button" class="btn btn-primary" id="im-commit">Import these rows</button></div>`;
        results.querySelector("#im-commit").addEventListener("click", async () => {
          const mode = body.querySelector('input[name="im-mode"]:checked').value;
          await api.commitCsv(person.id, text, mode);
          closeModal();
          notifyChange();
        });
      });
    }
  );
}

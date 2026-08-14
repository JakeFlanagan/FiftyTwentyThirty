import * as api from "./api.js";
import { escapeHtml, notifyChange } from "./state.js";
import { openModal } from "./modal.js";

export function renderImportExport(profileId) {
  const container = document.getElementById("import-export-card");

  container.innerHTML = `
    <h2>Import / export</h2>

    <h3>Backup &amp; templates</h3>
    <p class="summary-sub">Download a template to fill in, or export what's here now as a backup.</p>
    <div class="csv-link-row">
      <a class="secondary-button" href="${api.templateCsvUrl()}" download>Download template CSV</a>
      <a class="secondary-button" href="${api.exampleCsvUrl()}" download>Download example CSV</a>
      <a class="secondary-button" href="${api.exportCsvUrl(profileId)}" download>Export my data</a>
    </div>

    <h3>Import from CSV</h3>
    <p class="summary-sub">Bring in bills, wants, savings, income, and pots from a spreadsheet.</p>
    <button class="secondary-button" id="open-import">Import CSV</button>
  `;

  container.querySelector("#open-import").addEventListener("click", () => openImportModal(profileId));
}

function openImportModal(profileId) {
  openModal(
    `
      <h3>Import from CSV</h3>
      <label class="secondary-button file-picker-button" for="csv-file">Browse for CSV</label>
      <input type="file" id="csv-file" accept=".csv" class="file-input-hidden">
      <p class="summary-sub" id="csv-file-name">No file selected.</p>
      <div id="csv-import-options" class="hidden">
        <label><input type="radio" name="import-mode" value="append" checked> Append to existing data</label>
        <label><input type="radio" name="import-mode" value="replace"> Replace existing data</label>
        <button class="secondary-button" id="preview-button">Preview</button>
      </div>
      <div id="csv-preview-results"></div>
    `,
    (body) => {
      const fileInput = body.querySelector("#csv-file");
      const fileName = body.querySelector("#csv-file-name");
      const options = body.querySelector("#csv-import-options");

      fileInput.addEventListener("change", () => {
        body.querySelector("#csv-preview-results").innerHTML = "";
        if (!fileInput.files.length) {
          fileName.textContent = "No file selected.";
          options.classList.add("hidden");
          return;
        }
        fileName.textContent = fileInput.files[0].name;
        options.classList.remove("hidden");
      });

      body.querySelector("#preview-button").addEventListener("click", async () => {
        if (!fileInput.files.length) return;
        const csvText = await fileInput.files[0].text();
        const result = await api.previewCsv(profileId, csvText);
        renderPreview(profileId, result, csvText, body);
      });
    }
  );
}

function renderPreview(profileId, result, csvText, body) {
  const resultsEl = body.querySelector("#csv-preview-results");

  if (result.errors.length > 0) {
    resultsEl.innerHTML = `
      <div class="feedback-banner red">
        ${result.errors.length} row${result.errors.length === 1 ? "" : "s"} need fixing before you can import:
      </div>
      <ul>${result.errors.map((err) => `<li>${escapeHtml(err)}</li>`).join("")}</ul>
    `;
    return;
  }

  resultsEl.innerHTML = `
    <div class="feedback-banner green">${result.rows.length} rows ready to import.</div>
    <table>
      <thead><tr><th>Type</th><th>Name</th><th>Amount</th></tr></thead>
      <tbody>
        ${result.rows
          .map(
            (row) =>
              `<tr><td>${row.type}</td><td>${escapeHtml(row.name)}</td><td>£${(row.amount ?? row.balance).toFixed(2)}</td></tr>`
          )
          .join("")}
      </tbody>
    </table>
    <button class="primary-button" id="commit-import">Import these rows</button>
  `;

  resultsEl.querySelector("#commit-import").addEventListener("click", async () => {
    const mode = body.querySelector('input[name="import-mode"]:checked').value;
    await api.commitCsv(profileId, csvText, mode);
    resultsEl.innerHTML = '<div class="feedback-banner green">Import complete.</div>';
    notifyChange();
  });
}

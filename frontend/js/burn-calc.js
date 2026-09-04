import * as api from "./api.js";
import { openModal } from "./modal.js";
import { formatNextDate } from "./schedule.js";

const CALENDAR_ICON = `
  <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
    <rect x="3" y="4" width="18" height="18" rx="2"></rect>
    <line x1="16" y1="2" x2="16" y2="6"></line>
    <line x1="8" y1="2" x2="8" y2="6"></line>
    <line x1="3" y1="10" x2="21" y2="10"></line>
  </svg>
`;

function toIso(d) {
  const month = `${d.getMonth() + 1}`.padStart(2, "0");
  const day = `${d.getDate()}`.padStart(2, "0");
  return `${d.getFullYear()}-${month}-${day}`;
}

function addDays(isoDate, days) {
  const d = new Date(`${isoDate}T00:00:00`);
  d.setDate(d.getDate() + days);
  return toIso(d);
}

function daysBetween(fromIso, toIsoDate) {
  const from = new Date(`${fromIso}T00:00:00`);
  const to = new Date(`${toIsoDate}T00:00:00`);
  return Math.round((to - from) / 86400000);
}

export async function openBurnCalcModal(profileId) {
  const summary = await api.getSummary(profileId);
  const defaultDays = summary.wants_burn_rate.days_remaining;
  const todayIso = toIso(new Date());
  const resetIso = addDays(todayIso, defaultDays);

  openModal(
    `
      <h3>Burn rate calculator</h3>
      <label>Spending money left (£)<input type="number" step="0.01" min="0" id="burn-calc-input" placeholder="0.00"></label>
      <div class="burn-rate">
        <div><span id="burn-calc-daily">£0.00</span><small>per day</small></div>
        <div><span id="burn-calc-weekly">£0.00</span><small>per week</small></div>
        <div class="burn-days">
          <div>
            <span id="burn-calc-days">${defaultDays}</span>
            <small id="burn-calc-days-label">days left</small>
          </div>
          <button type="button" class="burn-date-toggle" id="burn-date-toggle"
                  aria-label="Count down to a custom date" aria-expanded="false">${CALENDAR_ICON}</button>
        </div>
      </div>
      <div class="burn-custom-date hidden" id="burn-custom-date">
        <label>Count down to<input type="date" id="burn-date-input" min="${todayIso}" value="${resetIso}"></label>
        <button type="button" class="burn-date-clear" id="burn-date-clear">Use reset date (${formatNextDate(resetIso)})</button>
      </div>
    `,
    (body) => {
      const input = body.querySelector("#burn-calc-input");
      const dailyEl = body.querySelector("#burn-calc-daily");
      const weeklyEl = body.querySelector("#burn-calc-weekly");
      const daysEl = body.querySelector("#burn-calc-days");
      const daysLabel = body.querySelector("#burn-calc-days-label");
      const toggle = body.querySelector("#burn-date-toggle");
      const dateRow = body.querySelector("#burn-custom-date");
      const dateInput = body.querySelector("#burn-date-input");
      const clearButton = body.querySelector("#burn-date-clear");

      // null means "follow the reset date from settings"; the modal is rebuilt
      // on every open, so closing it always drops back to that default.
      let customIso = null;

      const activeDays = () => (customIso === null ? defaultDays : daysBetween(todayIso, customIso));

      function render() {
        const days = activeDays();
        daysEl.textContent = Math.max(days, 0);
        daysLabel.textContent = customIso === null ? "days left" : `days to ${formatNextDate(customIso)}`;

        const amount = parseFloat(input.value);
        if (!amount || amount <= 0 || days <= 0) {
          dailyEl.textContent = "£0.00";
          weeklyEl.textContent = "£0.00";
          return;
        }
        const daily = amount / days;
        dailyEl.textContent = `£${daily.toFixed(2)}`;
        weeklyEl.textContent = `£${Math.min(daily * 7, amount).toFixed(2)}`;
      }

      input.addEventListener("input", render);

      toggle.addEventListener("click", () => {
        const opening = dateRow.classList.contains("hidden");
        dateRow.classList.toggle("hidden", !opening);
        toggle.classList.toggle("active", opening);
        toggle.setAttribute("aria-expanded", String(opening));
        if (opening) {
          dateInput.focus();
        } else {
          customIso = null;
          dateInput.value = resetIso;
          render();
        }
      });

      dateInput.addEventListener("change", () => {
        customIso = dateInput.value || null;
        render();
      });

      clearButton.addEventListener("click", () => {
        customIso = null;
        dateInput.value = resetIso;
        render();
      });
    }
  );
}

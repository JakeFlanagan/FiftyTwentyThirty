import * as api from "./api.js";
import { openModal } from "./modal.js";

export async function openBurnCalcModal(profileId) {
  const summary = await api.getSummary(profileId);
  const burnRate = summary.wants_burn_rate;

  openModal(
    `
      <h3>Burn rate calculator</h3>
      <label>Spending money left (£)<input type="number" step="0.01" min="0" id="burn-calc-input" placeholder="0.00"></label>
      <div class="burn-rate">
        <div><span id="burn-calc-daily">£0.00</span><small>per day</small></div>
        <div><span id="burn-calc-weekly">£0.00</span><small>per week</small></div>
        <div><span>${burnRate.days_remaining}</span><small>days left</small></div>
      </div>
    `,
    (body) => {
      const input = body.querySelector("#burn-calc-input");
      const dailyEl = body.querySelector("#burn-calc-daily");
      const weeklyEl = body.querySelector("#burn-calc-weekly");
      input.addEventListener("input", () => {
        const amount = parseFloat(input.value);
        if (!amount || amount <= 0 || burnRate.days_remaining <= 0) {
          dailyEl.textContent = "£0.00";
          weeklyEl.textContent = "£0.00";
          return;
        }
        const daily = amount / burnRate.days_remaining;
        const weekly = Math.min(daily * 7, amount);
        dailyEl.textContent = `£${daily.toFixed(2)}`;
        weeklyEl.textContent = `£${weekly.toFixed(2)}`;
      });
    }
  );
}

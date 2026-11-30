import { escapeHtml } from "./state.js";
import { money, dayLabel, isWeekend, isMonthStart, shortDate } from "./format.js";

// Lanes: one row per person, one column per day, each scheduled item a
// clickable chip showing the amount and the account's balance afterwards.
export function renderTimeline(container, overview, { onEventClick, showBalance = true } = {}) {
  const { days, people, events, today } = overview;
  const byCell = new Map();
  events.forEach((e, i) => {
    const key = `${e.profile_id}|${e.date}`;
    if (!byCell.has(key)) byCell.set(key, []);
    byCell.get(key).push(i);
  });

  const dayClass = (d) =>
    [d === today ? "today" : "", isWeekend(d) ? "weekend" : "", isMonthStart(d) && d !== days[0] ? "month-start" : ""]
      .filter(Boolean)
      .join(" ");

  const head = `
    <div class="lane head" role="row">
      <div class="lane-name">Lane</div>
      ${days.map((d) => `<div class="${dayClass(d)}" title="${shortDate(d)}">${isMonthStart(d) ? shortDate(d) : dayLabel(d)}</div>`).join("")}
    </div>`;

  const lanes = people
    .map((p) => {
      const cells = days
        .map((d) => {
          const idx = byCell.get(`${p.id}|${d}`) || [];
          const chips = idx
            .map((i) => {
              const e = events[i];
              const cls = ["ev", e.kind, e.below_zero ? "bad" : "", e.account_id == null ? "noacc" : "", e.done ? "done" : ""].join(" ");
              const after = showBalance && e.balance_after != null ? `<div class="after">→ ${money(e.balance_after)}</div>` : "";
              const title = `${e.name}: ${money(e.amount, { sign: true })}${e.account_name ? ` · ${e.account_name}` : " · no account"}`;
              return `<button type="button" class="${cls}" data-ev="${i}" title="${escapeHtml(title)}"><div>${escapeHtml(e.name)}</div><div class="amt">${money(e.amount, { sign: true })}</div>${after}</button>`;
            })
            .join("");
          return `<div class="${[d === today ? "today" : "", isMonthStart(d) && d !== days[0] ? "month-start" : ""].filter(Boolean).join(" ")}">${chips}</div>`;
        })
        .join("");
      return `<div class="lane"><div class="lane-name">${escapeHtml(p.name)}</div>${cells}</div>`;
    })
    .join("");

  container.innerHTML = `
    <div class="scroll-x">
      <div class="lanes" style="--days:${days.length}; min-width:${110 + days.length * 76}px">${head}${lanes}</div>
    </div>
    <div class="legend">
      <span><i style="background:var(--ink)"></i>Bill</span>
      <span><i style="background:var(--grey)"></i>Spending</span>
      <span><i style="background:#f4f4f1;border-left:4px double var(--grey)"></i>Transfer</span>
      <span><i style="background:var(--blue)"></i>Income</span>
      <span><i style="background:var(--red)"></i>Takes the account below zero</span>
      <span><i style="background:none;border:1px dashed var(--ink)"></i>No account set</span>
      ${showBalance ? "<span>→ balance after</span>" : ""}
    </div>`;

  if (onEventClick) {
    container.querySelectorAll("[data-ev]").forEach((btn) => {
      btn.addEventListener("click", () => onEventClick(events[parseInt(btn.dataset.ev, 10)]));
    });
  }
}

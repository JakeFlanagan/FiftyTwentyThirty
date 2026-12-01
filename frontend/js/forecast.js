// The whole plan run forward month by month from today's balances, joined to
// month-end balances rebuilt from past transactions.
import * as api from "./api.js";
import { escapeHtml } from "./state.js";
import { money, sectionHead } from "./format.js";

// Categorical slots in fixed order, checked for colour-blind separation.
const SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const monthName = (key, short = false) =>
  short ? `${MONTHS[parseInt(key.slice(5, 7), 10) - 1]} ${key.slice(2, 4)}` : `${MONTHS[parseInt(key.slice(5, 7), 10) - 1]} ${key.slice(0, 4)}`;

let horizon = 12;

export async function renderForecast(container) {
  const data = await api.getForecast(horizon);
  const accName = (a) => (a.owner === "Household" || a.name.startsWith(a.owner) ? a.name : `${a.owner} ${a.name}`);
  const rows = [
    ...data.history.map((h) => ({ month: h.month, balances: h.balances, past: true })),
    ...data.forecast.map((f) => ({ ...f, past: false })),
  ];
  // Only accounts that move: a balance that sits still all the way through is noise here.
  const series = data.accounts
    .filter((a) => new Set(rows.map((r) => r.balances[a.id]).filter((v) => v != null)).size > 1)
    .slice(0, SERIES.length)
    .map((a, i) => ({ ...a, color: SERIES[i] }));

  const hb = data.accounts.find((a) => a.role === "bills" && a.owner === "Household") || data.accounts.find((a) => a.role === "bills");
  const savingsAcc = data.accounts.find((a) => a.role === "savings" && a.owner === "Household");
  const last = data.forecast[data.forecast.length - 1];
  let lowest = null;
  if (hb) {
    for (const f of data.forecast) {
      const l = f.lows[hb.id];
      if (l && (!lowest || l.balance < lowest.balance)) lowest = l;
    }
  }
  const avgNet = data.forecast.reduce((s, f) => s + f.net, 0) / data.forecast.length;

  container.innerHTML = `
    <section class="section">
      ${sectionHead(
        1,
        "Forecast",
        `<div class="section-tools"><div class="person-tabs" role="group" aria-label="How far ahead">
          ${[6, 12, 24, 60].map((n) => `<button type="button" data-horizon="${n}" aria-pressed="${n === horizon}">${n < 24 ? `${n} months` : `${n / 12} years`}</button>`).join("")}
        </div></div>`
      )}
      <p class="section-note">Every income, bill, top-up and transfer on its schedule, with the settings as they are now, run forward from today's balances. Spending cards count as spent. Past months are rebuilt from the transactions held.</p>
      <div class="cards">
        ${savingsAcc ? `<div class="card"><div class="mono kicker">${escapeHtml(savingsAcc.name)} by ${monthName(last.month)}</div><div class="hero">£${money(last.balances[savingsAcc.id] ?? 0)}</div><div class="muted tiny">from £${money(savingsAcc.balance)} today</div></div>` : ""}
        ${hb && lowest ? `<div class="card ${lowest.balance < 0 ? "bad" : ""}"><div class="mono kicker">${escapeHtml(hb.name)} at its lowest</div><div class="hero ${lowest.balance < 0 ? "red" : ""}">£${money(lowest.balance)}</div><div class="muted tiny">${lowest.date.slice(8)} ${monthName(lowest.date)}, after ${escapeHtml(lowest.name)}${lowest.balance < 0 ? `. A float of £${money(-lowest.balance)} keeps it above zero.` : ""}</div></div>` : ""}
        <div class="card"><div class="mono kicker">Left over, average month</div><div class="hero ${avgNet < 0 ? "red" : ""}">£${money(avgNet)}</div><div class="muted tiny">income less bills, top-ups and savings; stays in ${hb ? escapeHtml(hb.name) : "the pot"}</div></div>
      </div>
    </section>
    <section class="section">
      ${sectionHead(2, "Balances, month end")}
      ${series.length ? `<div class="chart" id="fc-chart"></div>
      <div class="legend" aria-label="Key">
        ${series.map((s) => `<span><i style="background:${s.color}"></i>${escapeHtml(accName(s))}</span>`).join("")}
        <span><i class="dash"></i>forecast</span>
      </div>` : '<div class="empty">No account balances move in this plan.</div>'}
    </section>
    <section class="section">
      ${sectionHead(3, "Month by month")}
      <div class="scroll-x"><table class="lt">
        <thead><tr><th>Month</th><th class="num">Income £</th><th class="num">Bills £</th><th class="num">Own wants £</th><th class="num">Top-ups £</th><th class="num">Savings £</th><th class="num">Left £</th>
          ${hb ? `<th class="num">${escapeHtml(hb.name)} end £</th><th class="num">Lowest £</th>` : ""}
          ${savingsAcc ? `<th class="num">${escapeHtml(savingsAcc.name)} £</th>` : ""}</tr></thead>
        <tbody>
          ${data.forecast.map((f) => {
            const low = hb ? f.lows[hb.id] : null;
            return `<tr>
              <td>${monthName(f.month)}</td><td class="num blue">${money(f.income)}</td><td class="num">${money(f.needs)}</td><td class="num">${money(f.wants)}</td>
              <td class="num">${money(f.topups)}</td><td class="num">${money(f.savings)}</td><td class="num ${f.net < 0 ? "red" : ""}">${money(f.net, { sign: true })}</td>
              ${hb ? `<td class="num">${money(f.balances[hb.id] ?? 0)}</td><td class="num ${low && low.balance < 0 ? "red strong" : ""}" title="${low ? escapeHtml(`${low.date}: ${low.name}`) : ""}">${low ? money(low.balance) : ""}</td>` : ""}
              ${savingsAcc ? `<td class="num">${money(f.balances[savingsAcc.id] ?? 0)}</td>` : ""}
            </tr>`;
          }).join("")}
        </tbody>
      </table></div>
      <p class="section-note">Months with five paydays or five Mondays run higher on income or top-ups; the plan evens out over the year.</p>
    </section>`;

  container.querySelectorAll("[data-horizon]").forEach((b) =>
    b.addEventListener("click", () => {
      horizon = parseInt(b.dataset.horizon, 10);
      renderForecast(container);
    })
  );
  if (series.length) drawChart(container.querySelector("#fc-chart"), rows, series, data.history.length);
}

function drawChart(el, rows, series, pastCount) {
  const W = Math.max(320, el.clientWidth || 900);
  const H = 300;
  const narrow = W < 600;
  const pad = { l: 56, r: narrow ? 16 : 170, t: 16, b: 32 };
  const values = rows.flatMap((r) => series.map((s) => r.balances[s.id]).filter((v) => v != null));
  let lo = Math.min(0, ...values);
  let hi = Math.max(...values, 1);
  const step = niceStep((hi - lo) / 5);
  lo = Math.floor(lo / step) * step;
  hi = Math.ceil(hi / step) * step;
  const x = (i) => pad.l + (rows.length === 1 ? 0 : (i / (rows.length - 1)) * (W - pad.l - pad.r));
  const y = (v) => pad.t + (1 - (v - lo) / (hi - lo)) * (H - pad.t - pad.b);
  const ticks = [];
  for (let v = lo; v <= hi + step / 2; v += step) ticks.push(v);
  const every = Math.ceil(rows.length / Math.max(2, Math.floor((W - pad.l - pad.r) / 70)));

  const path = (s, from, to) => {
    const pts = [];
    for (let i = from; i <= to; i++) {
      const v = rows[i] && rows[i].balances[s.id];
      if (v != null) pts.push(`${pts.length ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`);
    }
    return pts.join("");
  };
  // The forecast line starts from the last past point so the two join up.
  const split = Math.max(0, pastCount - 1);
  const lastIdx = rows.length - 1;
  const labels = series
    .map((s) => ({ s, v: rows[lastIdx].balances[s.id] }))
    .filter((l) => l.v != null)
    .sort((a, b) => y(a.v) - y(b.v));
  // Spread end labels so they don't overlap, keeping them inside the plot.
  let prev = -Infinity;
  labels.forEach((l) => {
    l.y = Math.max(y(l.v), prev + 15);
    prev = l.y;
  });
  let floor = H - pad.b - 4;
  for (let k = labels.length - 1; k >= 0; k--) {
    if (labels[k].y > floor) labels[k].y = floor;
    floor = labels[k].y - 15;
  }

  el.innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="Month-end balances, past and forecast">
      ${ticks.map((v) => `<line x1="${pad.l}" x2="${W - pad.r}" y1="${y(v)}" y2="${y(v)}" stroke="${v === 0 ? "var(--ink)" : "var(--rule-soft)"}" stroke-width="1"/>
        <text x="${pad.l - 8}" y="${y(v) + 4}" text-anchor="end" class="axis">${money(v).replace(".00", "")}</text>`).join("")}
      ${rows.map((r, i) => (i % every === 0 || i === lastIdx ? `<text x="${x(i)}" y="${H - 10}" text-anchor="middle" class="axis">${monthName(r.month, true)}</text>` : "")).join("")}
      ${pastCount ? `<line x1="${x(split)}" x2="${x(split)}" y1="${pad.t}" y2="${H - pad.b}" stroke="var(--faint)" stroke-dasharray="2 3"/><text x="${x(split) + 4}" y="${pad.t + 10}" class="axis">now</text>` : ""}
      ${series.map((s) => `
        ${pastCount > 1 ? `<path d="${path(s, 0, split)}" fill="none" stroke="${s.color}" stroke-width="2" stroke-linejoin="round"/>` : ""}
        <path d="${path(s, split, lastIdx)}" fill="none" stroke="${s.color}" stroke-width="2" stroke-dasharray="6 4" stroke-linejoin="round"/>`).join("")}
      ${labels.map((l) => `<circle cx="${x(lastIdx)}" cy="${y(l.v)}" r="4" fill="${l.s.color}" stroke="var(--sheet)" stroke-width="2"/>
        ${narrow ? "" : `<text x="${x(lastIdx) + 10}" y="${l.y + 4}" class="label">${escapeHtml(l.s.name)} ${money(l.v).replace(/\.\d\d$/, "")}</text>`}`).join("")}
      <line id="fc-cross" x1="0" x2="0" y1="${pad.t}" y2="${H - pad.b}" stroke="var(--ink)" stroke-width="1" visibility="hidden"/>
      <rect x="${pad.l}" y="${pad.t}" width="${W - pad.l - pad.r}" height="${H - pad.t - pad.b}" fill="transparent" id="fc-hit"/>
    </svg>
    <div class="tip hidden" id="fc-tip"></div>`;

  const hit = el.querySelector("#fc-hit");
  const cross = el.querySelector("#fc-cross");
  const tip = el.querySelector("#fc-tip");
  hit.addEventListener("mousemove", (ev) => {
    const box = el.querySelector("svg").getBoundingClientRect();
    const px = ((ev.clientX - box.left) / box.width) * W;
    const i = Math.max(0, Math.min(lastIdx, Math.round(((px - pad.l) / (W - pad.l - pad.r)) * lastIdx)));
    const r = rows[i];
    cross.setAttribute("x1", x(i));
    cross.setAttribute("x2", x(i));
    cross.setAttribute("visibility", "visible");
    tip.innerHTML = `<div class="mono tiny">${monthName(r.month)}${r.past ? "" : " · forecast"}</div>${series
      .filter((s) => r.balances[s.id] != null)
      .map((s) => `<div><i style="background:${s.color}"></i>${escapeHtml(s.name)} <span class="mono">£${money(r.balances[s.id])}</span></div>`)
      .join("")}`;
    tip.classList.remove("hidden");
    const left = (x(i) / W) * box.width;
    tip.style.left = `${Math.min(left + 12, box.width - 220)}px`;
  });
  hit.addEventListener("mouseleave", () => {
    cross.setAttribute("visibility", "hidden");
    tip.classList.add("hidden");
  });
}

function niceStep(raw) {
  const mag = 10 ** Math.floor(Math.log10(Math.max(raw, 1)));
  const n = raw / mag;
  return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * mag;
}

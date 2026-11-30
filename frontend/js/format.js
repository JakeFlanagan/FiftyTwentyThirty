const MINUS = "−";

// 1234.5 -> "1,234.50"; negatives use a true minus sign so columns line up.
export function money(value, { sign = false } = {}) {
  if (value == null || Number.isNaN(value)) return "";
  const abs = Math.abs(value).toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  if (value < 0) return `${MINUS}${abs}`;
  return sign && value > 0 ? `+${abs}` : abs;
}

export function pounds(value) {
  if (value == null) return "";
  return value < 0 ? `${MINUS}£${money(-value)}` : `£${money(value)}`;
}

export function pct(fraction, digits = 1) {
  return (fraction * 100).toFixed(digits);
}

// Today's date in local time as YYYY-MM-DD.
export function todayIso() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function parse(iso) {
  return new Date(`${iso}T00:00:00`);
}

// "3 Dec"
export function shortDate(iso) {
  return parse(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
}

// "Thu 3"
export function dayLabel(iso) {
  const d = parse(iso);
  return `${d.toLocaleDateString("en-GB", { weekday: "short" })} ${d.getDate()}`;
}

export function isWeekend(iso) {
  const day = parse(iso).getDay();
  return day === 0 || day === 6;
}

export function isMonthStart(iso) {
  return parse(iso).getDate() === 1;
}

export function longDate(iso) {
  return parse(iso).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
}

export function daysBetween(fromIso, toIso) {
  return Math.round((parse(toIso) - parse(fromIso)) / 86400000);
}

export const ROLE_LABELS = { income: "Income", bills: "Bills", spending: "Spending", savings: "Savings", other: "Other" };

export function sectionHead(number, title, extra = "") {
  return `
    <div class="section-head">
      <h2><span class="sec">${String(number).padStart(2, "0")}</span>${title}</h2>
      ${extra}
    </div>`;
}

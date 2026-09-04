import * as api from "./api.js";
import { escapeHtml } from "./state.js";
import { formatNextDate } from "./schedule.js";

const PIN_ICON = `
  <svg viewBox="0 0 24 24" width="24" height="24" fill="currentColor" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
    <circle cx="12" cy="8" r="4"></circle>
    <line x1="12" y1="12" x2="12" y2="19" stroke="#9aa0ac"></line>
  </svg>
`;

const PIN_COLORS = ["#e5484d", "#f5a623", "#3b82f6", "#22c55e", "#a855f7", "#ec4899", "#14b8a6"];

function isDueThisCycle(item, resetNextDate) {
  if (item.schedule.type === "none") {
    return item.show_on_board;
  }
  return item.next_date <= resetNextDate;
}

function renderNotice(notice) {
  const rotation = (Math.random() * 30 - 15).toFixed(1);
  const offset = Math.round(Math.random() * 16 - 8);
  const color = `color: ${PIN_COLORS[Math.floor(Math.random() * PIN_COLORS.length)]};`;
  const pinStyle = `left: calc(50% + ${offset}px); transform: translateX(-50%) rotate(${rotation}deg); ${color}`;
  const tiltSign = Math.random() < 0.5 ? -1 : 1;
  const cardTilt = (tiltSign * (0.3 + Math.random() * 2.7)).toFixed(1);
  const cardShift = Math.round(Math.random() * 12 - 6);
  return `
    <div class="notice-pin ${notice.pinned ? "pinned" : ""}" style="transform: rotate(${cardTilt}deg) translateY(${cardShift}px);">
      <span class="notice-pin-icon" style="${pinStyle}">${PIN_ICON}</span>
      <div class="notice-pin-category">${escapeHtml(notice.category)}</div>
      <div class="notice-pin-title">${escapeHtml(notice.title)}</div>
      ${notice.date ? `<div class="notice-pin-date">${formatNextDate(notice.date)}</div>` : ""}
    </div>
  `;
}

function groupByDate(dated) {
  const groups = [];
  for (const notice of dated) {
    const last = groups[groups.length - 1];
    if (last && last.date === notice.date) {
      last.notices.push(notice);
    } else {
      groups.push({ date: notice.date, notices: [notice] });
    }
  }
  return groups;
}

function renderDateGroup(group) {
  return `
    <div class="notice-date-group">
      <h3 class="notice-date-heading">${formatNextDate(group.date)}</h3>
      <div class="notice-pinned-strip">
        ${group.notices.map(renderNotice).join("")}
      </div>
    </div>
  `;
}

export async function renderNoticeBoard(profileId) {
  const container = document.getElementById("notice-board");
  const [income, lineItems, settings] = await Promise.all([
    api.getIncome(profileId),
    api.getLineItems(profileId),
    api.getSettings(profileId),
  ]);

  const notices = [
    ...income.map((src) => ({ title: src.name, category: "Payday", date: src.next_date, pinned: false })),
    ...lineItems
      .filter((item) => (item.bucket === "needs" || item.bucket === "wants") && isDueThisCycle(item, settings.next_date))
      .map((item) => ({
        title: item.name,
        category: item.bucket === "needs" ? settings.needs_label : settings.wants_label,
        date: item.next_date,
        pinned: item.schedule.type === "none",
      })),
  ];

  if (notices.length === 0) {
    container.innerHTML = `<p class="placeholder-message">Nothing pinned yet. Add an income source or a bill with a due date to see it here.</p>`;
    return;
  }

  const byTitle = (a, b) => a.title.localeCompare(b.title, undefined, { sensitivity: "base" });
  const pinned = notices.filter((n) => n.pinned).sort(byTitle);
  const dated = notices
    .filter((n) => !n.pinned)
    .sort((a, b) => a.date.localeCompare(b.date) || byTitle(a, b));
  const groups = groupByDate(dated);

  const pinnedHtml = pinned.length
    ? `<div class="notice-date-group">
        <h3 class="notice-date-heading notice-pinned-heading">Pinned</h3>
        <div class="notice-pinned-strip">${pinned.map(renderNotice).join("")}</div>
      </div>`
    : "";
  const groupsHtml = groups.map(renderDateGroup).join("");

  container.innerHTML = pinnedHtml + groupsHtml;
}

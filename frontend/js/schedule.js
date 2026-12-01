const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const ORDINAL_LABELS = { 1: "1st", 2: "2nd", 3: "3rd", 4: "4th", "-1": "Last" };

export function ordinal(n) {
  const v = n % 100;
  if (v >= 11 && v <= 13) return `${n}th`;
  switch (n % 10) {
    case 1: return `${n}st`;
    case 2: return `${n}nd`;
    case 3: return `${n}rd`;
    default: return `${n}th`;
  }
}

function jsDayToMondayFirst(jsDay) {
  return (jsDay + 6) % 7;
}

export function formatNextDate(isoDate) {
  return new Date(`${isoDate}T00:00:00`).toLocaleDateString("en-GB", {
    weekday: "short", day: "numeric", month: "short",
  });
}

export function renderScheduleFields(container, existing, { allowNone = false, allowOnce = false } = {}) {
  const sched = existing || (allowNone ? { type: "none" } : { type: "monthday", day: 1 });
  container.innerHTML = `
    <label class="field">Repeats
      <select id="sched-type">
        ${allowNone ? '<option value="none">No due date</option>' : ""}
        <option value="monthday">Day of month</option>
        <option value="weekday_ordinal">Nth / last weekday of month</option>
        <option value="interval_weeks">Every N weeks</option>
        ${allowOnce ? '<option value="once">Once, on a date</option>' : ""}
      </select>
    </label>
    <div id="sched-fields"></div>
  `;
  const select = container.querySelector("#sched-type");
  select.value = sched.type;
  const fieldsDiv = container.querySelector("#sched-fields");

  function draw(type, values) {
    if (type === "none") {
      fieldsDiv.innerHTML = "";
    } else if (type === "monthday") {
      fieldsDiv.innerHTML = `
        <label class="field">Day of month<input id="sched-day" type="number" min="1" max="31" value="${values.day ?? 1}"></label>
        <label class="field">Starts on <span class="muted tiny">(optional)</span><input id="sched-start" type="date" value="${values.anchor_date ?? ""}"></label>
      `;
    } else if (type === "weekday_ordinal") {
      const weekOrdinal = values.week_ordinal ?? 1;
      const weekday = values.weekday ?? 0;
      fieldsDiv.innerHTML = `
        <label class="field">Which<select id="sched-ordinal">
          ${[1, 2, 3, 4, -1].map((o) => `<option value="${o}" ${o === weekOrdinal ? "selected" : ""}>${ORDINAL_LABELS[o]}</option>`).join("")}
        </select></label>
        <label class="field">Weekday<select id="sched-weekday">
          ${WEEKDAYS.map((w, i) => `<option value="${i}" ${i === weekday ? "selected" : ""}>${w}</option>`).join("")}
        </select></label>
        <label class="field">Starts on <span class="muted tiny">(optional)</span><input id="sched-start" type="date" value="${values.anchor_date ?? ""}"></label>
      `;
    } else if (type === "once") {
      fieldsDiv.innerHTML = `
        <label class="field">On<input id="sched-anchor" type="date" value="${values.anchor_date ?? ""}"></label>
      `;
    } else {
      fieldsDiv.innerHTML = `
        <label class="field">Every<input id="sched-interval" type="number" min="1" value="${values.interval_weeks ?? 4}"> weeks</label>
        <label class="field">Starting on<input id="sched-anchor" type="date" value="${values.anchor_date ?? ""}"></label>
      `;
    }
  }

  draw(sched.type, sched);
  select.addEventListener("change", () => draw(select.value, {}));
}

export function readScheduleFields(container) {
  const type = container.querySelector("#sched-type").value;
  if (type === "none") {
    return { type };
  }
  if (type === "monthday") {
    return { type, day: parseInt(container.querySelector("#sched-day").value, 10), anchor_date: container.querySelector("#sched-start").value || null };
  }
  if (type === "weekday_ordinal") {
    return {
      type,
      week_ordinal: parseInt(container.querySelector("#sched-ordinal").value, 10),
      weekday: parseInt(container.querySelector("#sched-weekday").value, 10),
      anchor_date: container.querySelector("#sched-start").value || null,
    };
  }
  if (type === "once") {
    return { type, anchor_date: container.querySelector("#sched-anchor").value };
  }
  return {
    type,
    interval_weeks: parseInt(container.querySelector("#sched-interval").value, 10),
    anchor_date: container.querySelector("#sched-anchor").value,
  };
}

export function describeSchedule(schedule) {
  if (schedule.type === "none") {
    return "No due date";
  }
  if (schedule.type === "once") {
    return `Once, ${formatNextDate(schedule.anchor_date)}`;
  }
  if (schedule.type === "monthday") {
    return `${ordinal(schedule.day)} of every month`;
  }
  if (schedule.type === "weekday_ordinal") {
    const label = schedule.week_ordinal === -1 ? "Last" : ordinal(schedule.week_ordinal);
    return `${label} ${WEEKDAYS[schedule.weekday]} of every month`;
  }
  const weekday = schedule.weekday ?? jsDayToMondayFirst(new Date(`${schedule.anchor_date}T00:00:00`).getDay());
  const n = schedule.interval_weeks;
  return n === 1 ? `Every ${WEEKDAYS[weekday]}` : n === 2 ? `Every other ${WEEKDAYS[weekday]}` : `Every ${WEEKDAYS[weekday]}, every ${n} weeks`;
}

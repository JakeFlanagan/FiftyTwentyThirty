async function request(path, options = {}) {
  const resp = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({}));
    throw new Error(body.error || `Request to ${path} failed with ${resp.status}`);
  }
  if (resp.status === 204) return null;
  return resp.json();
}

export function getProfiles() {
  return request("/api/profiles");
}

export function createProfile(name) {
  return request("/api/profiles", { method: "POST", body: JSON.stringify({ name }) });
}

export function deleteProfile(id) {
  return request(`/api/profiles/${id}`, { method: "DELETE" });
}

export function getSettings(profileId) {
  return request(`/api/profiles/${profileId}/settings`);
}

export function updateSchedule(profileId, schedule) {
  return request(`/api/profiles/${profileId}/settings/schedule`, { method: "PUT", body: JSON.stringify({ schedule }) });
}

export function updateBucketPercentages(profileId, pcts) {
  return request(`/api/profiles/${profileId}/settings/percentages`, { method: "PUT", body: JSON.stringify(pcts) });
}

export function updateBucketLabels(profileId, labels) {
  return request(`/api/profiles/${profileId}/settings/labels`, { method: "PUT", body: JSON.stringify(labels) });
}

export function getIncome(profileId) {
  return request(`/api/profiles/${profileId}/income`);
}

export function createIncome(profileId, data) {
  return request(`/api/profiles/${profileId}/income`, { method: "POST", body: JSON.stringify(data) });
}

export function updateIncome(profileId, id, data) {
  return request(`/api/profiles/${profileId}/income/${id}`, { method: "PUT", body: JSON.stringify(data) });
}

export function deleteIncome(profileId, id) {
  return request(`/api/profiles/${profileId}/income/${id}`, { method: "DELETE" });
}

export function setPin(profileId, pin) {
  return request(`/api/profiles/${profileId}/pin`, { method: "POST", body: JSON.stringify({ pin }) });
}

export function clearPin(profileId) {
  return request(`/api/profiles/${profileId}/pin`, { method: "DELETE" });
}

export function verifyPin(profileId, pin) {
  return request(`/api/profiles/${profileId}/pin/verify`, { method: "POST", body: JSON.stringify({ pin }) });
}

export function resetPin(profileId, resetKey) {
  return request(`/api/profiles/${profileId}/pin/reset`, { method: "POST", body: JSON.stringify({ reset_key: resetKey }) });
}

export function getLineItems(profileId) {
  return request(`/api/profiles/${profileId}/line_items`);
}

export function createLineItem(profileId, data) {
  return request(`/api/profiles/${profileId}/line_items`, { method: "POST", body: JSON.stringify(data) });
}

export function updateLineItem(profileId, id, data) {
  return request(`/api/profiles/${profileId}/line_items/${id}`, { method: "PUT", body: JSON.stringify(data) });
}

export function deleteLineItem(profileId, id) {
  return request(`/api/profiles/${profileId}/line_items/${id}`, { method: "DELETE" });
}

export function getPots(profileId) {
  return request(`/api/profiles/${profileId}/pots`);
}

export function createPot(profileId, data) {
  return request(`/api/profiles/${profileId}/pots`, { method: "POST", body: JSON.stringify(data) });
}

export function updatePot(profileId, id, data) {
  return request(`/api/profiles/${profileId}/pots/${id}`, { method: "PUT", body: JSON.stringify(data) });
}

export function deletePot(profileId, id) {
  return request(`/api/profiles/${profileId}/pots/${id}`, { method: "DELETE" });
}

export function getSummary(profileId) {
  return request(`/api/profiles/${profileId}/summary`);
}

export function previewCsv(profileId, text) {
  return request(`/api/profiles/${profileId}/csv/preview`, {
    method: "POST",
    headers: { "Content-Type": "text/csv" },
    body: text,
  });
}

export function commitCsv(profileId, text, mode) {
  return request(`/api/profiles/${profileId}/csv/commit?mode=${mode}`, {
    method: "POST",
    headers: { "Content-Type": "text/csv" },
    body: text,
  });
}

export function exportCsvUrl(profileId) {
  return `/api/profiles/${profileId}/csv/export`;
}

export function templateCsvUrl() {
  return "/api/csv/template";
}

export function exampleCsvUrl() {
  return "/api/csv/example";
}

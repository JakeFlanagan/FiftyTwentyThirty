let onUnauthorized = () => {};

export function setUnauthorizedHandler(handler) {
  onUnauthorized = handler;
}

async function request(path, options = {}) {
  const resp = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    credentials: "same-origin",
    ...options,
  });
  if (resp.status === 401 && !path.startsWith("/api/auth/")) {
    onUnauthorized();
    throw new Error("Signed out");
  }
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({}));
    throw new Error(body.error || `Request to ${path} failed with ${resp.status}`);
  }
  if (resp.status === 204) return null;
  return resp.json();
}

const json = (method, body) => ({ method, body: JSON.stringify(body) });

// Auth
export const authStatus = () => request("/api/auth/status");
export const login = (password) => request("/api/auth/login", json("POST", { password }));
export const setup = (setupKey, password) => request("/api/auth/setup", json("POST", { setup_key: setupKey, password }));
export const logout = () => request("/api/auth/logout", { method: "POST" });
export const changePassword = (current, next) =>
  request("/api/auth/password", json("POST", { current_password: current, new_password: next }));

// People
export const getProfiles = () => request("/api/profiles");
export const createProfile = (name) => request("/api/profiles", json("POST", { name }));
export const renameProfile = (id, name) => request(`/api/profiles/${id}`, json("PUT", { name }));
export const deleteProfile = (id) => request(`/api/profiles/${id}`, { method: "DELETE" });

// Overview
export const getOverview = (days) => request(`/api/overview?days=${days}`);

// Accounts
export const getAccounts = () => request("/api/accounts");
export const createAccount = (profileId, data) => request(`/api/profiles/${profileId}/accounts`, json("POST", data));
export const updateAccount = (id, data) => request(`/api/accounts/${id}`, json("PUT", data));
export const confirmBalance = (id, balance) => request(`/api/accounts/${id}/balance`, json("PUT", { balance }));
export const deleteAccount = (id) => request(`/api/accounts/${id}`, { method: "DELETE" });

// Transfers
export const getTransfers = () => request("/api/transfers");
export const createTransfer = (data) => request("/api/transfers", json("POST", data));
export const updateTransfer = (id, data) => request(`/api/transfers/${id}`, json("PUT", data));
export const deleteTransfer = (id) => request(`/api/transfers/${id}`, { method: "DELETE" });

// Bank connections
export const getProviders = () => request("/api/connections/providers");
export const getBanks = (country = "GB") => request(`/api/connections/enablebanking/banks?country=${country}`);
export const getConnections = () => request("/api/connections");
export const createConnection = (provider, params) => request("/api/connections", json("POST", { provider, params }));
export const renewConnection = (id, params) => request(`/api/connections/${id}/renew`, json("POST", { params }));
export const refreshRemoteAccounts = (id) => request(`/api/connections/${id}/accounts`, { method: "POST" });
export const linkRemote = (id, body) => request(`/api/connections/${id}/link`, json("POST", body));
export const unlinkAccount = (accountId) => request(`/api/accounts/${accountId}/unlink`, { method: "POST" });
export const syncConnection = (id) => request(`/api/connections/${id}/sync`, { method: "POST" });
export const syncAll = () => request("/api/sync", { method: "POST" });
export const deleteConnection = (id) => request(`/api/connections/${id}`, { method: "DELETE" });

// Statements and transactions
export const previewStatement = (accountId, body) => request(`/api/accounts/${accountId}/statement/preview`, json("POST", body));
export const importStatement = (accountId, body) => request(`/api/accounts/${accountId}/statement/import`, json("POST", body));
export const getTransactions = (accountId, limit = 60) => request(`/api/accounts/${accountId}/transactions?limit=${limit}`);
export const dismiss = (key) => request("/api/dismissals", json("POST", { key }));

// Per-person settings
export const getSettings = (pid) => request(`/api/profiles/${pid}/settings`);
export const updateSchedule = (pid, schedule) => request(`/api/profiles/${pid}/settings/schedule`, json("PUT", { schedule }));
export const updateBucketPercentages = (pid, pcts) => request(`/api/profiles/${pid}/settings/percentages`, json("PUT", pcts));
export const updateBucketLabels = (pid, labels) => request(`/api/profiles/${pid}/settings/labels`, json("PUT", labels));

// Income
export const getIncome = (pid) => request(`/api/profiles/${pid}/income`);
export const createIncome = (pid, data) => request(`/api/profiles/${pid}/income`, json("POST", data));
export const updateIncome = (pid, id, data) => request(`/api/profiles/${pid}/income/${id}`, json("PUT", data));
export const deleteIncome = (pid, id) => request(`/api/profiles/${pid}/income/${id}`, { method: "DELETE" });

// Line items
export const getLineItems = (pid) => request(`/api/profiles/${pid}/line_items`);
export const createLineItem = (pid, data) => request(`/api/profiles/${pid}/line_items`, json("POST", data));
export const updateLineItem = (pid, id, data) => request(`/api/profiles/${pid}/line_items/${id}`, json("PUT", data));
export const deleteLineItem = (pid, id) => request(`/api/profiles/${pid}/line_items/${id}`, { method: "DELETE" });

// Pots
export const getPots = (pid) => request(`/api/profiles/${pid}/pots`);
export const createPot = (pid, data) => request(`/api/profiles/${pid}/pots`, json("POST", data));
export const updatePot = (pid, id, data) => request(`/api/profiles/${pid}/pots/${id}`, json("PUT", data));
export const deletePot = (pid, id) => request(`/api/profiles/${pid}/pots/${id}`, { method: "DELETE" });

// Summary
export const getSummary = (pid) => request(`/api/profiles/${pid}/summary`);

// CSV
export function previewCsv(pid, text) {
  return request(`/api/profiles/${pid}/csv/preview`, { method: "POST", headers: { "Content-Type": "text/csv" }, body: text });
}
export function commitCsv(pid, text, mode) {
  return request(`/api/profiles/${pid}/csv/commit?mode=${mode}`, { method: "POST", headers: { "Content-Type": "text/csv" }, body: text });
}
export const exportCsvUrl = (pid) => `/api/profiles/${pid}/csv/export`;
export const templateCsvUrl = () => "/api/csv/template";
export const exampleCsvUrl = () => "/api/csv/example";

// Household budget
export const getHousehold = () => request("/api/household");
export const setShares = (shares) => request("/api/household/shares", json("PUT", { shares }));

// Transactions and forecast
const qs = (params) =>
  Object.entries(params)
    .filter(([, v]) => v !== "" && v != null)
    .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(v)}`)
    .join("&");
export const getTransactionMonths = () => request("/api/transactions/months");
export const searchTransactions = (params) => request(`/api/transactions?${qs(params)}`);
export const getForecast = (months) => request(`/api/forecast?months=${months}`);

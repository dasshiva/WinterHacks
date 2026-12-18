// Talks to the Geyser Roster Lambda (see api/handler.py for the routes).

import { API_URL } from "./config.js";

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

async function request(method, path, body) {
  if (API_URL.startsWith("PASTE-")) {
    throw new ApiError(0, "The app isn't connected yet: put your function URL in web/js/config.js.");
  }
  let res;
  try {
    res = await fetch(API_URL.replace(/\/+$/, "") + path, {
      method,
      headers: body ? { "content-type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, "Can't reach the server. Check your internet connection.");
  }
  let data = null;
  try { data = await res.json(); } catch { /* empty or non-JSON body */ }
  if (!res.ok) {
    throw new ApiError(res.status, (data && data.error) || `Something went wrong (${res.status})`);
  }
  return data;
}

const g = (code) => `/groups/${encodeURIComponent(code)}`;

export const api = {
  createGroup: (fields) => request("POST", "/groups", fields),
  getGroup: (code) => request("GET", g(code)),
  join: (code, name, doneBy) => request("POST", `${g(code)}/members`, { name, doneBy }),
  plan: (code, tempC) => request("POST", `${g(code)}/plan`, { tempC }),
  // date is optional ("YYYY-MM-DD"); without it the server uses today in India.
  roster: (code, date) =>
    request("GET", `${g(code)}/roster${date ? `?date=${encodeURIComponent(date)}` : ""}`),
  // time is optional: normally the server uses "now"; demo mode sends roster times.
  tap: (code, name, action, time) =>
    request("POST", `${g(code)}/roster/tap`, time ? { name, action, time } : { name, action }),
  // No close(): mornings close themselves (see api/handler.py).
};

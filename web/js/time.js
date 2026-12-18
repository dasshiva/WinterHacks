// Time helpers. Everything is in India time (IST), like the backend,
// so the app shows the right thing even if the phone's clock zone differs.

const TZ = "Asia/Kolkata";

function nowParts() {
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: TZ, hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
  }).formatToParts(new Date());
  const get = (type) => Number(parts.find((p) => p.type === type).value);
  return { h: get("hour") % 24, m: get("minute"), s: get("second") };
}

/** Minutes since midnight, IST. */
export function nowMinutes() {
  const { h, m } = nowParts();
  return h * 60 + m;
}

/** Seconds since midnight, IST. */
export function nowSeconds() {
  const { h, m, s } = nowParts();
  return h * 3600 + m * 60 + s;
}

/** "06:24" -> 384 */
export function toMinutes(hhmm) {
  const [h, m] = hhmm.split(":").map(Number);
  return h * 60 + m;
}

const DAY = 24 * 60;

/** 384 -> "06:24". Past midnight wraps: 1500 -> "01:00". */
export function fromMinutes(total) {
  const m = ((Math.round(total) % DAY) + DAY) % DAY;
  return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
}

/** Minutes from one clock time to the next, across midnight if needed. */
export function minutesBetween(from, to) {
  return ((toMinutes(to) - toMinutes(from)) % DAY + DAY) % DAY;
}

/**
 * Whole days from a roster's date to today in India. A morning that runs
 * past midnight has slots past 24:00, so "now" is counted from its date.
 */
export function daysSince(dateStr) {
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: TZ }).format(new Date());
  return Math.round((Date.parse(today) - Date.parse(dateStr)) / 86_400_000);
}

/** 125 -> "2:05" (minutes:seconds) */
export function formatDuration(totalSeconds) {
  const s = Math.abs(Math.floor(totalSeconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/** Tomorrow's date in India as "YYYY-MM-DD" (what the API uses). */
export function tomorrowDate() {
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: TZ }).format(new Date()); // 2026-12-18
  const d = new Date(`${today}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + 1);
  return d.toISOString().slice(0, 10);
}

/** "Friday, 18 Dec" */
export function todayLabel() {
  return new Intl.DateTimeFormat("en-IN", {
    timeZone: TZ, weekday: "long", day: "numeric", month: "short",
  }).format(new Date());
}

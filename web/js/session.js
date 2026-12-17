// Remembers which group you're in and who you are, on this phone only.
// There's no login: the group code + your name is your identity.
//
// For demos, a link can set the identity for that one window instead:
//   index.html?demo&code=GEY-DEMO&as=Rahul
// so several windows of the same browser can each be a different person.
// That never touches what's saved on the device.

const KEY = "geyser-roster-session";

function fromLink() {
  const params = new URLSearchParams(location.search);
  const code = params.get("code");
  const name = params.get("as");
  return code && name ? { code: code.trim().toUpperCase(), name: name.trim(), fromLink: true } : null;
}

export function getSession() {
  const linked = fromLink();
  if (linked) return linked;
  try {
    const s = JSON.parse(localStorage.getItem(KEY));
    return s && s.code && s.name ? s : null;
  } catch {
    return null;
  }
}

export function saveSession(code, name) {
  localStorage.setItem(KEY, JSON.stringify({ code, name }));
}

export function clearSession() {
  localStorage.removeItem(KEY);
  // Drop a demo identity from the address bar too, so "Leave" really leaves.
  if (fromLink()) history.replaceState(null, "", location.pathname);
}

/** True when the link has ?demo: refresh much faster so a live demo feels instant. */
export function isDemo() {
  return new URLSearchParams(location.search).has("demo");
}

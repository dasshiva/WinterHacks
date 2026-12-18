// Installing the app on a phone's home screen (PWA).
//
// Android / desktop Chrome fire "beforeinstallprompt"; we hold on to it so
// Settings can show our own "Install app" button. iPhone has no such event:
// there it's Share -> Add to Home Screen, so we just explain that.

let deferredPrompt = null;
const listeners = new Set();
const notify = () => listeners.forEach((fn) => fn());

// Remembers "installed from this browser", so a normal browser tab stops
// offering to install an app that's already on the home screen.
const INSTALLED_KEY = "geyser-roster-installed";

window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault(); // we'll show our own button instead of the mini-bar
  deferredPrompt = event;
  // The browser only offers this when the app ISN'T installed (e.g. it was
  // uninstalled), so forget any earlier install.
  localStorage.removeItem(INSTALLED_KEY);
  notify();
});

window.addEventListener("appinstalled", () => {
  deferredPrompt = null;
  localStorage.setItem(INSTALLED_KEY, "1");
  notify();
});

export function registerServiceWorker() {
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("sw.js").catch((err) => {
      console.warn("Service worker not registered:", err);
    });
  }
}

/**
 * Installed already? True when running as the installed app (opened from the
 * home screen), or when this browser installed it earlier and hasn't offered
 * to install it again since.
 */
export function isInstalled() {
  const runningAsApp =
    window.matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
  return runningAsApp || (localStorage.getItem(INSTALLED_KEY) === "1" && !deferredPrompt);
}

export function isIOS() {
  return /iphone|ipad|ipod/i.test(navigator.userAgent) ||
    (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
}

/** Firefox on a computer supports the PWA bits but can't install apps. */
export function isDesktopFirefox() {
  const ua = navigator.userAgent;
  return /firefox|fxios/i.test(ua) && !/android|mobile|tablet/i.test(ua);
}

export function canPromptInstall() {
  return deferredPrompt !== null;
}

/** Show the browser's install dialog. Resolves true if the person accepted. */
export async function promptInstall() {
  if (!deferredPrompt) return false;
  const prompt = deferredPrompt;
  deferredPrompt = null;
  prompt.prompt();
  const { outcome } = await prompt.userChoice;
  notify();
  return outcome === "accepted";
}

/** Call fn whenever installing becomes possible or happens. Returns an unsubscribe. */
export function onInstallChange(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

// The visitor's "AI features" switch: whether it's on, remembered per
// browser, and the explainer it shows before the first download.

import { assert } from "./assert.js";

const root = document.querySelector(".site-search");
const toggle = root.querySelector(".site-search-switch input");
const explain = root.querySelector(".site-search-explain");
const [confirmOn, notNow] = explain.querySelectorAll(".site-search-explain-actions button");

const SETTING = "ai-features";

export function enabled() {
  assert(toggle !== null, "the page has no AI features switch to reflect the setting");
  let stored;
  try {
    stored = localStorage.getItem(SETTING);
  } catch {
    return false;
  }
  assert(stored === null || stored === "on", `remember() only ever stores "on", found ${JSON.stringify(stored)}`);
  return stored === "on";
}

// Where storage is blocked the switch still works, just for this page.
export function remember(on) {
  assert(typeof on === "boolean", `the setting is on or off, got ${JSON.stringify(on)}`);
  let stored;
  try {
    if (on) localStorage.setItem(SETTING, "on");
    else localStorage.removeItem(SETTING);
    stored = localStorage.getItem(SETTING);
  } catch (error) {
    console.warn("Couldn't remember the AI features setting:", error);
    return;
  }
  assert(stored === (on ? "on" : null), `storing ${on} left ${JSON.stringify(stored)} behind`);
}

// Turning on downloads about 370 MB, so the switch first explains what it does.
export function showExplainer() {
  assert(confirmOn instanceof HTMLButtonElement, "the explainer has no button to agree to the download");
  explain.hidden = false;
  confirmOn.focus();
  assert(document.activeElement === confirmOn, `showing the explainer should focus its agree button, focus is on ${document.activeElement?.tagName}`);
}

function hideExplainer() {
  assert(explain !== null && toggle !== null, `hiding the explainer needs it and the switch to return focus to, got ${explain} and ${toggle}`);
  if (explain.hidden) return;
  explain.hidden = true;
  toggle.focus();
  assert(document.activeElement === toggle, `hiding the explainer should focus the switch, focus is on ${document.activeElement?.tagName}`);
}

// `turnOn` runs once they agree to the download.
export function onConfirm(turnOn) {
  assert(typeof turnOn === "function", `onConfirm() runs a function once they agree, got ${typeof turnOn}`);
  assert(confirmOn instanceof HTMLButtonElement, "the explainer has no button to agree to the download");
  confirmOn.addEventListener("click", () => {
    explain.hidden = true;
    turnOn();
  });
}

notNow.addEventListener("click", hideExplainer);
explain.addEventListener("keydown", (event) => {
  if (event.key === "Escape") hideExplainer();
});
document.addEventListener("pointerdown", (event) => {
  if (
    !explain.hidden &&
    !explain.contains(event.target) &&
    !toggle.parentElement.contains(event.target)
  ) {
    explain.hidden = true;
  }
});

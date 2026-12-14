// EmbeddingGemma 2's download: the progress bar and status while it comes
// in, whether it's already in the browser cache, and deleting it.

import { assert } from "./assert.js";

const root = document.querySelector(".site-search");
const status = root.querySelector(".site-search-status");
const progress = root.querySelector(".site-search-progress");

// The small config and tokenizer files finish first, so the combined total
// only means something once the model weights (well over this size) start.
const WEIGHTS_STARTED = 50e6;
let downloaded = 0;
let speed = 0;
let lastSample;
let lastText = 0;
// Already downloaded, so progress is just reading the browser cache.
let fromCache = false;

export function showProgress({ loaded, total }) {
  assert(
    Number.isFinite(loaded) && loaded >= 0 && Number.isFinite(total) && total >= 0,
    `download progress counts bytes, got ${loaded} of ${total}`,
  );
  assert(status !== null && progress !== null, `the page has no download status or progress bar, got ${status} and ${progress}`);
  const now = performance.now();
  if (lastSample && now > lastSample.at) {
    const instant = ((loaded - lastSample.loaded) * 1000) / (now - lastSample.at);
    speed = speed ? speed * 0.8 + instant * 0.2 : instant;
  }
  lastSample = { loaded, at: now };

  progress.hidden = false;
  const weighing = total >= WEIGHTS_STARTED;
  if (weighing) downloaded = Math.max(downloaded, loaded / total);
  progress.firstElementChild.style.transform = `scaleX(${downloaded})`;

  if (loaded >= total && weighing) {
    status.textContent = "Starting EmbeddingGemma 2…";
    return;
  }
  if (fromCache) {
    status.textContent = "Loading EmbeddingGemma 2 from this device…";
    return;
  }
  // Text changes twice a second at most, so the numbers are readable.
  if (now - lastText < 500) return;
  lastText = now;
  status.textContent = downloadText(loaded, total, weighing);
}

// How much has arrived, how fast, and how long is left.
function downloadText(loaded, total, weighing) {
  assert(typeof weighing === "boolean", `weighing says whether the total is known, got ${weighing}`);
  const mb = (bytes) => {
    assert(Number.isFinite(bytes) && bytes >= 0, `a download size is a count of bytes, got ${bytes}`);
    const shown = (bytes / 1e6).toFixed(0);
    assert(/^\d+$/.test(shown), `${bytes} bytes should show as whole megabytes, not ${shown}`);
    return shown;
  };
  const parts = [`Downloading EmbeddingGemma 2: ${mb(loaded)}${weighing ? ` of ${mb(total)}` : ""} MB`];
  if (speed > 0) parts.push(`${(speed / 1e6).toFixed(1)} MB/s`);
  if (speed > 0 && weighing) {
    const seconds = Math.ceil((total - loaded) / speed);
    parts.push(seconds < 60 ? `${seconds} s left` : `${Math.ceil(seconds / 60)} min left`);
  }
  const text = parts.join(" · ");
  assert(text.startsWith("Downloading EmbeddingGemma 2: "), `the download status should say what is downloading: ${text}`);
  return text;
}

export function resetProgress() {
  assert(progress !== null, `the page has no download progress bar to reset, got ${progress}`);
  assert(status !== null, `the page has no download status to reset, got ${status}`);
  downloaded = 0;
  speed = 0;
  lastSample = undefined;
  lastText = 0;
}

export function hideProgress() {
  assert(progress !== null, `the page has no download progress bar to hide, got ${progress}`);
  progress.hidden = true;
  assert(progress.hidden === true, "the download progress bar is still showing after hiding it");
}

// Note whether this load reads the model from the browser cache.
export async function checkCache() {
  assert(lastSample === undefined, `checkCache() runs before progress arrives, but ${lastSample?.loaded} bytes are already in`);
  const cached = await isDownloaded();
  assert(typeof cached === "boolean", `isDownloaded() answers yes or no, got ${cached}`);
  fromCache = cached;
}

const CACHES = ["transformers-cache", "experimental_transformers-hash-cache"];

export async function isDownloaded() {
  assert(CACHES.length > 0, `the model's cache names are missing, got ${CACHES}`);
  let has;
  try {
    has = await caches.has(CACHES[0]);
  } catch {
    return false;
  }
  assert(typeof has === "boolean", `caches.has() answers yes or no, got ${has}`);
  return has;
}

// True once the model's files are gone from the browser cache.
export async function deleteDownload() {
  assert(CACHES.length > 0, `the model's cache names are missing, got ${CACHES}`);
  try {
    for (const name of CACHES) await caches.delete(name);
  } catch {
    return false;
  }
  const left = [];
  for (const name of CACHES) if (await caches.has(name)) left.splice(left.length, 0, name);
  assert(left.length === 0, `deleting the model left these caches behind: ${left}`);
  return true;
}

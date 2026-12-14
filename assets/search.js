// Live, in-browser semantic search over posts and video audio (spike).
//
// Typing finds keyword (BM25) matches straight away. Once the visitor turns
// on AI features with the switch beside the box, EmbeddingGemma 2 runs on
// their device and matches by meaning, from typed text or live from the
// microphone, falling back to keywords when nothing is close. From then on,
// focusing the box starts the model from the browser cache.
//
// Ranking lives in search-rank.js, the results list in search-results.js,
// the model download in search-download.js and the microphone in
// search-voice.js. This file holds the search's state and wires it up.

import { assert } from "./assert.js";
import {
  checkCache,
  deleteDownload,
  hideProgress,
  isDownloaded,
  resetProgress,
  showProgress,
} from "./search-download.js";
import {
  arrange,
  bm25,
  decodeIndex,
  keywordRank,
  LIMIT,
  namedVideo,
  rank,
  tokens,
  videoOf,
} from "./search-rank.js";
import { embed, isLatest, running, settle, startModel, stopModel, transcribe } from "./search-model.js";
import { wireKeys } from "./search-keys.js";
import { render } from "./search-results.js";
import { enabled, onConfirm, remember, showExplainer } from "./search-setting.js";
import { addChunk, canListen, capture, due, joined, microphone, showWave } from "./search-voice.js";

const root = document.querySelector(".site-search");
const input = root.querySelector("input");
const mic = root.querySelector(".site-search-mic");
const panel = root.querySelector(".site-search-panel");
const about = root.querySelector(".site-search-about");
const toggle = root.querySelector(".site-search-switch input");
const remove = root.querySelector(".site-search-remove");
const [deleteModel, keepModel] = remove.querySelectorAll("button");
const status = root.querySelector(".site-search-status");
const results = root.querySelector(".site-search-results");

const DEBOUNCE_MS = 120;

let index;
let indexing;
let keywords;
let ready = false;
// Set when the model can't run here at all; search stays on keywords.
let failed = false;
let timer;

// Voice search only appears once AI features are on.
function showSetting() {
  assert(toggle !== null && about !== null && mic !== null, `the search box is missing its switch, explainer or mic: ${toggle}, ${about}, ${mic}`);
  const on = enabled();
  toggle.checked = on;
  about.hidden = on;
  mic.hidden = !on || failed || !canListen;
  assert(mic.hidden || (on && !failed && canListen), `the mic shows although on=${on}, failed=${failed}, canListen=${canListen}`);
}

// The index holds the text for keyword search as well as the vectors, so it
// loads as soon as someone opens search, before they opt in to the model.
function loadIndex() {
  assert(typeof root.dataset.index === "string" && root.dataset.index.length > 0, `the search box names no index to load, got ${root.dataset.index}`);
  indexing ??= fetch(root.dataset.index)
    .then((response) => response.json())
    .then((raw) => {
      index = decodeIndex(raw);
      keywords = bm25(index);
    });
  assert(indexing instanceof Promise, `loadIndex() hands back the load in progress, got ${typeof indexing}`);
  return indexing;
}

function background(task) {
  assert(task instanceof Promise, `background() reports failures of a running task, got ${typeof task}`);
  assert(status !== null, `failures show in the search status, which is missing: ${status}`);
  task.catch((error) => {
    console.error("Search failed:", error);
    status.textContent = "Search hit a problem. Try again?";
  });
}

// Without the model, typing still finds keyword matches; voice needs it.
function fail(message) {
  assert(typeof message === "string", `the worker reports failures as text, got ${typeof message}`);
  console.warn("Search model unavailable:", message);
  failed = true;
  ready = false;
  hideProgress();
  stopListening();
  voice = undefined;
  showSetting();
  settle();
  assert(failed && !ready, `after failing, search should be on keywords, got failed=${failed} ready=${ready}`);
  status.textContent =
    "EmbeddingGemma 2 couldn't start on this device, so search matches keywords.";
  if (input.value.trim()) background(search());
}

async function fromWorker({ data }) {
  assert(typeof data?.type === "string", `worker messages carry a type, got ${JSON.stringify(data)}`);
  assert(running(), `a ${data.type} message arrived from a worker that was stopped`);
  if (data.type === "progress") {
    showProgress(data);
  } else if (data.type === "fallback") {
    resetProgress();
    status.textContent =
      "Your GPU couldn't run EmbeddingGemma 2, so switching to its slower CPU version…";
  } else if (data.type === "ready") {
    await loadIndex();
    ready = true;
    hideProgress();
    status.textContent = "";
    // Anything said while the model loaded is searched now.
    if (voice) {
      if (!voice.stopped) status.textContent = "Listening…";
      background(hear(voice));
    } else {
      background(search());
    }
  } else if (data.type === "failed") {
    fail(data.message);
  }
}

function start() {
  assert(typeof root.dataset.worker === "string" && root.dataset.worker.length > 0, `the search box names no worker script, got ${root.dataset.worker}`);
  if (running() || failed) return;
  status.textContent = "Starting EmbeddingGemma 2…";
  checkCache();
  // The worker script or the library it imports couldn't load.
  startModel(root.dataset.worker, fromWorker, fail);
  assert(running(), "start() should leave the model worker running");
}

function keywordSearch(query) {
  assert(typeof query === "string" && query.length > 0, `keyword search needs words to match, got ${JSON.stringify(query)}`);
  assert(index !== undefined && keywords !== undefined, `keyword search needs the index loaded first, got ${typeof index} and ${typeof keywords}`);
  const hits = arrange(keywordRank(keywords, query));
  render(index, hits, tokens(query));
  if (failed) {
    status.textContent = "Search by meaning isn't available on this device, so these are keyword matches.";
  } else if (!running()) {
    status.textContent = hits.length ? "" : "No keyword matches.";
  }
}

async function search() {
  assert(input !== null && results !== null, `the search box is missing its input or results: ${input}, ${results}`);
  const query = input.value.trim();
  if (voice && !voice.stopped) return;
  if (!query) {
    results.replaceChildren();
    if (ready) status.textContent = "";
    return;
  }
  await loadIndex();
  assert(index !== undefined && keywords !== undefined, `loadIndex() resolves once the index is decoded and keyword ranked, got ${typeof index} and ${typeof keywords}`);
  // Keywords until the model is ready; the status keeps showing its progress.
  if (!ready) return keywordSearch(query);
  const started = performance.now();
  const { id, vector } = await embed({ query });
  if (!isLatest(id)) return; // A newer keystroke has already been sent.
  if (!vector) return keywordSearch(query); // The model failed or was turned off.
  const meaning = rank(index, vector);
  const words = keywordRank(keywords, query);
  const fallback = !meaning.length;
  const hits = fallback
    ? arrange(words.filter((hit) => hit.matched >= 0.5))
    : arrange(meaning, words);
  render(index, hits, tokens(query));
  const took = Math.round(performance.now() - started);
  status.textContent = !hits.length
    ? "Nothing matched. Try different words."
    : fallback
      ? "Nothing close in meaning, so these are keyword matches."
      : `${hits.length} results from ${index.items.length.toLocaleString()} passages in ${took} ms`;
}

// --- Live voice search -----------------------------------------------------

// The latest voice search, still listening until `stopped`.
let voice;

// Embeds what has been said so far, then again for anything said while that
// ran, until nothing new is due or a newer voice search takes over.
async function hear(session) {
  assert(Array.isArray(session?.chunks), `hear() embeds a voice session, got ${session}`);
  while (session === voice && ready && !failed && due(session)) {
    assert(index !== undefined, "the model only becomes ready after the index has loaded");
    await hearOnce(session);
  }
}

async function hearOnce(session) {
  assert(due(session), `hearOnce() runs only when speech is due, received ${session.received} embedded ${session.embedded}`);
  assert(!session.busy, "only one embedding of a voice session runs at a time");
  session.busy = true;
  session.embedded = session.received;
  // Once listening has stopped, this is the whole question.
  const final = session.stopped;
  if (final) session.transcribing = true;
  const audio = joined(session);
  const { id, vector } = await embed({ audio }, [audio.buffer]);
  session.busy = false;
  if (!vector) return;
  if (isLatest(id)) {
    session.smoothed ??= new Float32Array(index.items.length).fill(NaN);
    const hits = arrange(rank(index, vector, { spoken: true, smoothed: session.smoothed }));
    render(index, hits);
    // The status is announced to screen readers, so it only changes once
    // listening ends, not on every update.
    if (final) {
      status.textContent = "Closest to what you said.";
      // `audio` went to the worker, but a stopped session takes no more
      // samples, so it still holds exactly what was just embedded.
      await nameFromVoice(session, joined(session), hits);
    }
  }
  session.transcribing = false;
}

async function listen() {
  assert(canListen, "the mic only shows where voice search can record");
  let stream;
  try {
    stream = await microphone();
  } catch {
    open();
    status.textContent = "Voice search needs microphone access.";
    return;
  }
  let recorder;
  try {
    recorder = await capture(stream);
  } catch (error) {
    console.warn("Voice search couldn't record:", error);
    open();
    status.textContent = "Voice search doesn't work in this browser, but typing does.";
    return;
  }

  const session = {
    stream,
    context: recorder.context,
    chunks: [],
    length: 0,
    received: 0,
    embedded: 0,
  };
  voice = session;
  assert(voice.received === 0 && voice.chunks.length === 0, `a new voice search starts empty, got ${voice.received} samples`);
  showWave(session, () => ({ voice, ready }));
  const { port } = recorder.node;
  port.addEventListener("message", ({ data }) => {
    if (session.stopped) return;
    const samples = recorder.resample(data);
    if (!samples.length) return;
    if (addChunk(session, samples)) stopListening();
    else background(hear(session));
  });
  // Unlike setting onmessage, a listener doesn't start the port by itself.
  port.start();

  input.value = "";
  results.replaceChildren();
  open();
  mic.setAttribute("aria-pressed", "true");
  mic.setAttribute("aria-label", "Stop voice search");
  if (ready) status.textContent = "Listening… ask about anything I've written or said.";
}

// A named video goes to the top, playing from the start.
async function nameFromVoice(session, audio, hits) {
  assert(audio instanceof Float32Array && audio.length > 0, `naming a video needs what was said, got ${audio?.length} samples`);
  assert(Array.isArray(hits) && hits.length <= LIMIT, `naming a video reorders at most ${LIMIT} results, got ${hits?.length}`);
  const text = (await transcribe(audio)).trim();
  if (session !== voice || !text) return;
  // Show what was heard; typing from here searches as usual.
  input.value = text;
  const at = namedVideo(index, text);
  if (at === null) {
    status.textContent = `Closest to “${text}”.`;
    return;
  }
  const item = index.items[at];
  const whole = {
    ...item,
    video: videoOf(item).video,
    start: 0,
    at,
    section: "Full video",
    score: Infinity,
  };
  const others = hits.filter(
    (hit) => !(hit.kind === "episode" && hit.start === 0 && hit.video === whole.video),
  );
  render(
    index,
    [
      whole,
      ...others.filter((hit) => hit.kind === "episode"),
      ...others.filter((hit) => hit.kind === "post"),
    ].slice(0, LIMIT),
  );
  status.textContent = `Heard “${text}”, so the top result plays from the start.`;
}

function stopListening() {
  assert(mic !== null, `stopping voice search resets the mic button, which is missing: ${mic}`);
  const session = voice;
  if (!session || session.stopped) return;
  session.stopped = true;
  session.stream.getTracks().forEach((track) => track.stop());
  assert(
    session.stream.getTracks().every((track) => track.readyState === "ended"),
    `the microphone is still live after stopping: ${session.stream.getTracks().map((track) => track.readyState)}`,
  );
  session.context.close();
  mic.setAttribute("aria-pressed", "false");
  mic.setAttribute("aria-label", "Search by voice");
  if (!session.speaking) {
    voice = undefined;
    status.textContent = "Didn't hear anything. Try again?";
    return;
  }
  // One last pass over everything said. If an embedding is running, it
  // catches up when it returns; if the model is loading, it runs when ready.
  background(hear(session));
}

// --- Wiring ----------------------------------------------------------------

function open() {
  assert(panel !== null && input !== null, `the search box is missing its panel or input: ${panel}, ${input}`);
  panel.hidden = false;
  input.setAttribute("aria-expanded", "true");
  showSetting();
  loadIndex();
  if (enabled()) start();
  assert(!panel.hidden, "open() should leave the search panel showing");
}

function close() {
  assert(panel !== null && input !== null, `the search box is missing its panel or input: ${panel}, ${input}`);
  stopListening();
  panel.hidden = true;
  input.setAttribute("aria-expanded", "false");
  assert(voice === undefined || voice.stopped, "closing search should stop any voice search");
}

// Turning AI features on opens search, so the download progress shows.
function turnOn() {
  assert(remove !== null && input !== null, `the search box is missing its delete prompt or input: ${remove}, ${input}`);
  remove.hidden = true;
  remember(true);
  open();
  input.focus();
  assert(!panel.hidden, "turnOn() opens search so the download progress shows");
  background(search());
}

// Stop using EmbeddingGemma 2, back to keywords only. Its files stay in the
// browser cache unless the visitor chooses to delete them.
async function turnOff() {
  assert(remove !== null && toggle !== null, `the search box is missing its delete prompt or switch: ${remove}, ${toggle}`);
  remember(false);
  showSetting();
  stopListening();
  voice = undefined;
  if (running()) stopModel();
  ready = false;
  failed = false;
  showSetting();
  assert(!running() && !ready, `turning off left the model running or ready=${ready}`);
  hideProgress();
  resetProgress();
  open();
  background(search());
  if (await isDownloaded()) {
    status.textContent = "AI features are off. Delete EmbeddingGemma 2 from this device too?";
    remove.hidden = false;
  } else {
    status.textContent = "AI features are off.";
  }
}

deleteModel.addEventListener("click", async () => {
  remove.hidden = true;
  status.textContent = (await deleteDownload())
    ? "EmbeddingGemma 2 is deleted from this device."
    : "Couldn't delete EmbeddingGemma 2. Clearing this site's data in your browser will.";
});
keepModel.addEventListener("click", () => {
  remove.hidden = true;
  status.textContent = "Kept. Turning AI features back on won't download it again.";
});

input.addEventListener("focus", open);
input.addEventListener("input", () => {
  stopListening();
  voice = undefined;
  open();
  clearTimeout(timer);
  timer = setTimeout(search, DEBOUNCE_MS);
});
wireKeys(input, results, close);
document.addEventListener("pointerdown", (event) => {
  if (!root.contains(event.target)) close();
});

showSetting();

// Each page load starts EmbeddingGemma 2 afresh (pages don't share memory),
// so with AI features on, start it as soon as the page is idle rather than
// waiting for the search box.
if (enabled()) {
  (window.requestIdleCallback ?? setTimeout)(() => {
    loadIndex();
    start();
  });
}

mic.addEventListener("click", () => {
  if (voice && !voice.stopped) return stopListening();
  background(listen());
});

toggle.addEventListener("change", async () => {
  if (!toggle.checked) return turnOff();
  remove.hidden = true;
  if (await isDownloaded()) return turnOn();
  toggle.checked = false;
  close();
  showExplainer();
});
onConfirm(turnOn);

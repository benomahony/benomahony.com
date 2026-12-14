// The page's side of the model worker: starting and stopping it, and the
// embeddings and transcripts it has been asked for and not yet returned.

import { assert } from "./assert.js";

let worker;
let latest = 0;
let transcribed = 0;
const pending = new Map();
const transcripts = new Map();

export function running() {
  assert(worker === undefined || worker instanceof Worker, `the model worker is a Worker or nothing, got ${worker}`);
  assert(worker !== undefined || (pending.size === 0 && transcripts.size === 0), `${pending.size} embeddings wait on a stopped worker`);
  return worker !== undefined;
}

// `onMessage` gets everything but returned embeddings and transcripts, and
// `onError` the message when the worker script itself can't load.
export function startModel(url, onMessage, onError) {
  assert(worker === undefined, "the model worker is already running");
  assert(typeof onMessage === "function" && typeof onError === "function", `startModel() needs two handlers, got ${typeof onMessage} and ${typeof onError}`);
  worker = new Worker(url, { type: "module" });
  worker.addEventListener("error", (event) => {
    event.preventDefault();
    onError(event.message);
  });
  worker.addEventListener("message", (event) => {
    const { data } = event;
    if (data.type === "embedding") {
      pending.get(data.id)?.(data.vector);
      pending.delete(data.id);
    } else if (data.type === "transcript") {
      transcripts.get(data.id)?.(data.text);
      transcripts.delete(data.id);
    } else {
      onMessage(event);
    }
  });
  worker.postMessage({ type: "load" });
}

// Ends the worker; anything still waiting resolves empty.
export function stopModel() {
  assert(worker !== undefined, "stopModel() ends a running worker");
  worker.terminate();
  worker = undefined;
  settle();
  assert(!running(), "the model worker is still running after stopping it");
}

// Everything still waiting resolves empty, as when the model fails.
export function settle() {
  assert(
    pending.size <= latest && transcripts.size <= transcribed,
    `${pending.size} embeddings and ${transcripts.size} transcripts wait, more than the ${latest} and ${transcribed} asked for`,
  );
  for (const resolve of pending.values()) resolve(null);
  pending.clear();
  for (const resolve of transcripts.values()) resolve("");
  transcripts.clear();
  assert(pending.size === 0 && transcripts.size === 0, `${pending.size} embeddings and ${transcripts.size} transcripts are still waiting`);
}

// True for the most recent embedding asked for; older ones are out of date.
export function isLatest(id) {
  assert(Number.isInteger(id) && id > 0, `embedding ids count up from 1, got ${id}`);
  assert(id <= latest, `embedding ${id} was never asked for, the latest is ${latest}`);
  return id === latest;
}

// What Whisper heard, or "" if it couldn't run.
export function transcribe(audio) {
  assert(audio instanceof Float32Array && audio.length > 0, `Whisper hears samples, got ${audio?.length} of them`);
  assert(worker !== undefined, "transcribing needs the worker that runs Whisper");
  const id = ++transcribed;
  return new Promise((resolve) => {
    transcripts.set(id, resolve);
    worker.postMessage({ type: "transcribe", id, audio }, [audio.buffer]);
  });
}

// Resolves with a null vector if the model fails.
export function embed(message, transfer = []) {
  assert(worker !== undefined, "embedding needs the model worker running");
  assert(
    (message.audio instanceof Float32Array) !== (typeof message.query === "string"),
    `a query is either audio or text, got audio ${typeof message.audio} and query ${typeof message.query}`,
  );
  const id = ++latest;
  return new Promise((resolve) => {
    pending.set(id, (vector) => resolve({ id, vector }));
    worker.postMessage({ type: "query", id, ...message }, transfer);
  });
}

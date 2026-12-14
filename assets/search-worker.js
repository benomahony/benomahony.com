// Embeds typed and spoken search queries with EmbeddingGemma 2, and
// transcribes spoken ones with Whisper so they can name a video, off the main
// thread.

import {
  AutoConfig,
  AutoModel,
  AutoProcessor,
  env,
  pipeline,
} from "https://cdn.jsdelivr.net/npm/@huggingface/transformers@4.3.1/dist/transformers.min.js";

import { AssertionError, assert } from "./assert.js";

const MODEL = "onnx-community/embeddinggemma-2-ONNX";
// Tiny is as good as base at spotting spoken video names (eval.py names), and
// runs on the CPU so EmbeddingGemma keeps the GPU.
const WHISPER = "onnx-community/whisper-tiny";
env.allowLocalModels = false;

let device;
let processor;
let model;
let transcriber;
let lastProgress = 0;

// Progress summed across the model files, at most ten updates a second.
const files = new Map();
function progress_callback(event) {
  assert(typeof event?.status === "string", `a loading event has a status, got ${JSON.stringify(event)}`);
  if (event.status !== "progress") return;
  assert(typeof event.file === "string", `a progress event names its file, got ${event.file}`);
  files.set(event.file, event);
  if (performance.now() - lastProgress < 100 && event.loaded < event.total) return;
  lastProgress = performance.now();
  let loaded = 0;
  let total = 0;
  for (const file of files.values()) {
    loaded += file.loaded;
    total += file.total;
  }
  self.postMessage({ type: "progress", loaded, total });
}

async function embed(inputs) {
  assert(model !== undefined, `embedding needs the model loaded first, device is ${device}`);
  const { sentence_embedding } = await model(await inputs);
  assert(sentence_embedding.data.length > 0, `the model returned an empty embedding on ${device}`);
  return sentence_embedding.data;
}

async function loadOn(target) {
  assert(target === "webgpu" || target === "wasm", `the model runs on webgpu or wasm, not ${target}`);
  device = target;
  files.clear();
  // Text and audio queries; leave out the image encoder.
  const config = await AutoConfig.from_pretrained(MODEL);
  delete config.vision_config;
  // fp16 weights need WebGPU; the CPU fallback uses plain 4-bit.
  const dtype = device === "webgpu" ? "q4f16" : "q4";
  processor ??= await AutoProcessor.from_pretrained(MODEL);
  await model?.dispose();
  model = await AutoModel.from_pretrained(MODEL, {
    config,
    device,
    dtype: { model: dtype, audio_encoder: dtype },
    progress_callback,
  });
  // Warm up both paths so the first real search is fast, and so a GPU that
  // can't run the model fails here rather than on the first search.
  await embed(processor(["task: search result | query: warm up"]));
  await embed(processor(null, null, [new Float32Array(16000)]));
  assert(model !== undefined && processor !== undefined, `loading on ${target} finished without a model and processor`);
}

// WebGPU can be missing, refuse the model, run out of memory or lose its
// device. Each time, carry on with the slower CPU build.
async function onCpu(error) {
  // A failed assertion is a bug in this code, not a GPU that can't cope.
  if (error instanceof AssertionError) throw error;
  assert(device === "webgpu" || device === "wasm", `a load failed before choosing a device, device is ${device}`);
  if (device !== "webgpu") throw error;
  console.warn("Search model failed on WebGPU, switching to the CPU:", error);
  self.postMessage({ type: "fallback" });
  await loadOn("wasm");
  assert(device === "wasm", `falling back to the CPU left the model on ${device}`);
}

// Without Whisper, voice search still works; it just can't hear names.
async function loadWhisper() {
  assert(transcriber === undefined, "Whisper loads once per worker");
  try {
    transcriber = await pipeline("automatic-speech-recognition", WHISPER, {
      device: "wasm",
      dtype: { encoder_model: "q8", decoder_model_merged: "q8" },
      progress_callback,
    });
    await transcriber(new Float32Array(16000), { language: "english" });
  } catch (error) {
    console.warn("Whisper unavailable, so spoken video names won't be recognised:", error);
  }
  assert(
    transcriber === undefined || typeof transcriber === "function",
    `Whisper's pipeline should be callable, got ${typeof transcriber}`,
  );
}

async function load() {
  assert(model === undefined, `each worker loads the model once, but it is already on ${device}`);
  const whisper = loadWhisper();
  try {
    // requestAdapter's own failure means no GPU, not a failed load.
    const gpu = await navigator.gpu?.requestAdapter().catch(() => null);
    await loadOn(gpu ? "webgpu" : "wasm");
  } catch (error) {
    await onCpu(error);
  }
  await whisper;
  assert(device === "webgpu" || device === "wasm", `the model is ready on an unknown device ${device}`);
  self.postMessage({ type: "ready", device });
}

async function transcribe(audio) {
  assert(audio instanceof Float32Array && audio.length > 0, `Whisper hears 16 kHz samples, got ${audio?.length}`);
  if (!transcriber) return "";
  let text;
  try {
    ({ text } = await transcriber(audio, { language: "english" }));
  } catch (error) {
    console.warn("Whisper failed:", error);
    return "";
  }
  assert(typeof text === "string", `Whisper should return text, got ${typeof text}`);
  return text;
}

async function query(data) {
  assert(
    (data.audio instanceof Float32Array) !== (typeof data.query === "string"),
    `a query is either audio or text, got audio ${typeof data.audio} and query ${typeof data.query}`,
  );
  assert(model !== undefined, `a query arrived before the model loaded, device is ${device}`);
  const inputs = () => {
    assert(processor !== undefined, `the processor must load with the model, device is ${device}`);
    assert(data.audio === undefined || data.audio.length > 0, `spoken queries need samples, got ${data.audio?.length}`);
    return data.audio
      ? processor(null, null, [data.audio])
      : processor([`task: search result | query: ${data.query}`]);
  };
  try {
    return await embed(inputs());
  } catch (error) {
    await onCpu(error);
    return await embed(inputs());
  }
}

self.addEventListener("message", async ({ data }) => {
  if (data.type === "load") {
    try {
      await load();
    } catch (error) {
      self.postMessage({ type: "failed", message: String(error?.message ?? error) });
    }
    return;
  }
  if (data.type === "transcribe") {
    self.postMessage({ type: "transcript", id: data.id, text: await transcribe(data.audio) });
    return;
  }
  try {
    self.postMessage({ type: "embedding", id: data.id, vector: await query(data) });
  } catch (error) {
    // Report the failure first, so the page has switched to keywords by the
    // time this query comes back empty.
    self.postMessage({ type: "failed", message: String(error?.message ?? error) });
    self.postMessage({ type: "embedding", id: data.id, vector: null });
  }
});

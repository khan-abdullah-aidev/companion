import { Orb } from "./orb.js";

const $ = (id) => document.getElementById(id);
const orb = new Orb($("orb"));
let ws, ctx, micOn = true, camOn = true, state = "idle", ttsMode = "kokoro";
let currentSource = null;

// ---------- connection ----------
function connect() {
  ws = new WebSocket(`ws://${location.host}/ws`);
  ws.onopen = () => status("");
  ws.onclose = () => { status("reconnecting…"); setTimeout(connect, 1500); };
  ws.onmessage = (e) => handle(JSON.parse(e.data));
}
const send = (m) => ws?.readyState === 1 && ws.send(JSON.stringify(m));
const status = (t) => ($("status").textContent = t);

function setState(s) { state = s; orb.state = s; if (s !== "speaking" && s !== "listening") orb.setLevel(0); }

function caption(heard, said) {
  if (heard !== undefined) { $("heard").textContent = heard; $("heard").classList.remove("fade"); }
  if (said !== undefined) { $("said").textContent = said; $("said").classList.remove("fade"); }
  clearTimeout(caption.t);
  caption.t = setTimeout(() => { $("heard").classList.add("fade"); $("said").classList.add("fade"); }, 9000);
}

async function handle(m) {
  if (m.type === "info") { ttsMode = m.tts; document.title = m.name; $("wake-name").textContent = m.name; }
  else if (m.type === "state") setState(m.value);
  else if (m.type === "heard") caption(m.text, "");
  else if (m.type === "reply") {
    orb.setMood(m.mood); caption(undefined, m.text);
    m.audio ? await playWav(m.audio) : await speakBrowser(m.text);
  }
}

// ---------- voice output ----------
async function playWav(b64) {
  const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
  const buf = await ctx.decodeAudioData(bytes.buffer);
  const src = ctx.createBufferSource(), an = ctx.createAnalyser();
  an.fftSize = 512; src.buffer = buf; src.connect(an); an.connect(ctx.destination);
  const data = new Float32Array(an.fftSize);
  currentSource = src; setState("speaking"); src.start();
  const tick = () => {
    if (currentSource !== src) return;
    an.getFloatTimeDomainData(data);
    orb.setLevel(Math.sqrt(data.reduce((a, v) => a + v * v, 0) / data.length) * 6);
    requestAnimationFrame(tick);
  };
  tick();
  await new Promise((r) => (src.onended = r));
  if (currentSource === src) { currentSource = null; setState("idle"); }
}

function speakBrowser(text) {
  return new Promise((resolve) => {
    const u = new SpeechSynthesisUtterance(text);
    const v = speechSynthesis.getVoices().find((v) => /natural|neural|online/i.test(v.name) && v.lang.startsWith("en"));
    if (v) u.voice = v;
    u.onboundary = () => { orb.setLevel(0.7); setTimeout(() => orb.setLevel(0.25), 120); };
    u.onend = u.onerror = () => { currentSource = null; setState("idle"); resolve(); };
    currentSource = "browser"; setState("speaking"); speechSynthesis.speak(u);
  });
}

function stopSpeaking() {
  if (currentSource === "browser") speechSynthesis.cancel();
  else if (currentSource) currentSource.stop();
  currentSource = null; setState("idle");
}

// ---------- microphone + voice activity detection ----------
const WORKLET = `class Tap extends AudioWorkletProcessor {
  process(inputs) { const ch = inputs[0][0]; if (ch) this.port.postMessage(ch.slice(0)); return true; } }
registerProcessor("tap", Tap);`;

async function startMic() {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });
  await ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([WORKLET], { type: "text/javascript" })));
  const node = new AudioWorkletNode(ctx, "tap");
  ctx.createMediaStreamSource(stream).connect(node);

  const ratio = ctx.sampleRate / 16000, FRAME = 320; // 20 ms at 16 kHz
  let pending = new Float32Array(0), carry = 0;
  let noise = 0.005, voiced = 0, silent = 0, speaking = false, loud = 0;
  let pre = [], utter = [];

  node.port.onmessage = ({ data }) => {
    // resample to 16 kHz (linear interpolation)
    const out = []; let p = carry;
    for (; p < data.length; p += ratio) {
      const i = p | 0, nxt = i + 1 < data.length ? data[i + 1] : data[i];
      out.push(data[i] + (nxt - data[i]) * (p - i));
    }
    carry = p - data.length;
    const merged = new Float32Array(pending.length + out.length);
    merged.set(pending); merged.set(out, pending.length);
    let off = 0;
    for (; off + FRAME <= merged.length; off += FRAME) onFrame(merged.subarray(off, off + FRAME));
    pending = merged.slice(off);
  };

  function onFrame(f) {
    if (!micOn) return;
    const rms = Math.sqrt(f.reduce((a, v) => a + v * v, 0) / f.length);
    const thresh = Math.max(noise * 3, 0.012);

    // Barge-in: you can interrupt it by speaking clearly over it.
    if (state === "speaking") {
      loud = rms > thresh * 2.5 ? loud + 1 : 0;
      if (loud > 12) { stopSpeaking(); loud = 0; }
      else return;
    }
    if (state === "thinking") return;

    if (!speaking) noise += (rms - noise) * (rms < noise ? 0.05 : 0.005);
    if (rms > thresh) { voiced++; silent = 0; } else { silent++; voiced = speaking ? voiced : 0; }

    if (!speaking) {
      pre.push(f.slice()); if (pre.length > 15) pre.shift(); // 300 ms pre-roll
      if (voiced >= 3) { speaking = true; utter = [...pre]; setState("listening"); }
    } else {
      utter.push(f.slice()); orb.setLevel(rms * 12);
      if (silent > 40 || utter.length > 1500) { // 0.8 s of silence or 30 s max
        speaking = false; voiced = 0; pre = [];
        if (utter.length > 25) sendUtterance(utter); else setState("idle");
        utter = [];
      }
    }
  }
}

function sendUtterance(frames) {
  const pcm = new Int16Array(frames.length * 320);
  frames.forEach((f, j) => f.forEach((v, i) => (pcm[j * 320 + i] = Math.max(-1, Math.min(1, v)) * 32767)));
  let bin = ""; const u8 = new Uint8Array(pcm.buffer);
  for (let i = 0; i < u8.length; i += 0x8000) bin += String.fromCharCode(...u8.subarray(i, i + 0x8000));
  setState("thinking"); send({ type: "utterance", audio: btoa(bin) });
}

// ---------- camera: facial expression, all on-device ----------
async function startCamera() {
  const MP = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14";
  const { FaceLandmarker, FilesetResolver } = await import(`${MP}/vision_bundle.mjs`);
  const fileset = await FilesetResolver.forVisionTasks(`${MP}/wasm`);
  const lm = await FaceLandmarker.createFromOptions(fileset, {
    baseOptions: {
      modelAssetPath: "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task",
      delegate: "GPU",
    },
    outputFaceBlendshapes: true, runningMode: "VIDEO", numFaces: 1,
  });
  const video = $("cam");
  video.srcObject = await navigator.mediaDevices.getUserMedia({ video: { width: 320, height: 240 } });
  await video.play();

  const hist = []; // last ~4 s of readings, smoothed so one blink doesn't count
  setInterval(() => {
    if (!camOn) return;
    const r = lm.detectForVideo(video, performance.now());
    const bs = r.faceBlendshapes?.[0]?.categories;
    if (!bs) { hist.push(null); } else {
      const g = Object.fromEntries(bs.map((c) => [c.categoryName, c.score]));
      const lmk = r.faceLandmarks[0], nose = lmk[1], L = lmk[234], R = lmk[454];
      const yaw = (nose.x - L.x) / (R.x - L.x);
      hist.push({
        smile: (g.mouthSmileLeft + g.mouthSmileRight) / 2,
        frown: Math.max((g.browDownLeft + g.browDownRight) / 2, (g.mouthFrownLeft + g.mouthFrownRight) / 2 * 1.5),
        surprise: Math.min(g.browInnerUp, (g.eyeWideLeft + g.eyeWideRight) / 2 + g.jawOpen),
        tired: (g.eyeBlinkLeft + g.eyeBlinkRight) / 2,
        away: yaw < 0.3 || yaw > 0.7,
      });
    }
    if (hist.length > 16) hist.shift();
  }, 250);

  setInterval(() => {
    const seen = hist.filter(Boolean);
    if (!camOn || seen.length < hist.length / 2) return send({ type: "face", state: { present: false } });
    const avg = (k) => seen.reduce((a, h) => a + h[k], 0) / seen.length;
    let expression = "neutral";
    if (avg("smile") > 0.45) expression = "smiling";
    else if (avg("surprise") > 0.5) expression = "looking surprised";
    else if (avg("frown") > 0.4) expression = "frowning / looking tense";
    else if (avg("tired") > 0.45) expression = "eyes look heavy / tired";
    send({ type: "face", state: { present: true, expression, looking_away: avg("away") > 0.6 } });
  }, 2000);
}

// ---------- controls ----------
function toggle(btn, on) { $(btn).setAttribute("aria-pressed", on); return on; }
$("btn-mic").onclick = () => (micOn = toggle("btn-mic", !micOn));
$("btn-cam").onclick = () => { camOn = toggle("btn-cam", !camOn); if (!camOn) send({ type: "face", state: { present: false } }); };
$("btn-type").onclick = () => { $("typebox").hidden = !$("typebox").hidden; if (!$("typebox").hidden) $("typed").focus(); };
$("typebox").onsubmit = (e) => {
  e.preventDefault(); const t = $("typed").value.trim(); if (!t) return;
  $("typed").value = ""; stopSpeaking(); caption(t, ""); setState("thinking"); send({ type: "text", text: t });
};
addEventListener("keydown", (e) => {
  if (e.target.tagName === "INPUT") { if (e.key === "Escape") $("typebox").hidden = true; return; }
  if (e.key === "m") $("btn-mic").click();
  if (e.key === "c") $("btn-cam").click();
  if (e.key === "t") { e.preventDefault(); $("btn-type").click(); }
});

$("btn-wake").onclick = async () => {
  $("wake").hidden = true;
  ctx = new AudioContext();
  try { await startMic(); } catch (e) { status("Microphone unavailable: type with T"); micOn = toggle("btn-mic", false); }
  startCamera().catch((e) => { console.warn(e); status("Camera off (no camera or permission denied)"); camOn = toggle("btn-cam", false); });
};

connect();

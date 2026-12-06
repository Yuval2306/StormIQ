/**
 * Voice (decision D-23). The browser records 16 kHz mono PCM, wraps it as WAV and sends it to
 * /api/speech/stt; answers are read aloud from /api/speech/tts. The Azure key stays on the server.
 */
import type { Lang } from "./types";

const RATE = 16000;
export const MAX_SECONDS = 60;

export class VoiceError extends Error {
  constructor(public code: "denied" | "unsupported" | "limit" | "service" | "empty") {
    super(code);
  }
}

// AudioWorklet that hands raw Float32 frames to the main thread (no deprecated ScriptProcessor).
const WORKLET = `
class Tap extends AudioWorkletProcessor {
  process(inputs) { const ch = inputs[0] && inputs[0][0]; if (ch) this.port.postMessage(ch.slice(0)); return true; }
}
registerProcessor("stormiq-tap", Tap);`;

function toWav(chunks: Float32Array[]): Blob {
  const n = chunks.reduce((a, c) => a + c.length, 0);
  const buf = new ArrayBuffer(44 + n * 2);
  const v = new DataView(buf);
  const str = (o: number, s: string) => [...s].forEach((ch, i) => v.setUint8(o + i, ch.charCodeAt(0)));
  str(0, "RIFF"); v.setUint32(4, 36 + n * 2, true); str(8, "WAVE"); str(12, "fmt ");
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, RATE, true); v.setUint32(28, RATE * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
  str(36, "data"); v.setUint32(40, n * 2, true);
  let o = 44;
  for (const c of chunks)
    for (let i = 0; i < c.length; i++, o += 2) v.setInt16(o, Math.max(-1, Math.min(1, c[i])) * 0x7fff, true);
  return new Blob([buf], { type: "audio/wav" });
}

export type Recording = {
  /** stop and transcribe */
  finish: () => Promise<string>;
  /** stop and discard */
  cancel: () => void;
  /** 0..1 input level for the meter */
  level: () => number;
};

export async function startRecording(lang: Lang, onAutoStop: () => void): Promise<Recording> {
  if (!navigator.mediaDevices?.getUserMedia || typeof AudioWorkletNode === "undefined") throw new VoiceError("unsupported");
  let stream: MediaStream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
  } catch {
    throw new VoiceError("denied");
  }
  const ctx = new AudioContext({ sampleRate: RATE });
  const url = URL.createObjectURL(new Blob([WORKLET], { type: "text/javascript" }));
  await ctx.audioWorklet.addModule(url);
  URL.revokeObjectURL(url);
  const src = ctx.createMediaStreamSource(stream);
  const tap = new AudioWorkletNode(ctx, "stormiq-tap");
  const chunks: Float32Array[] = [];
  let samples = 0;
  let peak = 0;
  tap.port.onmessage = (e: MessageEvent<Float32Array>) => {
    chunks.push(e.data);
    samples += e.data.length;
    let m = 0;
    for (let i = 0; i < e.data.length; i++) m = Math.max(m, Math.abs(e.data[i]));
    peak = peak * 0.7 + m * 0.3;
    if (samples >= RATE * MAX_SECONDS) onAutoStop();
  };
  src.connect(tap);
  let closed = false;
  const close = () => {
    if (closed) return;
    closed = true;
    src.disconnect();
    tap.disconnect();
    stream.getTracks().forEach((t) => t.stop());
    void ctx.close();
  };
  return {
    level: () => Math.min(1, peak * 2.2),
    cancel: close,
    finish: async () => {
      close();
      if (samples < RATE * 0.3) throw new VoiceError("empty");
      const r = await fetch(`/api/speech/stt?lang=${lang}`, { method: "POST", headers: { "content-type": "audio/wav" }, body: toWav(chunks) });
      if (r.status === 429) throw new VoiceError("limit");
      if (!r.ok) throw new VoiceError("service");
      const { text } = (await r.json()) as { text: string };
      if (!text) throw new VoiceError("empty");
      return text;
    },
  };
}

/** One answer plays at a time; starting another stops the first. */
let current: { audio: HTMLAudioElement; url: string; abort: AbortController } | null = null;

export function stopSpeaking() {
  if (!current) return;
  current.abort.abort();
  current.audio.pause();
  URL.revokeObjectURL(current.url);
  current = null;
}

export async function speak(text: string, lang: Lang, onEnd: () => void): Promise<void> {
  stopSpeaking();
  const abort = new AbortController();
  const r = await fetch("/api/speech/tts", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ text, lang }),
    signal: abort.signal,
  });
  if (r.status === 429) throw new VoiceError("limit");
  if (!r.ok) throw new VoiceError("service");
  const url = URL.createObjectURL(await r.blob());
  const audio = new Audio(url);
  current = { audio, url, abort };
  audio.onended = () => {
    stopSpeaking();
    onEnd();
  };
  await audio.play();
}

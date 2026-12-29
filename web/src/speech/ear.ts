import type { SpeechConfig } from '../api';
import type { Ask } from './rpc';

const RATE = 16000;
const QUIET = 0.004;

export interface Recording { stop(): Promise<string> }
export interface Ear { start(onTimeUp: () => void): Promise<Recording> }

/** Records the microphone and turns it into text on this device. */
export function createEar(cfg: SpeechConfig, ask: Ask): Ear {
  const options = { model: cfg.listen_model, dtype: cfg.listen_dtype };
  return {
    async start(onTimeUp) {
      if (!navigator.mediaDevices?.getUserMedia) {
        throw new Error('The microphone needs the https address of this app. You can type instead.');
      }
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true }).catch(() => {
        throw new Error("I can't use the microphone. Allow it in the browser, or type instead.");
      });
      ask(options).catch(() => {}); // start loading while the student talks; a failure is reported by stop()
      const chunks: Blob[] = [];
      const recorder = new MediaRecorder(stream);
      recorder.ondataavailable = (e) => chunks.push(e.data);
      recorder.start();
      const timer = setTimeout(onTimeUp, cfg.max_seconds * 1000);
      return {
        async stop() {
          clearTimeout(timer);
          await new Promise<void>((resolve) => { recorder.onstop = () => resolve(); recorder.stop(); });
          stream.getTracks().forEach((t) => t.stop());
          const audio = await decode(new Blob(chunks));
          if (!audio || loudness(audio) < QUIET) throw new Error("I didn't hear anything. Try again, a little closer.");
          const text = await ask<string>({ ...options, audio });
          const words = text.replace(/\[[^\]]*\]|\([a-z ]+\)/gi, '').trim(); // "[BLANK_AUDIO]", "(music)"
          if (!words) throw new Error("I didn't catch that. Please say it again.");
          return words;
        },
      };
    },
  };
}

async function decode(blob: Blob): Promise<Float32Array | null> {
  try {
    const sound = await new OfflineAudioContext(1, 1, RATE).decodeAudioData(await blob.arrayBuffer());
    const mono = new OfflineAudioContext(1, Math.ceil(sound.duration * RATE), RATE);
    const source = mono.createBufferSource();
    source.buffer = sound;
    source.connect(mono.destination);
    source.start();
    return (await mono.startRendering()).getChannelData(0);
  } catch {
    return null;
  }
}

function loudness(audio: Float32Array): number {
  return Math.sqrt(audio.reduce((sum, x) => sum + x * x, 0) / audio.length);
}

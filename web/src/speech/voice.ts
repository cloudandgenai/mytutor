import type { SpeechConfig } from '../api';
import type { Ask } from './rpc';

/** Says one thing at a time. speak() ends when the sentence ends or stop() is called; it never fails. */
export interface Voice { speak(text: string): Promise<void>; stop(): void }

export const silent: Voice = { speak: async () => {}, stop: () => {} };

const msPerCharacter = 130;

export function browserVoice(rate: number): Voice {
  const synth = window.speechSynthesis;
  if (!synth) return silent;
  let finish = () => {};
  const pick = () => {
    const voices = synth.getVoices();
    return ['en-IN', 'en-GB', 'en'].map((l) => voices.find((v) => v.lang.replace('_', '-').startsWith(l))).find(Boolean) ?? null;
  };
  const sentence = (text: string) => new Promise<void>((resolve) => {
    const words = new SpeechSynthesisUtterance(text);
    words.voice = pick();
    words.lang = words.voice?.lang ?? 'en-IN';
    words.rate = rate;
    // Some browsers never report the end, so the lesson must not wait forever.
    const timer = setTimeout(() => finish(), 3000 + text.length * msPerCharacter);
    finish = () => { clearTimeout(timer); resolve(); };
    words.onend = words.onerror = () => finish();
    synth.speak(words);
  });
  let turn = 0;
  return {
    async speak(text) {
      const mine = ++turn;
      for (const part of text.match(/[^.?!]+[.?!]*/g) ?? []) if (mine === turn) await sentence(part.trim());
    },
    stop() { turn++; synth.cancel(); finish(); },
  };
}

export function kokoroVoice(cfg: SpeechConfig, ask: Ask, fallback: Voice): Voice {
  const context = new AudioContext();
  let playing: AudioBufferSourceNode | null = null;
  let turn = 0;
  return {
    async speak(text) {
      const mine = ++turn;
      let sound: { audio: Float32Array<ArrayBuffer>; rate: number };
      try {
        sound = await ask({ text, voice: cfg.kokoro_voice, speed: cfg.rate });
      } catch {
        return mine === turn ? fallback.speak(text) : undefined;
      }
      if (mine !== turn) return;
      const buffer = context.createBuffer(1, sound.audio.length, sound.rate);
      buffer.copyToChannel(sound.audio, 0);
      const source = context.createBufferSource();
      source.buffer = buffer;
      source.connect(context.destination);
      playing = source;
      await new Promise<void>((resolve) => { source.onended = () => resolve(); source.start(); });
    },
    stop() { turn++; playing?.stop(); playing = null; fallback.stop(); },
  };
}

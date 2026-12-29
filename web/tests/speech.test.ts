import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { createEar } from '../src/speech/ear';
import { browserVoice, kokoroVoice, silent } from '../src/speech/voice';
import { status } from './helpers';

const cfg = status.speech;

describe('the device voice', () => {
  let spoken: { text: string; voice: { lang: string } | null; lang: string; onend: () => void }[];
  const synth = { speak: vi.fn(), cancel: vi.fn(), getVoices: vi.fn() };
  beforeEach(() => {
    spoken = [];
    synth.speak.mockReset().mockImplementation((u) => spoken.push(u));
    synth.getVoices.mockReset().mockReturnValue([{ lang: 'fr-FR' }, { lang: 'en_IN' }]);
    vi.stubGlobal('speechSynthesis', synth);
    vi.stubGlobal('SpeechSynthesisUtterance', class { voice = null; lang = ''; constructor(public text: string) {} });
  });
  afterEach(() => { delete (window as { speechSynthesis?: unknown }).speechSynthesis; });

  it('says sentence by sentence with an Indian English voice', async () => {
    const done = browserVoice(1).speak('One. Two?');
    expect(spoken[0]).toMatchObject({ text: 'One.', lang: 'en_IN' });
    spoken[0].onend();
    await vi.waitFor(() => expect(spoken).toHaveLength(2));
    spoken[1].onend();
    await done;
  });

  it('stops at once and skips the rest', async () => {
    const voice = browserVoice(1);
    voice.stop();
    const done = voice.speak('One. Two.');
    voice.stop();
    await done;
    expect(spoken).toHaveLength(1);
    await voice.speak('');
  });

  it('never waits forever, and works without a matching voice', async () => {
    vi.useFakeTimers();
    synth.getVoices.mockReturnValue([]);
    const done = browserVoice(1).speak('One');
    expect(spoken[0].lang).toBe('en-IN');
    vi.advanceTimersByTime(10_000);
    await done;
  });

  it('is silent where the browser cannot speak', async () => {
    vi.stubGlobal('speechSynthesis', undefined);
    const voice = browserVoice(1);
    expect(voice).toBe(silent);
    await voice.speak('x');
    voice.stop();
  });
});

describe('the natural voice', () => {
  let ended: () => void;
  const source = { connect: vi.fn(), start: vi.fn(), stop: vi.fn(() => ended()), set onended(f: () => void) { ended = f; } };
  const fallback = { speak: vi.fn(async () => {}), stop: vi.fn() };
  beforeEach(() => {
    fallback.speak.mockClear();
    source.start.mockClear();
    vi.stubGlobal('AudioContext', class {
      createBuffer = () => ({ copyToChannel: vi.fn() });
      createBufferSource = () => source;
    });
  });
  const sound = async () => ({ audio: new Float32Array(3), rate: 24000 }) as never;

  it('plays and can be stopped', async () => {
    const voice = kokoroVoice(cfg, sound, fallback);
    voice.stop();
    const done = voice.speak('Hello');
    await vi.waitFor(() => expect(source.start).toHaveBeenCalled());
    voice.stop();
    await done;
  });

  it('uses the device voice when it fails, and says nothing after stop', async () => {
    const fail = async () => { throw new Error(); };
    await kokoroVoice(cfg, fail, fallback).speak('Hello');
    expect(fallback.speak).toHaveBeenCalledTimes(1);
    for (const ask of [fail, sound]) {
      const voice = kokoroVoice(cfg, ask, fallback);
      const done = voice.speak('Hello');
      voice.stop();
      await done;
    }
    expect(fallback.speak).toHaveBeenCalledTimes(1);
    expect(source.start).not.toHaveBeenCalled();
  });
});

describe('listening', () => {
  const track = { stop: vi.fn() };
  let level = 0.2;
  let decodes = true;
  beforeEach(() => {
    level = 0.2;
    decodes = true;
    vi.stubGlobal('navigator', { mediaDevices: { getUserMedia: vi.fn(async () => ({ getTracks: () => [track] })) } });
    vi.stubGlobal('MediaRecorder', class {
      ondataavailable = (_: object) => {}; onstop = () => {};
      start() { this.ondataavailable({ data: new Blob(['x']) }); }
      stop() { this.onstop(); }
    });
    vi.stubGlobal('Blob', class { arrayBuffer = async () => new ArrayBuffer(1); });
    vi.stubGlobal('OfflineAudioContext', class {
      destination = {};
      decodeAudioData = async () => { if (!decodes) throw new Error(); return { duration: 1 }; };
      createBufferSource = () => ({ connect: vi.fn(), start: vi.fn() });
      startRendering = async () => ({ getChannelData: () => new Float32Array(10).fill(level) });
    });
  });

  it('returns the words and frees the microphone', async () => {
    const ask = vi.fn(async () => ' (music) a squared [BLANK_AUDIO]') as never;
    await expect((await createEar(cfg, ask).start(vi.fn())).stop()).resolves.toBe('a squared');
    expect(track.stop).toHaveBeenCalled();
  });

  it('stops by itself after the time limit', async () => {
    vi.useFakeTimers();
    const up = vi.fn();
    await createEar(cfg, (async () => { throw new Error(); }) as never).start(up);
    vi.advanceTimersByTime(5000);
    expect(up).toHaveBeenCalled();
  });

  it('says so when nothing was heard', async () => {
    const ear = createEar(cfg, (async () => '[BLANK_AUDIO]') as never);
    await expect((await ear.start(vi.fn())).stop()).rejects.toThrow("didn't catch");
    level = 0;
    await expect((await ear.start(vi.fn())).stop()).rejects.toThrow("didn't hear");
    decodes = false;
    await expect((await ear.start(vi.fn())).stop()).rejects.toThrow("didn't hear");
  });

  it('explains a missing or refused microphone', async () => {
    vi.stubGlobal('navigator', { mediaDevices: { getUserMedia: async () => { throw new Error(); } } });
    await expect(createEar(cfg, vi.fn()).start(vi.fn())).rejects.toThrow('Allow it');
    vi.stubGlobal('navigator', {});
    await expect(createEar(cfg, vi.fn()).start(vi.fn())).rejects.toThrow('https');
  });
});

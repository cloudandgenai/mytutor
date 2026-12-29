import { env } from '@huggingface/transformers';
import { KokoroTTS } from 'kokoro-js';

env.backends.onnx.wasm!.wasmPaths = '/ort/';
let ready: Promise<KokoroTTS> | undefined;

self.onmessage = async ({ data: { id, text, voice, speed } }) => {
  try {
    ready ??= KokoroTTS.from_pretrained('onnx-community/Kokoro-82M-v1.0-ONNX', { dtype: 'q8', device: 'wasm' });
    const out = await (await ready).generate(text, { voice, speed });
    self.postMessage({ id, result: { audio: out.audio, rate: out.sampling_rate } });
  } catch (error) {
    ready = undefined;
    self.postMessage({ id, error: String(error) });
  }
};

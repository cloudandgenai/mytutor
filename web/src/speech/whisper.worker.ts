import { env, pipeline, type AutomaticSpeechRecognitionPipeline } from '@huggingface/transformers';

// Models come from this app's own server, never from the internet.
env.allowRemoteModels = false;
env.allowLocalModels = true;
env.localModelPath = '/models/';
env.backends.onnx.wasm!.wasmPaths = '/ort/';
env.backends.onnx.wasm!.numThreads = self.crossOriginIsolated ? Math.min(4, navigator.hardwareConcurrency) : 1;

let ready: Promise<AutomaticSpeechRecognitionPipeline> | undefined;
type Load = (task: string, model: string, options: object) => Promise<AutomaticSpeechRecognitionPipeline>;

self.onmessage = async ({ data: { id, model, dtype, audio } }) => {
  try {
    ready ??= (pipeline as unknown as Load)('automatic-speech-recognition', model, {
      dtype, device: 'wasm',
      progress_callback: (p: { status: string; progress?: number }) => {
        if (p.status === 'progress') self.postMessage({ progress: Math.round(p.progress ?? 0) });
      },
    });
    const listen = await ready;
    if (!audio) return self.postMessage({ id, result: '' });
    const out = await listen(audio);
    self.postMessage({ id, result: (Array.isArray(out) ? out[0] : out).text.trim() });
  } catch (error) {
    ready = undefined;
    console.error(error);
    self.postMessage({ id, error: "I couldn't start listening. You can type instead." });
  }
};

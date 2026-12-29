// Copies the ONNX runtime into public/ort so speech needs no CDN and works offline.
import { copyFileSync, existsSync, mkdirSync, readdirSync } from 'node:fs';

const source = 'node_modules/@huggingface/transformers/dist';
const target = 'public/ort';
if (existsSync(source)) {
  mkdirSync(target, { recursive: true });
  for (const f of readdirSync(source)) {
    if (f.startsWith('ort-wasm') && /\.(wasm|mjs)$/.test(f)) copyFileSync(`${source}/${f}`, `${target}/${f}`);
  }
}

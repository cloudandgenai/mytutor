import 'katex/dist/katex.min.css';
import { createRoot } from 'react-dom/client';
import { api, type AppStatus } from './api';
import { createEar } from './speech/ear';
import { rpc } from './speech/rpc';
import { browserVoice, kokoroVoice } from './speech/voice';
import './style.css';
import { App, type Speech } from './ui/App';

function makeSpeech({ speech, listen_ready }: AppStatus, onLoading: (percent: number) => void): Speech {
  const plain = browserVoice(speech.rate);
  return {
    voice: speech.voice === 'kokoro'
      ? kokoroVoice(speech, rpc(new Worker(new URL('./speech/kokoro.worker.ts', import.meta.url), { type: 'module' })), plain)
      : plain,
    ear: listen_ready
      ? createEar(speech, rpc(new Worker(new URL('./speech/whisper.worker.ts', import.meta.url), { type: 'module' }), onLoading))
      : null,
  };
}

createRoot(document.getElementById('root')!).render(<App api={api} makeSpeech={makeSpeech} />);

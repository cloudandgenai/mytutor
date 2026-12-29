import { useEffect, useRef, useState } from 'react';
import { hasMaths } from '../maths';
import type { Ear, Recording } from '../speech/ear';
import { Text } from './Maths';
import { Waiting } from './Waiting';

export interface Message { who: 'diya' | 'student'; text: string }
interface Props {
  messages: Message[]; choices: string[]; busy: boolean; replying: boolean; ear: Ear | null; loading: number | null;
  onSay(text: string): void; onInterrupt(): void; onProblem(text: string): void; hint?: string;
}

export function Talk({ messages, choices, busy, replying, ear, loading, onSay, onInterrupt, onProblem, hint = 'Ask or answer' }: Props) {
  const [text, setText] = useState('');
  const [heard, setHeard] = useState(false);
  const [mode, setMode] = useState<'idle' | 'opening' | 'listening' | 'thinking'>('idle');
  const recording = useRef<Recording | null>(null);
  const list = useRef<HTMLDivElement>(null);
  const alive = useRef(true);
  useEffect(() => { list.current!.scrollTop = list.current!.scrollHeight; }, [messages]);
  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; recording.current?.stop().catch(() => {}); };
  }, []);

  const send = (words: string) => {
    if (!words.trim() || busy) return;
    setText('');
    setHeard(false);
    onSay(words.trim());
  };

  const stop = async () => {
    const current = recording.current;
    if (!current) return;
    recording.current = null;
    setMode('thinking');
    try {
      const words = await current.stop();
      if (!alive.current) return;
      if (hasMaths(words)) { // a misheard number must not be marked as the student's mistake
        setText(words);
        setHeard(true);
      } else send(words);
    } catch (error) {
      onProblem((error as Error).message);
    }
    setMode('idle');
  };

  const start = async () => {
    onInterrupt();
    setMode('opening');
    try {
      const opened = await ear!.start(stop);
      if (!alive.current) return void opened.stop().catch(() => {});
      recording.current = opened;
      setMode('listening');
    } catch (error) {
      onProblem((error as Error).message);
      setMode('idle');
    }
  };

  const listening = mode === 'listening';
  return (
    <section className="talk" aria-label="Talk with Diya">
      <div className="messages" ref={list} role="log" aria-live="polite" tabIndex={0}>
        {messages.map((m, i) => <p key={i} className={m.who}>{m.who === 'diya' ? <Text>{m.text}</Text> : m.text}</p>)}
      </div>
      {!busy && choices.length > 0 && (
        <div className="row choices">{choices.map((c) => <button key={c} onClick={() => send(c)}>{c}</button>)}</div>
      )}
      {heard && <p className="tip">I heard this. Fix it if it's wrong, then press Send.</p>}
      {replying && <Waiting>Diya is thinking.</Waiting>}
      {mode === 'thinking' && <Waiting>
        {loading !== null && loading < 100 ? `Getting my ears ready, ${loading}%. This happens once.` : 'Working out what you said.'}</Waiting>}
      <form className="row" onSubmit={(e) => { e.preventDefault(); send(text); }}>
        {ear && <button type="button" className={listening ? 'mic on' : 'mic'} disabled={mode === 'opening' || mode === 'thinking' || busy}
          onClick={listening ? stop : start}>{listening ? 'Stop and send' : 'Speak'}</button>}
        <input value={text} onChange={(e) => setText(e.target.value)} aria-label="Type to Diya" maxLength={500}
          placeholder={listening ? 'Listening' : hint} autoComplete="off" />
        <button type="submit" disabled={busy || !text.trim()}>Send</button>
      </form>
    </section>
  );
}

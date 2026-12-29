import { useCallback, useEffect, useRef, useState } from 'react';
import type { Api, Beat, ReadLine, Turn } from '../api';
import { blank, draw, type Stage } from '../board';
import { copyMaths } from '../copy';
import { preview } from '../maths';
import type { Ear } from '../speech/ear';
import type { Voice } from '../speech/voice';
import { Board } from './Board';
import { Camera } from './Camera';
import { Maths } from './Maths';
import { Talk, type Message } from './Talk';
import { Work } from './Work';

interface Props {
  api: Api; first: Turn; voice: Voice; muted: boolean; ear: Ear | null; loading: number | null; photoReady: boolean;
  onLeave(): void;
}
const PAUSE = 500;

export function Lesson({ api, first, voice, muted, ear, loading, photoReady, onLeave }: Props) {
  const { id, question } = first.session;
  const [stage, setStage] = useState<Stage>(blank);
  const [text, setText] = useState('');
  const [read, setRead] = useState<ReadLine[]>([]);
  const [messages, setMessages] = useState<Message[]>([]);
  const [turn, setTurn] = useState(first);
  const [busy, setBusy] = useState(false);
  const [waiting, setWaiting] = useState('');
  const [skipped, setSkipped] = useState(0);
  const [problem, setProblem] = useState('');
  const [camera, setCamera] = useState(false);
  const playing = useRef(0);
  const unsaid = useRef<Beat[]>([]);
  const quiet = useRef(muted);
  quiet.current = muted;

  const show = useCallback((beat: Beat) => {
    setMessages((m) => [...m, { who: 'diya', text: beat.show }]);
    setStage((s) => draw(s, beat.board));
    for (const a of beat.board) if (a.type === 'lines') setText(a.lines.join('\n'));
  }, []);

  /** Stops the voice and shows what was still to come, so nothing is lost and the order stays right. */
  const interrupt = useCallback(() => {
    playing.current++;
    voice.stop();
    unsaid.current.splice(0).forEach(show);
  }, [voice, show]);

  /** Each beat is drawn and said together. */
  const play = useCallback(async (next: Turn) => {
    interrupt();
    const mine = playing.current;
    setTurn(next);
    unsaid.current = [...next.beats];
    while (mine === playing.current && unsaid.current.length) {
      const beat = unsaid.current.shift()!;
      show(beat);
      if (!quiet.current) await voice.speak(beat.say);
      else await new Promise((r) => setTimeout(r, PAUSE));
    }
  }, [voice, show, interrupt]);
  useEffect(() => { if (muted) voice.stop(); }, [muted, voice]);
  const greeted = useRef(false);
  useEffect(() => {
    if (!greeted.current) void play(first);
    greeted.current = true;
  }, [first, play]);
  useEffect(() => interrupt, [interrupt]);

  const run = async (label: string, job: () => Promise<void>) => {
    interrupt();
    setProblem('');
    setBusy(true);
    setWaiting(label);
    try {
      await job();
    } catch (error) {
      setProblem((error as Error).message);
    }
    setBusy(false);
    setWaiting('');
  };

  const say = (text: string) => run('', async () => {
    setMessages((m) => [...m, { who: 'student', text }]);
    void play(await api.say(id, text));
  });
  const unmark = () => setStage((s) => ({ ...s, marks: {}, fixes: {} }));
  const check = async (written: string) => {
    setWaiting('Checking your steps.');
    const next = await api.work(id, written.split('\n').filter((l) => l.trim()));
    unmark();
    void play(next);
  };
  const photo = (picture: Blob) => {
    setCamera(false);
    return run('Reading your notebook. This takes a second or two for each line.', async () => {
      const found = await api.photo(id, picture);
      const written = found.lines.map((l) => l.text || '?').join('\n');
      setText(written);
      setRead(found.lines);
      setSkipped(found.skipped);
      unmark();
      if (found.lines.every((l) => l.sure)) await check(written); // read clearly, so go straight to marking
    });
  };

  return (
    <main className="lesson" onCopy={copyMaths}>
      <header className="row">
        <button onClick={onLeave}>Back to chapter</button>
        <h1>{question.start ? <>{question.text.replace(question.start, '')}<Maths latex={preview(question.start)} /></> : question.text}</h1>
        {question.page && <span className="page">Book page {question.page}</span>}
      </header>
      {turn.notice && <p className="tip" role="status">{turn.notice}</p>}
      {problem && <p className="problem" role="alert">{problem}</p>}
      <div className={question.start ? 'desk' : 'desk talk-only'}>
        <Board items={stage.board} />
        <Talk messages={messages} choices={turn.choices} busy={busy} replying={busy && !waiting} ear={ear} loading={loading} onSay={say}
          onInterrupt={interrupt} onProblem={setProblem} />
        {question.start && (
          <Work text={text} read={read} marks={stage.marks} fixes={stage.fixes} letters={[...new Set(question.start.match(/[a-z]/gi) ?? [])]} busy={busy} waiting={waiting} skipped={skipped}
            onChange={(next) => { setText(next); setSkipped(0); unmark(); }} onCheck={() => run('Checking your steps.', () => check(text))}
            onCamera={() => {
              interrupt();
              if (photoReady) setCamera(true);
              else setProblem("The handwriting model isn't installed yet. Run setup.bat on the computer, or type your steps.");
            }} />
        )}
      </div>
      {turn.session.stage === 'done' && <button className="main next" onClick={onLeave}>Choose another question</button>}
      {camera && <Camera onPhoto={photo} onClose={() => setCamera(false)} />}
    </main>
  );
}

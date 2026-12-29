import { useCallback, useLayoutEffect, useRef, useState } from 'react';
import { pageUrl, type Api, type LessonInfo, type Step } from '../api';
import { blank, draw } from '../board';
import type { Ear } from '../speech/ear';
import type { Voice } from '../speech/voice';
import { Board } from './Board';
import { Text } from './Maths';
import { Talk, type Message } from './Talk';

interface Props {
  api: Api; chapter: string; lesson: LessonInfo; steps: Step[]; voice: Voice; muted: boolean; ear: Ear | null; loading: number | null;
  onDone(): void;
}
const CHOICES = ["I don't understand this", 'Give me an example', 'What is this page about?'];

/** A lesson, one book page at a time. Diya reads it aloud, then works an example on the board. The student can ask at any time. */
export function Learn({ api, chapter, lesson, steps, voice, muted, ear, loading, onDone }: Props) {
  const [at, setAt] = useState(0);
  const [now, setNow] = useState(-1); // the sentence being read; -1 when silent
  const [place, setPlace] = useState(-1); // the sentence last read on this page, to carry on from
  const [messages, setMessages] = useState<Message[]>([]);
  const [choices, setChoices] = useState(CHOICES);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');
  const [notice, setNotice] = useState('');
  const [large, setLarge] = useState(false);
  const [missing, setMissing] = useState(false);
  const run = useRef(0);
  const top = useRef<HTMLDivElement>(null);
  const step = steps[at];
  const last = at === steps.length - 1;

  const stop = useCallback(() => {
    run.current++;
    voice.stop();
    setNow(-1);
  }, [voice]);
  const read = useCallback(async (from: number) => {
    stop();
    const mine = run.current;
    for (let i = from; i < step.beats.length; i++) {
      setNow(i);
      setPlace(i);
      await voice.speak(step.beats[i].say);
      if (mine !== run.current) return;
    }
    setNow(-1);
    setPlace(-1);
  }, [step, stop, voice]);
  // Reading starts by itself on each new page, and stops when the student leaves or turns the sound off.
  useLayoutEffect(() => {
    if (!muted) void read(0);
    return stop;
  }, [muted, read, stop]);

  const go = (to: number) => {
    setAt(to);
    setPlace(-1);
    setMissing(false);
    top.current!.scrollIntoView({ block: 'start' });
  };
  const ask = async (text: string) => {
    stop();
    const mine = run.current;
    setProblem('');
    setBusy(true);
    setMessages((m) => [...m, { who: 'student', text }]);
    try {
      const answer = await api.ask(chapter, lesson.id, text, step.position, place);
      setMessages((m) => [...m, ...answer.beats.map((b) => ({ who: 'diya' as const, text: b.show }))]);
      setChoices(answer.choices);
      setNotice(answer.notice);
      setBusy(false);
      for (const beat of answer.beats) if (!muted && mine === run.current) await voice.speak(beat.say);
    } catch (error) {
      setProblem((error as Error).message);
      setBusy(false);
    }
  };
  // While reading, the board fills up line by line; in silence all of it is there to study.
  const written = step.beats.slice(0, now < 0 ? undefined : now + 1).reduce((s, b) => draw(s, b.board), blank);

  return (
    <main className="lesson learn" ref={top}>
      <header className="row">
        <button onClick={onDone}>Back to chapter</button>
        <h1>{lesson.title}</h1>
        <span className="page">{step.page ? `Book page ${step.page}` : 'Example'}, step {at + 1} of {steps.length}</span>
      </header>
      {notice && <p className="tip" role="status">{notice}</p>}
      {problem && <p className="problem" role="alert">{problem}</p>}
      <div className="pages">
        {!step.page ? <Board items={written.board} /> : missing ? <p className="tip">This page can't be shown. Open page {step.page} in your book.</p> : (
          <div className={large ? 'paper large' : 'paper'} tabIndex={0} role="group" aria-label="Book page">
            <img key={step.position} src={pageUrl(chapter, step.position)} alt={`Page ${step.page} of the book`} onError={() => setMissing(true)} />
          </div>
        )}
        <section className="reading" aria-label="What Diya says">
          <div className="row">
            {step.beats.length > 0 && (now >= 0 ? <button onClick={stop}>Stop reading</button>
              : <button disabled={muted} onClick={() => read(Math.max(place, 0))}>{place > 0 ? 'Carry on reading' : 'Read to me'}</button>)}
            {step.page && <button aria-pressed={large} onClick={() => setLarge(!large)}>{large ? 'Smaller page' : 'Larger page'}</button>}
          </div>
          {muted && step.beats.length > 0 && <p className="tip">Turn the sound on to hear this.</p>}
          {step.beats.length > 0 ? (
            <ol>{step.beats.map((b, i) => (
              <li key={i}><button disabled={muted} aria-current={i === now || undefined} onClick={() => read(i)}><Text>{b.show}</Text></button></li>
            ))}</ol>
          ) : <p>This page is mostly pictures and working. Look through it, then go on.</p>}
          <div className="row steps">
            <button disabled={at === 0} onClick={() => go(at - 1)}>Previous</button>
            {last ? <button className="main" onClick={onDone}>Try the questions</button>
              : <button className="main" onClick={() => go(at + 1)}>Next</button>}
          </div>
          <Talk messages={messages} choices={choices} busy={busy} replying={busy} ear={ear} loading={loading} onSay={ask} onInterrupt={stop}
            onProblem={setProblem} hint="Ask about this page" />
        </section>
      </div>
    </main>
  );
}

import { useCallback, useEffect, useRef, useState } from 'react';
import type { Api, AppStatus, Chapter as ChapterData, Step, Turn } from '../api';
import type { Ear } from '../speech/ear';
import type { Voice } from '../speech/voice';
import { Chapter } from './Chapter';
import { Home } from './Home';
import { Learn } from './Learn';
import { Lesson } from './Lesson';

export interface Speech { voice: Voice; ear: Ear | null }
interface Props { api: Api; makeSpeech(status: AppStatus, onLoading: (percent: number) => void): Speech }

const POLL = 4000;

export function App({ api, makeSpeech }: Props) {
  const [status, setStatus] = useState<AppStatus | null>(null);
  const [chapters, setChapters] = useState<ChapterData[]>([]);
  const [place, setPlace] = useState({ chapter: '', lesson: '' }); // kept while a question or lesson is open
  const [steps, setSteps] = useState<Step[] | null>(null);
  const [opening, setOpening] = useState(false);
  const [turn, setTurn] = useState<Turn | null>(null);
  const [muted, setMuted] = useState(false);
  const [loading, setLoading] = useState<number | null>(null);
  const [problem, setProblem] = useState('');
  const speech = useRef<Speech | null>(null);

  const attempt = useCallback(async (job: () => Promise<void>) => {
    setProblem('');
    await job().catch((error: Error) => setProblem(error.message));
  }, []);
  const refresh = useCallback(async () => setChapters(await api.chapters()), [api]);
  useEffect(() => {
    void attempt(async () => {
      const found = await api.status();
      speech.current ??= makeSpeech(found, setLoading);
      await refresh();
      setStatus(found);
    });
  }, [api, attempt, makeSpeech, refresh]);

  const reading = chapters.some((c) => c.reading);
  useEffect(() => { // lessons of a chapter added earlier are being looked for
    if (!reading) return;
    const timer = setInterval(() => void attempt(refresh), POLL);
    return () => clearInterval(timer);
  }, [attempt, reading, refresh]);

  const chapter = chapters.find((c) => c.id === place.chapter);
  const lesson = chapter?.lessons.find((l) => l.id === place.lesson);
  const open = (job: () => Promise<void>) => {
    setOpening(true);
    void attempt(job).then(() => setOpening(false));
  };

  return (
    <>
      <nav className="row">
        <strong>MyTutor</strong><span className="grade">Grade 8 maths</span>
        <button aria-pressed={!muted} onClick={() => setMuted(!muted)}>{muted ? 'Sound is off' : 'Sound is on'}</button>
      </nav>
      {problem && <p className="problem" role="alert">{problem}</p>}
      {status && (turn ? (
        <Lesson key={turn.session.id} api={api} first={turn} voice={speech.current!.voice} muted={muted} ear={speech.current!.ear}
          loading={loading} photoReady={status.photo_ready} onLeave={() => { setTurn(null); void attempt(refresh); }} />
      ) : chapter && lesson && steps ? (
        <Learn api={api} chapter={chapter.id} lesson={lesson} steps={steps} ear={speech.current!.ear} loading={loading} voice={speech.current!.voice} muted={muted} onDone={() => setSteps(null)} />
      ) : chapter ? (
        <Chapter chapter={chapter} open={place.lesson} busy={opening} onLeave={() => setPlace({ chapter: '', lesson: '' })}
          onToggle={(id) => setPlace({ chapter: chapter.id, lesson: id })}
          onLearn={(id) => open(async () => setSteps(await api.learn(chapter.id, id)))}
          onOpen={(id) => open(async () => setTurn(await api.start(id)))} />
      ) : (
        <Home api={api} chapters={chapters} onImported={refresh} onChapter={(id) => setPlace({ chapter: id, lesson: '' })} />
      ))}
    </>
  );
}

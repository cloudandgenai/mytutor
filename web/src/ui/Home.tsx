import { useState } from 'react';
import type { Api, Chapter } from '../api';
import { progressOf } from './Chapter';
import { Waiting } from './Waiting';

interface Props { api: Api; chapters: Chapter[]; onChapter(id: string): void; onImported(): Promise<void> }
const count = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`;

function AddBook({ api, onImported }: Pick<Props, 'api' | 'onImported'>) {
  const [chapter, setChapter] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [state, setState] = useState<'idle' | 'busy' | 'done'>('idle');
  const [message, setMessage] = useState('');
  const send = async () => {
    setState('busy');
    setMessage('Reading the PDF. One chapter takes about half a minute.');
    try {
      const found = await api.importBook(file!, chapter);
      await onImported();
      setMessage(found.map((c) => `Chapter ${c.id} added: ${count(c.lessons, 'lesson')}, ${count(c.questions, 'question')}. ${
        c.flagged ? `${c.flagged} need a parent to look at them.` : ''}`).join(' '));
      setState('done');
    } catch (error) {
      setMessage((error as Error).message);
      setState('idle');
    }
  };
  return (
    <form className="add" onSubmit={(e) => { e.preventDefault(); void send(); }}>
      <h2>Add a chapter from your maths book</h2>
      <div className="row">
        <label className="button">{file ? file.name : 'Choose the PDF'}
          <input type="file" accept="application/pdf" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></label>
        <label>Chapter number, if it isn't found <input type="number" min={1} max={99} value={chapter}
          onChange={(e) => setChapter(e.target.value)} /></label>
        <button className="main" disabled={!file || state === 'busy'}>Add chapter</button>
      </div>
      {message && (state === 'busy' ? <Waiting>{message}</Waiting> : <p role="status">{message}</p>)}
    </form>
  );
}

export function Home({ api, chapters, onChapter, onImported }: Props) {
  return (
    <main className="home">
      <h1>Choose a chapter</h1>
      <ul className="chapters">
        {chapters.map((c) => {
          const { known, all } = progressOf(c.questions);
          return (
            <li key={c.id}>
              <button onClick={() => onChapter(c.id)}>
                <strong>Chapter {c.id}: {c.title}</strong>
                <span className="meta">{c.lessons.length > 0 && `${count(c.lessons.length, 'lesson')}, `}{count(c.questions.length, 'question')}</span>
                {all > 0 && <span className="progress"><progress value={known} max={all} aria-label="Questions understood" /> {known} of {all} understood</span>}
              </button>
            </li>
          );
        })}
      </ul>
      <AddBook api={api} onImported={onImported} />
    </main>
  );
}

import type { Chapter as ChapterData, LessonInfo, ListedQuestion, Status } from '../api';
import { preview } from '../maths';
import { Maths } from './Maths';
import { Waiting } from './Waiting';

export const STATUS: Record<Status, string> = {
  new: 'Not started', needs_help: 'Needs help', with_help: 'Done with help', alone: 'Done alone',
  understood: 'Understood', mastered: 'Mastered',
};
export const progressOf = (questions: ListedQuestion[]) => {
  const graded = questions.filter((q) => q.start);
  return { known: graded.filter((q) => q.status === 'understood' || q.status === 'mastered').length, all: graded.length };
};

function Questions({ title, items, onOpen }: { title: string; items: ListedQuestion[]; onOpen(id: string): void }) {
  if (!items.length) return null;
  return (
    <>
      <h3>{title}</h3>
      <ul className="questions">
        {items.map((q) => (
          <li key={q.id}>
            <button onClick={() => onOpen(q.id)} aria-label={`${q.text}, ${STATUS[q.status]}`}>
              <span className="ask">{q.start ? <>{q.text.replace(q.start, '')}<Maths latex={preview(q.start)} /></> : q.text}</span>
              {q.page && <span className="meta">Page {q.page}</span>}
              {(q.start || q.status !== 'new') && <span className={`status ${q.status}`}>{STATUS[q.status]}</span>}
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}

function AllQuestions({ items, onOpen }: { items: ListedQuestion[]; onOpen(id: string): void }) {
  const of = (...trust: string[]) => items.filter((q) => trust.includes(q.trust));
  return (
    <>
      <Questions title="Practice" items={of('practice')} onOpen={onOpen} />
      <Questions title="From your book" items={of('verified', 'computed')} onOpen={onOpen} />
      <Questions title="Explain in your own words" items={of('discuss')} onOpen={onOpen} />
    </>
  );
}

const pages = ({ first, last }: LessonInfo) => (first === last ? `Page ${first}` : `Pages ${first} to ${last}`);

interface Props {
  chapter: ChapterData; open: string; busy: boolean;
  onToggle(lesson: string): void; onLearn(lesson: string): void; onOpen(question: string): void; onLeave(): void;
}

/** The lessons of a chapter. One is open at a time, showing how to learn it and its questions. */
export function Chapter({ chapter, open, busy, onToggle, onLearn, onOpen, onLeave }: Props) {
  const loose = chapter.questions.filter((q) => !q.lesson);
  return (
    <main className="home chapter">
      <header className="row">
        <button onClick={onLeave}>All chapters</button>
        <h1>Chapter {chapter.id}: {chapter.title}</h1>
      </header>
      {chapter.reading && <Waiting>Finding the lessons in your book. You can start a question meanwhile.</Waiting>}
      {chapter.lessons.length > 0 && (
        <ol className="lessons">
          {chapter.lessons.map((lesson) => {
            const own = chapter.questions.filter((q) => q.lesson === lesson.id);
            const { known, all } = progressOf(own);
            const shown = open === lesson.id;
            return (
              <li key={lesson.id}>
                <h2><button aria-expanded={shown} onClick={() => onToggle(shown ? '' : lesson.id)}>
                  <span className="ask">{lesson.id === chapter.id ? '' : `${lesson.id} `}{lesson.title}</span>
                  <span className="meta">{pages(lesson)}</span>
                  <span className="meta">{all ? `${known} of ${all} understood` : `${own.length} questions`}</span>
                </button></h2>
                {shown && (
                  <div className="inside">
                    {lesson.topics.length > 0 && <p>In this lesson: {lesson.topics.join('; ')}</p>}
                    <button className="main" disabled={busy} onClick={() => onLearn(lesson.id)}>Learn this lesson</button>
                    <AllQuestions items={own} onOpen={onOpen} />
                    {!own.length && <p className="tip">The book has no questions with answers for this lesson.</p>}
                  </div>
                )}
              </li>
            );
          })}
        </ol>
      )}
      {loose.length > 0 && (
        <section aria-label="Questions">
          {chapter.lessons.length > 0 && <h2>More questions</h2>}
          <AllQuestions items={loose} onOpen={onOpen} />
        </section>
      )}
      {chapter.review.length > 0 && (
        <details>
          <summary>For a parent: {chapter.review.length} book questions left out</summary>
          <p>These didn't match the book's answer after reading the PDF, so they aren't given to the student.</p>
          <ul>{chapter.review.map((q) => <li key={q.id}>Page {q.page}: {q.text}</li>)}</ul>
        </details>
      )}
    </main>
  );
}

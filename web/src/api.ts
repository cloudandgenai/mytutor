/** What a wrong line should be. `part` is the wrong piece of a = b = c, or the wrong side of an equation. */
export interface Correct {
  type: 'correct'; line: number; part: number; equation: boolean; fixed: string; right: boolean[]; // for each written term
}
export type Action =
  | Correct
  | { type: 'write'; latex: string; tone: 'plain' | 'hint' | 'good' | 'bad' }
  | { type: 'area'; rows: string[]; columns: string[]; cells: string[][]; shaded: [number, number][] }
  | { type: 'note'; text: string }
  | { type: 'mark'; line: number; tone: 'good' | 'bad' | 'hint' }
  | { type: 'lines'; lines: string[] }
  | { type: 'clear' };

export interface Beat { say: string; show: string; board: Action[] }
export interface Question { id: string; text: string; start: string; kind: string; page: string }
export type Status = 'new' | 'needs_help' | 'with_help' | 'alone' | 'understood' | 'mastered';
export interface ListedQuestion extends Question { status: Status; trust: string; lesson: string }
export interface LessonInfo { id: string; title: string; first: number; last: number; topics: string[] }
export interface Chapter {
  id: string; title: string; reading: boolean; lessons: LessonInfo[]; questions: ListedQuestion[]; review: Question[];
}
/** A book page with sentences to read, or an example when `page` is empty. */
export interface Step { page: string; position: number; beats: Beat[] }
export interface Answer { beats: Beat[]; choices: string[]; notice: string }
export interface Added { id: string; lessons: number; questions: number; flagged: number }
export interface Turn {
  session: { id: string; stage: 'working' | 'oral' | 'discuss' | 'done'; lines: string[]; status: Status; question: Question };
  beats: Beat[];
  choices: string[];
  notice: string;
}
export interface ReadLine { text: string; sure: boolean; picture: string }
export interface PhotoReading { lines: ReadLine[]; skipped: number }
export interface SpeechConfig {
  listen_model: string; listen_dtype: string; voice: 'browser' | 'kokoro'; kokoro_voice: string; rate: number; max_seconds: number;
}
export interface AppStatus {
  engines: { tutor: string; photo: string }; photo_ready: boolean; listen_ready: boolean; speech: SpeechConfig;
}

async function call<T>(path: string, body?: object | FormData): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, body && {
      method: 'POST',
      ...(body instanceof FormData ? { body } : { body: JSON.stringify(body), headers: { 'Content-Type': 'application/json' } }),
    });
  } catch {
    throw new Error("I can't reach MyTutor. Check that it is still running on the computer.");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(typeof data?.detail === 'string' ? data.detail : 'Something went wrong. Please try again.');
  }
  return data as T;
}

function form(fields: Record<string, string | Blob>): FormData {
  const data = new FormData();
  for (const [name, value] of Object.entries(fields)) data.append(name, value);
  return data;
}

export const pageUrl = (chapter: string, position: number) => `/api/chapters/${chapter}/pages/${position}`;

export const api = {
  status: () => call<AppStatus>('/status'),
  chapters: () => call<Chapter[]>('/chapters'),
  importBook: (file: File, chapter: string) => call<Added[]>('/books', form({ file, chapter })),
  learn: (chapter: string, lesson: string) => call<Step[]>(`/chapters/${chapter}/lessons/${lesson}`),
  ask: (chapter: string, lesson: string, text: string, position: number, sentence: number) =>
    call<Answer>(`/chapters/${chapter}/lessons/${lesson}/ask`, { text, position, sentence }),
  start: (question_id: string) => call<Turn>('/sessions', { question_id }),
  photo: (id: string, file: Blob) => call<PhotoReading>(`/sessions/${id}/photo`, form({ file })),
  work: (id: string, lines: string[]) => call<Turn>(`/sessions/${id}/work`, { lines }),
  say: (id: string, text: string) => call<Turn>(`/sessions/${id}/say`, { text }),
};
export type Api = typeof api;

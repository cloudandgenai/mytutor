import { vi } from 'vitest';
import type { Api, AppStatus, Beat, Chapter, ListedQuestion, Step, Turn } from '../src/api';

export const beat = (show: string, board: Beat['board'] = []): Beat => ({ say: `say ${show}`, show, board });
export const question = { id: 'q1', text: 'Expand (a + b)^2', start: '(a + b)^2', kind: 'expand', page: '' };
export const turn = (beats: Beat[] = [beat('Hello')], more: Partial<Turn['session']> = {}, rest: Partial<Turn> = {}): Turn => ({
  session: { id: 's1', stage: 'working', lines: [], status: 'new', question, ...more }, beats, choices: [], notice: '', ...rest,
});
export const listed = (more: Partial<ListedQuestion>): ListedQuestion => ({ ...question, status: 'new', trust: 'practice', lesson: '6.1', ...more });
export const chapter: Chapter = {
  id: '6', title: 'We Distribute', reading: false,
  lessons: [{ id: '6.1', title: 'Some Properties', first: 136, last: 144, topics: ['Increments', 'Fast'] }, { id: '6.2', title: 'Mistakes', first: 150, last: 150, topics: [] }],
  questions: [listed({}), listed({ id: 'q2', trust: 'verified', page: '142', status: 'understood' }),
    listed({ id: 'q3', trust: 'discuss', text: 'Why?', start: '', lesson: '6.2' }), listed({ id: 'q5', text: 'Expand 3(x + 2)', start: '3(x + 2)', lesson: '' })],
  review: [{ ...question, id: 'q4', page: '150' }],
};
export const steps: Step[] = [
  { page: '136', position: 1, beats: [beat('One.'), beat('Two.')] }, { page: '137', position: 2, beats: [] },
  { page: '', position: 0, beats: [beat('Watch', [{ type: 'clear' }, { type: 'write', latex: 'x^2', tone: 'plain' }]), beat('Then', [{ type: 'write', latex: 'x+7', tone: 'plain' }])] },
];
export const status: AppStatus = {
  engines: { tutor: 'offline', photo: 'offline' }, photo_ready: true, listen_ready: true,
  speech: { listen_model: 'm', listen_dtype: 'q8', voice: 'browser', kokoro_voice: 'v', rate: 1, max_seconds: 5 },
};
export const fakeApi = (more: Partial<Api> = {}): Api => ({
  status: vi.fn(async () => status), chapters: vi.fn(async () => [chapter]), importBook: vi.fn(async () => [{ id: '7', lessons: 2, questions: 3, flagged: 0 }]),
  learn: vi.fn(async () => steps), ask: vi.fn(async () => ({ beats: [beat('Because $a^2$'), beat('More')], choices: ['Give me an example'], notice: '' })),
  start: vi.fn(async () => turn()), photo: vi.fn(async () => ({ lines: [], skipped: 0 })), work: vi.fn(async () => turn()), say: vi.fn(async () => turn()), ...more,
});

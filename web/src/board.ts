import type { Action, Correct } from './api';

export type Drawing = Extract<Action, { type: 'write' | 'area' | 'note' }>;
export type Tone = 'good' | 'bad' | 'hint';
export interface Stage { board: Drawing[]; marks: Record<number, Tone>; fixes: Record<number, Correct> }
export const blank: Stage = { board: [], marks: {}, fixes: {} };

const KEEP = 12;

/** What the board and the marks on the student's lines look like after Diya draws. */
export function draw(stage: Stage, actions: Action[]): Stage {
  let { board, marks, fixes } = stage;
  for (const action of actions) {
    if (action.type === 'clear') board = [];
    else if (action.type === 'lines') [marks, fixes] = [{}, {}];
    else if (action.type === 'correct') fixes = { ...fixes, [action.line]: action };
    else if (action.type === 'mark') marks = { ...marks, [action.line]: action.tone };
    else board = [...board, action].slice(-KEEP);
  }
  return { board, marks, fixes };
}

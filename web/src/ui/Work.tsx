import { useRef, type ReactNode } from 'react';
import { flushSync } from 'react-dom';
import type { Correct, ReadLine } from '../api';
import type { Tone } from '../board';
import { pastedMaths } from '../copy';
import { preview } from '../maths';
import { wrongSpans, type Span } from '../spans';
import { Maths } from './Maths';
import { Waiting } from './Waiting';

interface Props {
  text: string; read: ReadLine[]; marks: Record<number, Tone>; fixes: Record<number, Correct>; letters: string[];
  busy: boolean; waiting: string; skipped: number;
  onChange(text: string): void; onCheck(): void; onCamera(): void;
}

const LABEL: Record<Tone, string> = { good: 'Right', bad: 'Mistake here', hint: "I can't read this line" };

/** The typed line with the wrong pieces wrapped, drawn exactly under the text box. */
function Underlined({ line, spans }: { line: string; spans: Span[] }) {
  const out: ReactNode[] = [];
  let at = 0;
  for (const { from, to } of spans) {
    out.push(line.slice(at, from), <mark key={from}>{line.slice(from, to)}</mark>);
    at = to;
  }
  return <>{out}{line.slice(at)}</>;
}

/** For an equation the server names the wrong side; both sides are single pieces there. */
const spansOf = (line: string, fix: Correct | undefined, equation: boolean): Span[] =>
  fix ? wrongSpans(line, fix.part, equation ? [] : fix.right) : [];

export function Work({ text, read, marks, fixes, letters, busy, waiting, skipped, onChange, onCheck, onCamera }: Props) {
  const area = useRef<HTMLTextAreaElement>(null);
  const lines = text.split('\n');
  const steps = lines.flatMap((line, i) => (line.trim() ? [{ line, i }] : []));
  const step = new Map(steps.map(({ i }, n) => [i, n])); // marks count written lines, not empty ones
  const checked = Object.keys(marks).length > 0;
  const pictures = read.length === steps.length ? read : [];
  const unread = lines.some((l) => l.trim() === '?');

  const replace = (from: number, to: number, add: string) => {
    const box = area.current!;
    flushSync(() => onChange(box.value.slice(0, from) + add + box.value.slice(to)));
    box.focus();
    box.setSelectionRange(from + add.length, from + add.length);
  };
  const press = (key: string) => {
    const { selectionStart: from, selectionEnd: to, value } = area.current!;
    if (key === '⌫') return replace(from === to ? Math.max(0, from - 1) : from, to, '');
    const bare = key.startsWith('^') && !/[\w)][ \t]*$/.test(value.slice(0, from)); // nothing to raise yet
    replace(from, to, bare ? `${letters[0] ?? ''}${key}` : key);
  };
  const ready = !busy && !unread && steps.length > 0;

  return (
    <section className="work" aria-label="Your work">
      <header className="row">
        <h2>Your work</h2>
        <button className="main" onClick={onCamera} disabled={busy}>Show my notebook</button>
      </header>
      {waiting && <Waiting>{waiting}</Waiting>}
      {skipped > 0 && <p className="tip">I skipped {skipped} {skipped === 1 ? 'line' : 'lines'} that looked like words or drawings. If a step is missing, add it here.</p>}
      <div className="editor">
        <div className="under" aria-hidden="true">
          {lines.map((line, i) => {
            const n = step.get(i);
            return (
              <div key={i} className={n === undefined ? '' : marks[n] ?? ''}>
                <Underlined line={line} spans={n === undefined ? [] : spansOf(line, fixes[n], fixes[n]?.equation)} />{'\u200b'}
              </div>
            );
          })}
        </div>
        <textarea ref={area} value={text} aria-label="Your steps" maxLength={4000} spellCheck={false} autoCapitalize="off" autoComplete="off"
          placeholder={'Write one step on each line\nPress Enter for the next step'} onChange={(e) => onChange(e.target.value)}
          onPaste={(e) => {
            const maths = pastedMaths(e.clipboardData);
            if (maths === null) return;
            e.preventDefault();
            replace(e.currentTarget.selectionStart, e.currentTarget.selectionEnd, maths);
          }}
          onKeyDown={(e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && ready) onCheck(); }} />
      </div>
      <div className="keypad" role="group" aria-label="Maths keys">
        {[...letters, '^2', '^', '+', '-', '×', '/', '(', ')', '=', '⌫'].map((key) => (
          <button key={key} aria-label={key === '⌫' ? 'Delete' : key === '^2' ? 'squared' : key === '^' ? 'power' : key}
            onPointerDown={(e) => e.preventDefault()} onClick={() => press(key)}>
            {key === '^2' ? <>x²</> : key === '^' ? <>xⁿ</> : key}
          </button>
        ))}
      </div>
      {unread && <p className="tip">I couldn't read the lines marked ?. Type what you wrote there.</p>}
      <button className="main check" disabled={!ready} onClick={onCheck}>
        {pictures.length > 0 && !checked ? 'This matches my notebook. Check it' : 'Check my work'}
      </button>
      {steps.length > 0 && (
        <div className="seen">
          <h3>{checked ? 'Your steps, checked' : 'How I read it'}</h3>
          <ol>
            {steps.map(({ line, i }, n) => {
              const tone = marks[n];
              const fix = fixes[n];
              const photo = pictures[n];
              return (
                <li key={i} className={tone ?? (photo && !photo.sure ? 'unsure' : '')}>
                  {photo?.picture && <img src={photo.picture} alt={`Line ${n + 1} from your photo`} />}
                  <div className="row">
                    <span className="sum"><Maths latex={preview(line)} /></span>
                    <span className="verdict">{tone ? LABEL[tone] : checked ? 'Not checked yet' : photo && !photo.sure ? 'Is this right?' : ''}</span>
                  </div>
                  {fix && <div className="fix"><span>Should be</span> <Maths latex={fix.fixed} /></div>}
                </li>
              );
            })}
          </ol>
        </div>
      )}
    </section>
  );
}

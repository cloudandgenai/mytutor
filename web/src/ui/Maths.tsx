import katex from 'katex';
import { memo } from 'react';

/** Maths only. KaTeX escapes its input, so its HTML is safe to insert. */
export const Maths = memo(({ latex }: { latex: string }) => (
  <span dangerouslySetInnerHTML={{ __html: katex.renderToString(latex, { throwOnError: false }) }} />
));

/** A sentence with $maths$ in it. */
export function Text({ children }: { children: string }) {
  return <>{children.split('$').map((part, i) => (i % 2 ? <Maths key={i} latex={part} /> : part))}</>;
}

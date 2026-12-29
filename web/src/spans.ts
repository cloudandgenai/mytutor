export interface Span { from: number; to: number }
export interface Part extends Span { terms: Span[] }

/** Where the terms sit in a typed line, so a mistake can be underlined in place. */
export function partsOf(line: string): Part[] {
  const parts: Part[] = [];
  let depth = 0;
  let term = 0;
  let terms: Span[] = [];
  const close = (at: number) => {
    const raw = line.slice(term, at);
    const from = term + raw.length - raw.trimStart().length;
    if (raw.trim()) terms.push({ from, to: from + raw.trim().length });
    term = at;
  };
  const end = (at: number) => {
    close(at);
    if (terms.length) parts.push({ from: terms[0].from, to: terms[terms.length - 1].to, terms });
    terms = [];
    term = at + 1;
  };
  for (let i = 0; i < line.length; i++) {
    if ('({'.includes(line[i])) depth++;
    else if (')}'.includes(line[i])) depth--;
    else if (depth === 0 && line[i] === '=') end(i);
    else if (depth === 0 && /[+\-−–]/.test(line[i]) && /[\w)}²³]/.test(line.slice(term, i).trimEnd().slice(-1))) close(i);
  }
  end(line.length);
  return parts;
}

/** The pieces to underline: the wrong terms, or the whole part when something is missing or terms can't be matched. */
export function wrongSpans(line: string, part: number, right: boolean[]): Span[] {
  const parts = partsOf(line);
  const found = parts[part];
  if (!found) return parts.length ? [{ from: parts[0].from, to: parts[parts.length - 1].to }] : [];
  const wrong = found.terms.length === right.length ? found.terms.filter((_, i) => !right[i]) : [];
  return wrong.length ? wrong : [found];
}

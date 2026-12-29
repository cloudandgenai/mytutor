/** Copied formulas carry hidden duplicates (50² becomes "502"). These give plain typed maths instead. */

export function plainMaths(tex: string): string {
  return tex
    .replace(/\\(left|right|,|;|!)/g, '')
    .replace(/\\d?frac\{([^{}]*)\}\{([^{}]*)\}/g, '($1)/($2)')
    .replace(/\\(times|cdot)\s*/g, '× ')
    .replace(/\^\{(\w)\}/g, '^$1')
    .replace(/\^\{([^{}]*)\}/g, '^($1)')
    .replace(/[{}]/g, '')
    .replace(/ {2,}/g, ' ')
    .trim();
}

const BLOCKS = 'p, tr, li, div, blockquote, h1, h2, h3';

/** Text of a piece of a page, with formulas as typed maths and one line per block. */
export function textOf(root: DocumentFragment | HTMLElement): string {
  for (const formula of root.querySelectorAll('.katex')) {
    const tex = formula.querySelector('annotation')?.textContent;
    if (tex) formula.replaceWith(plainMaths(tex));
  }
  for (const block of root.querySelectorAll(BLOCKS)) block.append('\n');
  return root.textContent!.replace(/[ \t]*\n\s*/g, '\n').trim();
}

/** For onCopy: whole formulas are taken even when only part of one is selected. */
export function copyMaths(event: { clipboardData: DataTransfer; preventDefault(): void }): void {
  const selection = window.getSelection();
  if (!selection?.rangeCount) return;
  const range = selection.getRangeAt(0).cloneRange();
  const formulaAt = (node: Node) => (node instanceof Element ? node : node.parentElement)?.closest('.katex');
  const [first, last] = [formulaAt(range.startContainer), formulaAt(range.endContainer)];
  if (first) range.setStartBefore(first);
  if (last) range.setEndAfter(last);
  const piece = range.cloneContents();
  if (!piece.querySelector('.katex')) return;
  event.clipboardData.setData('text/plain', textOf(piece));
  event.preventDefault();
}

/** For onPaste: formulas copied from another page, or null when the plain text is fine. */
export function pastedMaths(data: DataTransfer): string | null {
  const html = data.getData('text/html');
  return html.includes('annotation') ? textOf(new DOMParser().parseFromString(html, 'text/html').body) : null;
}

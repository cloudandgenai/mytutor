/** Typed maths such as (a+b)^2 or 3*x as LaTeX, only for the preview beside the box. */
export function preview(text: string): string {
  return text
    .replace(/[\\${}%#&_~]/g, '')
    .replace(/\^\s*\(([^()]*)\)/g, '^{$1}')
    .replace(/\^\s*(\w)/g, '^{$1}')
    .replace(/\s*[*×]\s*/g, ' \\times ')
    .replace(/\s*÷\s*/g, ' \\div ');
}

/** True when a heard sentence contains maths, so the student should check it before sending. */
export function hasMaths(text: string): boolean {
  return /\d|[+=^]|\b[b-hj-z]\b|\b(plus|minus|squared?|cubed?|equals?|times|into|zero|one|two|three|four|five|six|seven|eight|nine|ten|\w+teen|\w+ty)\b/i.test(text);
}

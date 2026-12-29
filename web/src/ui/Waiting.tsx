/** Shows that work is going on, where the student is looking. */
export function Waiting({ children }: { children: string }) {
  return <p className="waiting" role="status"><span className="spinner" aria-hidden="true" />{children}</p>;
}

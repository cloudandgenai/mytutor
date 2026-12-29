/** Calls a worker and waits for its answer. The worker replies {id, result}, {id, error} or {progress}. */
export type Ask = <T>(payload: object) => Promise<T>;

export function rpc(worker: Worker, onProgress: (percent: number) => void = () => {}): Ask {
  const waiting = new Map<number, { resolve: (v: never) => void; reject: (e: Error) => void }>();
  let next = 0;
  const failAll = () => {
    for (const w of waiting.values()) w.reject(new Error('Speech stopped working. Reload the page, or type instead.'));
    waiting.clear();
  };
  worker.onerror = failAll;
  worker.onmessage = ({ data }) => {
    if ('progress' in data) return onProgress(data.progress);
    const call = waiting.get(data.id);
    waiting.delete(data.id);
    if (data.error) call?.reject(new Error(data.error));
    else call?.resolve(data.result as never);
  };
  return (payload) => new Promise((resolve, reject) => {
    waiting.set(++next, { resolve, reject });
    worker.postMessage({ id: next, ...payload });
  });
}

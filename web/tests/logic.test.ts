import { describe, expect, it, vi } from 'vitest';
import { api, pageUrl } from '../src/api';
import katex from 'katex';
import { blank, draw } from '../src/board';
import { copyMaths, pastedMaths, plainMaths, textOf } from '../src/copy';
import { hasMaths, preview } from '../src/maths';
import { shrink } from '../src/photo';
import { wrongSpans } from '../src/spans';
import { rpc } from '../src/speech/rpc';

describe('api', () => {
  const reply = (body: unknown, ok = true) => vi.fn(async () => ({ ok, json: async () => body }) as Response);

  it('sends JSON and files', async () => {
    const fetch = reply([]);
    vi.stubGlobal('fetch', fetch);
    await api.status(); await api.chapters(); await api.start('q'); await api.say('s', 'hi'); await api.work('s', ['a']);
    await api.photo('s', new Blob(['x'])); await api.importBook(new File(['x'], 'b.pdf'), '6');
    await api.learn('6', '6.1');
    await api.ask('6', '6.1', 'why', 2, 0);
    expect(pageUrl('6', 2)).toBe('/api/chapters/6/pages/2');
    const calls = fetch.mock.calls as unknown as [string, RequestInit | undefined][];
    expect(calls.map((c) => c[0])).toEqual(['/api/status', '/api/chapters', '/api/sessions', '/api/sessions/s/say',
      '/api/sessions/s/work', '/api/sessions/s/photo', '/api/books', '/api/chapters/6/lessons/6.1', '/api/chapters/6/lessons/6.1/ask']);
    expect(calls[2][1]!.body).toBe('{"question_id":"q"}');
    expect((calls[6][1]!.body as FormData).get('chapter')).toBe('6');
  });

  it('gives messages a student can act on', async () => {
    vi.stubGlobal('fetch', reply({ detail: 'Too dark' }, false));
    await expect(api.status()).rejects.toThrow('Too dark');
    vi.stubGlobal('fetch', reply({ detail: [{}] }, false));
    await expect(api.status()).rejects.toThrow('Something went wrong');
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false, json: async () => { throw new Error('html'); } })));
    await expect(api.status()).rejects.toThrow('Something went wrong');
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError(); }));
    await expect(api.status()).rejects.toThrow("can't reach MyTutor");
  });
});

it('draws, marks, corrects, replaces lines and clears', () => {
  const write = { type: 'write', latex: 'x', tone: 'plain' } as const;
  const fix = { type: 'correct', line: 1, part: 0, equation: false, fixed: 'x', right: [true] } as const;
  let stage = draw(blank, [write, { type: 'mark', line: 1, tone: 'bad' }, { ...fix, right: [true] }]);
  expect(stage).toEqual({ board: [write], marks: { 1: 'bad' }, fixes: { 1: fix } });
  stage = draw(stage, [{ type: 'lines', lines: ['a'] }, ...Array(20).fill(write)]);
  expect(stage).toMatchObject({ marks: {}, fixes: {} });
  expect(stage.board).toHaveLength(12);
  expect(draw(stage, [{ type: 'clear' }]).board).toEqual([]);
});

describe('finding terms in a typed line', () => {
  const cut = (line: string, part: number, right: boolean[]) => wrongSpans(line, part, right).map((s) => line.slice(s.from, s.to));
  it.each([
    ['= a^2 + ab - b^2', 0, [true, false, true], ['+ ab']],
    ['(a+b)(a+b) = a^2 - 3b', 1, [true, false], ['- 3b']],
    ['-x + 2', 0, [false, true], ['-x']],
    ['2 × -3 + x', 0, [false, true], ['2 × -3']],
    ['a^2+b^2', 0, [true, true], ['a^2+b^2']],
    ['a+b', 0, [true], ['a+b']],
    ['2x = 14', 1, [], ['14']],
    [' x = 2x ', -1, [], ['x = 2x']],
    ['', 0, [], []],
  ])('%s', (line, part, right, wanted) => expect(cut(line, part, right)).toEqual(wanted));
});

describe('copying maths', () => {
  const formula = (tex: string) => katex.renderToString(tex);
  const page = (html: string) => { document.body.innerHTML = html; return document.body; };
  const clipboard = (html = '') => ({ setData: vi.fn(), getData: () => html });
  const event = (clipboardData: object) => ({ clipboardData, preventDefault: vi.fn() }) as never;

  it('gives typed maths, one line per block', () => {
    expect(plainMaths('\\frac{1}{2x} + \\left(x\\right)^{10} \\times 3^{2}')).toBe('(1)/(2x) + (x)^(10) × 3^2');
    expect(textOf(page(`<p>${formula('50^{2} - 1^{2}')}</p><p>so ${formula('2499')}</p><p><span class="katex">?</span></p>`))).toBe('50^2 - 1^2\nso 2499\n?');
  });

  it('takes whole formulas from a partly selected one', () => {
    page(`<p>${formula('50^{2}')}</p><p>${formula('7')}</p>`);
    const texts = [...document.querySelectorAll('.katex-html')];
    getSelection()!.setBaseAndExtent(texts[0].querySelector('.mord')!, 0, texts[1].querySelector('.mord')!.firstChild!, 1);
    const data = clipboard();
    copyMaths(event(data));
    expect(data.setData).toHaveBeenCalledWith('text/plain', '50^2\n7');
  });

  it('leaves ordinary text alone', () => {
    const data = clipboard();
    getSelection()!.removeAllRanges();
    copyMaths(event(data));
    getSelection()!.selectAllChildren(page('<p>hello</p>'));
    copyMaths(event(data));
    expect(data.setData).not.toHaveBeenCalled();
    expect(pastedMaths(clipboard('<b>x</b>') as never)).toBeNull();
    expect(pastedMaths(clipboard(`<p>${formula('x^{2}')}</p>`) as never)).toBe('x^2');
  });
});

it('previews typed maths', () => {
  expect(preview('(a+b)^2 * 3')).toBe('(a+b)^{2} \\times 3');
  expect(preview('x^(10) ÷ \\y')).toBe('x^{10} \\div y');
});

it.each([['I need help', false], ['a squared plus b', true], ['It is wrong', false], ['25', true], ['twenty', true], ['x', true]])(
  'knows whether %s has maths', (text, wanted) => expect(hasMaths(text)).toBe(wanted));

describe('photo', () => {
  const canvas = (blob: Blob | null) => {
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({ drawImage: vi.fn() } as never);
    vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation(function (this: HTMLCanvasElement, done) {
      size = [this.width, this.height];
      done(blob);
    });
  };
  let size: number[] = [];

  it('shrinks files and camera frames', async () => {
    canvas(new Blob(['j']));
    vi.stubGlobal('createImageBitmap', vi.fn(async () => ({ width: 3200, height: 1600 })));
    await shrink(new Blob(['x']));
    expect(size).toEqual([1600, 800]);
    const video = document.createElement('video');
    Object.defineProperties(video, { videoWidth: { value: 640 }, videoHeight: { value: 480 } });
    await shrink(video);
    expect(size).toEqual([640, 480]);
  });

  it('explains a broken file or an empty frame', async () => {
    canvas(null);
    vi.stubGlobal('createImageBitmap', vi.fn(async () => { throw new Error(); }));
    await expect(shrink(new Blob())).rejects.toThrow("can't open");
    await expect(shrink(document.createElement('video'))).rejects.toThrow('no picture');
  });
});

it('matches worker answers to calls', async () => {
  const worker = { postMessage: vi.fn() } as unknown as Worker;
  const progress = vi.fn();
  const ask = rpc(worker, progress);
  const send = (data: object) => worker.onmessage!({ data } as MessageEvent);
  const [one, two, three] = [ask({ a: 1 }), ask({}), ask({})];
  expect(worker.postMessage).toHaveBeenCalledWith({ id: 1, a: 1 });
  send({ progress: 40 });
  send({ id: 2, error: 'bad' });
  send({ id: 1, result: 'ok' });
  send({ id: 99, result: 'late' });
  send({ id: 99, error: 'late' });
  await expect(one).resolves.toBe('ok');
  await expect(two).rejects.toThrow('bad');
  expect(progress).toHaveBeenCalledWith(40);
  worker.onerror!({} as ErrorEvent);
  await expect(three).rejects.toThrow('stopped working');
  const quiet = { postMessage: vi.fn() } as unknown as Worker;
  rpc(quiet);
  quiet.onmessage!({ data: { progress: 1 } } as MessageEvent);
});

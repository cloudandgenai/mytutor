import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { StrictMode, useState } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { Beat, PhotoReading, ReadLine, Turn } from '../src/api';
import * as photo from '../src/photo';
import type { Ear } from '../src/speech/ear';
import { silent, type Voice } from '../src/speech/voice';
import { App } from '../src/ui/App';
import { Board } from '../src/ui/Board';
import { Camera } from '../src/ui/Camera';
import { Chapter } from '../src/ui/Chapter';
import { Home } from '../src/ui/Home';
import { Learn } from '../src/ui/Learn';
import { Lesson } from '../src/ui/Lesson';
import { Work } from '../src/ui/Work';
import { beat, chapter, fakeApi, listed, question, steps as lessonSteps, turn } from './helpers';

const click = (name: string | RegExp) => userEvent.click(screen.getByRole('button', { name }));
const field = (name: string) => screen.getByLabelText(name, { exact: true }) as HTMLInputElement;

const chosen = async () => { await userEvent.click(await screen.findByRole('button', { name: /Chapter 6: We Distribute/ })); };
const quietVoice = () => ({ speak: vi.fn(async () => {}), stop: vi.fn() });

describe('app', () => {
  it('goes from chapter to lesson to question, mutes, and comes back to the same lesson with fresh progress', async () => {
    const api = fakeApi();
    const voice = quietVoice();
    render(<StrictMode><App api={api} makeSpeech={() => ({ voice, ear: null })} /></StrictMode>);
    await screen.findByText(/1 of 3 understood/);
    await chosen();
    await click(/6\.1 Some Properties/);
    expect(screen.getByText('In this lesson: Increments; Fast')).toBeInTheDocument();
    await click('Expand (a + b)^2, Not started');
    await screen.findByText('Hello');
    expect(voice.speak).toHaveBeenCalledTimes(1);
    await click('Sound is on');
    expect(voice.stop).toHaveBeenCalled();
    const before = vi.mocked(api.chapters).mock.calls.length;
    await click('Back to chapter');
    await waitFor(() => expect(vi.mocked(api.chapters).mock.calls.length).toBe(before + 1));
    expect(screen.getByRole('button', { name: /6\.1 Some Properties/ })).toHaveAttribute('aria-expanded', 'true');
    await click('All chapters');
    expect(screen.getByRole('heading', { name: 'Choose a chapter' })).toBeInTheDocument();
  });

  it('opens a lesson to learn and returns to its questions', async () => {
    const api = fakeApi();
    render(<App api={api} makeSpeech={() => ({ voice: quietVoice(), ear: null })} />);
    await chosen();
    await click(/6\.1 Some Properties/);
    await click('Learn this lesson');
    await screen.findByText('Book page 136, step 1 of 3');
    expect(api.learn).toHaveBeenCalledWith('6', '6.1');
    await click('Back to chapter');
    expect(screen.getByRole('button', { name: 'Learn this lesson' })).toBeEnabled();
  });

  it('looks again while the lessons are being found', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const chapters = vi.fn().mockResolvedValueOnce([{ ...chapter, reading: true, lessons: [] }]).mockResolvedValue([chapter]);
    render(<App api={fakeApi({ chapters })} makeSpeech={() => ({ voice: silent, ear: null })} />);
    await act(async () => { await vi.advanceTimersByTimeAsync(10); });
    fireEvent.click(screen.getByRole('button', { name: /Chapter 6/ }));
    expect(screen.getByRole('status')).toHaveTextContent('Finding the lessons');
    await act(async () => { await vi.advanceTimersByTimeAsync(4100); });
    expect(screen.getByRole('button', { name: /6\.1/ })).toBeInTheDocument();
    vi.useRealTimers();
  });

  it('shows why it cannot start', async () => {
    render(<App api={fakeApi({ status: async () => { throw new Error('Not running'); } })} makeSpeech={vi.fn()} />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Not running');
  });
});

describe('home', () => {
  it('imports a chapter and reports what was found', async () => {
    const api = fakeApi();
    render(<Home api={api} chapters={[chapter, { ...chapter, id: '7', lessons: [], questions: [listed({ start: '' })] }]} onChapter={vi.fn()} onImported={async () => {}} />);
    expect(screen.getByText('1 question')).toBeInTheDocument();
    const input = screen.getByLabelText('Choose the PDF');
    fireEvent.change(input, { target: { files: [] } });
    await userEvent.upload(input, new File(['%PDF'], 'ch7.pdf', { type: 'application/pdf' }));
    await click('Add chapter');
    await screen.findByText('Chapter 7 added: 2 lessons, 3 questions.');
    expect(vi.mocked(api.importBook).mock.calls[0][1]).toBe('');
    fireEvent.change(screen.getByLabelText(/Chapter number/), { target: { value: '7' } });
    vi.mocked(api.importBook).mockResolvedValueOnce([{ id: '7', lessons: 1, questions: 1, flagged: 2 }]);
    await click('Add chapter');
    await screen.findByText(/1 lesson, 1 question. 2 need a parent/);
    expect(vi.mocked(api.importBook).mock.calls[1][1]).toBe('7');
    vi.mocked(api.importBook).mockRejectedValueOnce(new Error('Damaged'));
    await click('Add chapter');
    await screen.findByText('Damaged');
  });
});

describe('chapter', () => {
  const show = (more: Partial<Parameters<typeof Chapter>[0]> = {}) => {
    const props = { chapter, open: '', busy: false, onToggle: vi.fn(), onLearn: vi.fn(), onOpen: vi.fn(), onLeave: vi.fn(), ...more };
    render(<Chapter {...props} />);
    return props;
  };

  it('lists lessons, questions without a lesson, and what a parent should see', async () => {
    const { onToggle, onOpen } = show({ open: '6.2' });
    expect(screen.getByText('Pages 136 to 144')).toBeInTheDocument();
    expect(screen.getByText('Page 150')).toBeInTheDocument();
    expect(screen.getByText('Explain in your own words')).toBeInTheDocument();
    expect(screen.getByText(/1 book questions left out/)).toBeInTheDocument();
    await click(/6\.2 Mistakes/);
    expect(onToggle).toHaveBeenCalledWith('');
    await click('Expand 3(x + 2), Not started');
    expect(onOpen).toHaveBeenCalledWith('q5');
  });

  it('works for a chapter without lessons, and for a lesson without questions', () => {
    show({ chapter: { ...chapter, lessons: [], review: [], questions: [listed({ lesson: '', trust: 'discuss', start: '', status: 'alone' })] } });
    expect(screen.queryByText('More questions')).toBeNull();
    expect(screen.getByText('Done alone')).toBeInTheDocument();
    show({ open: '6', chapter: { ...chapter, lessons: [{ ...chapter.lessons[1], id: '6' }], questions: [] } });
    expect(screen.getByText(/no questions with answers/)).toBeInTheDocument();
  });
});

describe('learn', () => {
  const show = (more: Partial<Parameters<typeof Learn>[0]> = {}) => {
    const props = { api: fakeApi(), chapter: '6', lesson: chapter.lessons[0], ear: null, loading: null, steps: lessonSteps, voice: quietVoice() as Voice, muted: false, onDone: vi.fn(), ...more };
    return { ...props, view: render(<Learn {...props} />) };
  };

  it('reads each page, then draws the example line by line', async () => {
    let next = () => {};
    const speak = vi.fn((_: string) => new Promise<void>((r) => { next = r; }));
    const { onDone } = show({ voice: { speak, stop: vi.fn() } });
    expect(speak).toHaveBeenLastCalledWith('say One.');
    await act(async () => next());
    expect(screen.getByRole('button', { name: 'Two.' })).toHaveAttribute('aria-current', 'true');
    await act(async () => next());
    await click('Read to me');
    await click('Stop reading');
    await act(async () => next()); // a sentence that ends after Stop must not start the next one
    expect(speak).toHaveBeenCalledTimes(3);
    await click('Two.');
    expect(speak).toHaveBeenLastCalledWith('say Two.');
    await click('Next');
    expect(screen.getByText(/mostly pictures/)).toBeInTheDocument();
    await click('Next');
    const lines = () => screen.getByLabelText("Diya's board").querySelectorAll('.written').length;
    expect(lines()).toBe(1);
    await act(async () => next());
    expect(lines()).toBe(2);
    await click('Previous');
    await click('Next');
    await click('Try the questions');
    expect(onDone).toHaveBeenCalled();
  });

  it('stops reading to answer, then carries on from the same sentence', async () => {
    let next = () => {};
    const speak = vi.fn((_: string) => new Promise<void>((r) => { next = r; }));
    const { api } = show({ voice: { speak, stop: vi.fn() } });
    await act(async () => next());
    await click("I don't understand this");
    expect(api.ask).toHaveBeenCalledWith('6', '6.1', "I don't understand this", 1, 1);
    expect(screen.getByRole('log')).toHaveTextContent(/understand this.*Because.*More/);
    expect(speak).toHaveBeenLastCalledWith('say Because $a^2$');
    await act(async () => next());
    expect(speak).toHaveBeenLastCalledWith('say More');
    await click('Carry on reading');
    expect(speak).toHaveBeenLastCalledWith('say Two.');
  });

  it('answers in writing when muted, and shows problems and notices', async () => {
    const api = fakeApi({ ask: vi.fn().mockRejectedValueOnce(new Error('Not running')).mockResolvedValue({ beats: [beat('Yes')], choices: [], notice: 'Offline wording' }) });
    const { voice } = show({ api, muted: true });
    await click('Give me an example');
    expect(await screen.findByRole('alert')).toHaveTextContent('Not running');
    await userEvent.type(screen.getByPlaceholderText('Ask about this page'), 'why{Enter}');
    await screen.findByText('Yes');
    expect(api.ask).toHaveBeenLastCalledWith('6', '6.1', 'why', 1, -1);
    expect(screen.queryByRole('alert')).toBeNull();
    expect(screen.getByText('Offline wording')).toBeInTheDocument();
    expect(voice.speak).not.toHaveBeenCalled();
  });

  it('stays silent when muted, enlarges the page, and copes with a missing picture', async () => {
    const { voice } = show({ muted: true });
    expect(voice.speak).not.toHaveBeenCalled();
    expect(screen.getByText(/Turn the sound on/)).toBeInTheDocument();
    await click('Larger page');
    await click('Smaller page');
    fireEvent.error(screen.getByAltText('Page 136 of the book'));
    expect(screen.getByText(/Open page 136 in your book/)).toBeInTheDocument();
  });
});

it('draws every kind of board item', () => {
  render(<Board items={[{ type: 'write', latex: 'x^2', tone: 'good' }, { type: 'note', text: 'From the book' },
    { type: 'area', rows: ['a'], columns: ['a', 'b'], cells: [['a^2', '?']], shaded: [[0, 1]] }]} />);
  expect(screen.getByText('From the book')).toBeInTheDocument();
  expect(screen.getByRole('table').querySelectorAll('td.shaded')).toHaveLength(1);
});

const steps = () => screen.getByLabelText('Your steps') as HTMLTextAreaElement;

describe('written work', () => {
  const props = { read: [] as ReadLine[], marks: {}, fixes: {}, letters: ['a'], busy: false, waiting: '', skipped: 0, onCheck: vi.fn(), onCamera: vi.fn() };
  const Bench = ({ start = '', ...more }: { start?: string } & Partial<Parameters<typeof Work>[0]>) => {
    const [text, setText] = useState(start);
    return <Work {...props} text={text} onChange={setText} {...more} />;
  };

  it('types with the keypad at the cursor', async () => {
    render(<Bench />);
    expect(screen.getByRole('button', { name: 'Check my work' })).toBeDisabled();
    fireEvent.pointerDown(screen.getByRole('button', { name: 'a' }));
    for (const key of ['squared', '+', 'power']) await click(key);
    expect(steps()).toHaveValue('a^2+a^');
    await click('Delete');
    await click('Delete');
    steps().setSelectionRange(0, 3);
    await click('Delete');
    expect(steps()).toHaveValue('+');
  });

  it('leaves the power key as it is when the question has no letter', async () => {
    render(<Bench letters={[]} />);
    await click('squared');
    expect(steps()).toHaveValue('^2');
  });

  it('takes many lines, shows how it reads them, and checks with Ctrl+Enter', async () => {
    const check = vi.fn();
    render(<Bench onCheck={check} />);
    await userEvent.type(steps(), '{Control>}{Enter}{/Control}');
    expect(check).not.toHaveBeenCalled();
    steps().focus();
    await userEvent.type(steps(), 'a+1{Enter}{Enter}a+2');
    expect(within(screen.getByRole('list')).getAllByRole('listitem')).toHaveLength(2);
    expect(screen.getByText('How I read it')).toBeInTheDocument();
    await userEvent.type(steps(), '{Meta>}{Enter}{/Meta}');
    expect(check).toHaveBeenCalledTimes(1);
  });

  it('pastes copied formulas as typed maths, and plain text as it is', () => {
    render(<Bench start="ab" />);
    steps().setSelectionRange(1, 1);
    const paste = (html: string) => fireEvent.paste(steps(), { clipboardData: { getData: () => html } });
    paste('');
    expect(steps()).toHaveValue('ab');
    paste('<p><span class="katex"><annotation>50^{2}</annotation></span></p>');
    expect(steps()).toHaveValue('a50^2b');
  });

  it('underlines the mistake in place and shows the right line', () => {
    const fix = (line: number, more = {}) => ({ type: 'correct' as const, line, part: 0, equation: false, fixed: '3x+6', right: [true, false], ...more });
    const view = render(<Bench start={'3x\n\n3x + 2\n7'} marks={{ 0: 'good', 1: 'bad' }} fixes={{ 1: fix(1) }} />);
    expect(view.container.querySelector('mark')).toHaveTextContent('+ 2');
    expect(view.container.querySelector('.under .bad')).toHaveTextContent('3x + 2');
    for (const words of ['Right', 'Mistake here', 'Should be', 'Not checked yet', 'Your steps, checked']) expect(screen.getByText(words)).toBeInTheDocument();
    view.unmount();
    const two = render(<Bench start="2x = 14" marks={{ 0: 'bad' }} fixes={{ 0: fix(0, { part: 1, equation: true, right: [true, false] }) }} />);
    expect(two.container.querySelector('mark')).toHaveTextContent('14');
  });

  it('asks about photo lines it is unsure of', async () => {
    const read = [{ text: 'a', sure: false, picture: 'data:image/png;base64,AA' }, { text: 'b', sure: true, picture: '' }];
    const view = render(<Bench start={'a\nb'} read={read} skipped={1} />);
    expect(screen.getByAltText('Line 1 from your photo')).toBeInTheDocument();
    expect(screen.getByText('Is this right?')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /matches my notebook/ })).toBeEnabled();
    view.unmount();
    render(<Bench start={'a\n?'} read={read} skipped={2} />);
    expect(screen.getByRole('button', { name: /matches my notebook/ })).toBeDisabled();
    expect(screen.getByText(/skipped 2 lines/)).toBeInTheDocument();
  });
});

describe('camera', () => {
  const stop = vi.fn();
  const stream = { getTracks: () => [{ stop }] };
  beforeEach(() => { stop.mockClear(); });
  const media = (getUserMedia?: () => Promise<unknown>) =>
    Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: getUserMedia && { getUserMedia } });

  it('captures from the live camera and turns it off', async () => {
    media(async () => stream);
    vi.spyOn(photo, 'shrink').mockResolvedValue(new Blob(['j']));
    const got = vi.fn();
    const view = render(<Camera onPhoto={got} onClose={vi.fn()} />);
    await userEvent.click(await screen.findByRole('button', { name: 'Capture' }));
    expect(got).toHaveBeenCalled();
    view.unmount();
    expect(stop).toHaveBeenCalled();
  });

  it('offers a file when the camera is blocked, and explains a bad file', async () => {
    media(async () => { throw new Error(); });
    vi.spyOn(photo, 'shrink').mockRejectedValue(new Error("can't open"));
    render(<Camera onPhoto={vi.fn()} onClose={vi.fn()} />);
    const input = screen.getByLabelText('Take or choose a photo');
    fireEvent.change(input, { target: { files: [] } });
    await userEvent.upload(input, new File(['x'], 'a.jpg', { type: 'image/jpeg' }));
    expect(await screen.findByRole('alert')).toHaveTextContent("can't open");
  });

  it('closes a camera that opens too late, and works without one', async () => {
    let open = (_: unknown) => {};
    media(() => new Promise((r) => { open = r; }));
    render(<Camera onPhoto={vi.fn()} onClose={vi.fn()} />).unmount();
    await act(async () => open(stream));
    expect(stop).toHaveBeenCalled();
    media();
    render(<Camera onPhoto={vi.fn()} onClose={vi.fn()} />).unmount();
  });
});

describe('lesson', () => {
  const start = (more: Partial<Parameters<typeof Lesson>[0]> = {}) => {
    const props = { api: fakeApi(), first: turn(), voice: silent, muted: false, ear: null, loading: null, photoReady: true, onLeave: vi.fn(), ...more };
    return { ...props, view: render(<Lesson {...props} />) };
  };
  const log = () => within(screen.getByRole('log'));

  it('checks work, marks lines and finishes', async () => {
    const api = fakeApi({ work: vi.fn(async () => turn(
      [beat('Look', [{ type: 'mark', line: 0, tone: 'bad' }]), beat('Now $a^2$', [{ type: 'lines', lines: ['b'] }, { type: 'mark', line: 0, tone: 'good' }])],
      { stage: 'done' }, { notice: 'Offline wording' })) });
    const { onLeave } = start({ api });
    await userEvent.type(steps(), 'a+b{Enter}{Enter}c');
    await click('Check my work');
    await screen.findByText('Right');
    expect(api.work).toHaveBeenCalledWith('s1', ['a+b', 'c']);
    expect(steps()).toHaveValue('b');
    expect(screen.getByText('Offline wording')).toBeInTheDocument();
    await click('Choose another question');
    expect(onLeave).toHaveBeenCalled();
  });

  it('keeps the order when the student interrupts', async () => {
    const voice: Voice = { speak: () => new Promise(() => {}), stop: vi.fn() };
    const api = fakeApi({ say: vi.fn(async () => turn([beat('Answer')])) });
    start({ voice, api, first: turn([beat('One'), beat('Two')], {}, { choices: ['Give me a hint'] }) });
    await click('Give me a hint');
    await log().findByText('Answer');
    expect(screen.getByRole('log')).toHaveTextContent(/One.*Two.*Give me a hint.*Answer/);
  });

  it('shows every beat when muted', async () => {
    start({ muted: true, first: turn([beat('One'), beat('Two')] as Beat[]) });
    await log().findByText('Two', {}, { timeout: 2000 });
  });

  it('reads a photo, and shows a problem', async () => {
    Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: undefined });
    vi.spyOn(photo, 'shrink').mockResolvedValue(new Blob(['j']));
    const api = fakeApi({ photo: vi.fn().mockResolvedValueOnce({ lines: [{ text: 'a^2', sure: false, picture: '' }, { text: '', sure: false, picture: '' }], skipped: 0 }).mockRejectedValueOnce(new Error('Too dark')) });
    start({ api });
    for (let i = 0; i < 2; i++) {
      await click('Show my notebook');
      await userEvent.upload(screen.getByLabelText('Take or choose a photo'), new File(['x'], 'a.jpg', { type: 'image/jpeg' }));
      await waitFor(() => expect(steps()).toHaveValue('a^2\n?'));
    }
    expect(await screen.findByRole('alert')).toHaveTextContent('Too dark');
    expect(screen.getByText(/couldn't read the lines marked/)).toBeInTheDocument();
    expect(api.work).not.toHaveBeenCalled();
    await click('Show my notebook');
    await click('Cancel');
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('shows a spinner by the work while reading, and by Diya while she thinks', async () => {
    let read = (_: PhotoReading) => {};
    let answer = (_: Turn) => {};
    vi.spyOn(photo, 'shrink').mockResolvedValue(new Blob(['j']));
    const { api } = start({ api: fakeApi({ photo: () => new Promise((r) => { read = r; }), say: () => new Promise((r) => { answer = r; }) }) });
    await click('Show my notebook');
    await userEvent.upload(screen.getByLabelText('Take or choose a photo'), new File(['x'], 'a.jpg', { type: 'image/jpeg' }));
    expect(within(screen.getByLabelText('Your work')).getByRole('status')).toHaveTextContent('Reading your notebook');
    await act(async () => read({ lines: [{ text: 'a', sure: true, picture: '' }], skipped: 1 }));
    await waitFor(() => expect(api.work).toHaveBeenCalledWith('s1', ['a'])); // read clearly, so it is marked at once
    expect(screen.queryByRole('status')).toBeNull();
    expect(screen.getByText(/skipped 1 line that/)).toBeInTheDocument();
    await userEvent.type(field('Type to Diya'), 'why{Enter}');
    expect(screen.getByRole('status')).toHaveTextContent('Diya is thinking');
    await act(async () => answer(turn()));
  });

  it('explains a missing handwriting model', async () => {
    start({ photoReady: false });
    await click('Show my notebook');
    expect(screen.getByRole('alert')).toHaveTextContent("isn't installed");
  });

  it('has no work area for a discussion, and shows the page', () => {
    start({ first: turn([], { question: { ...question, text: 'Why?', start: '', page: '142' } }) });
    expect(screen.queryByLabelText('Your work')).toBeNull();
    expect(screen.getByText('Book page 142')).toBeInTheDocument();
  });

  it('handles a question without letters', () => {
    start({ first: turn([], { question: { ...question, start: '98^2' } }) });
    expect(screen.queryByRole('button', { name: 'a' })).toBeNull();
  });

  it('sends typed words but not empty ones', async () => {
    const { api } = start();
    fireEvent.submit(field('Type to Diya').form!);
    await userEvent.type(field('Type to Diya'), 'why{Enter}');
    await waitFor(() => expect(api.say).toHaveBeenCalledWith('s1', 'why'));
    expect(api.say).toHaveBeenCalledTimes(1);
  });

  describe('speaking', () => {
    const ear = (stop: () => Promise<string>): Ear & { timeUp?: () => void } => {
      const it: Ear & { timeUp?: () => void } = { start: async (up) => { it.timeUp = up; return { stop }; } };
      return it;
    };

    it('sends words at once', async () => {
      const { api } = start({ ear: ear(async () => 'I need help') });
      await click('Speak');
      await click('Stop and send');
      await waitFor(() => expect(api.say).toHaveBeenCalledWith('s1', 'I need help'));
    });

    it('lets the student check heard maths first, and stops when time is up', async () => {
      const one = ear(async () => 'a squared');
      const { api } = start({ ear: one });
      await click('Speak');
      await act(async () => { one.timeUp!(); one.timeUp!(); });
      await screen.findByText(/I heard this/);
      expect(api.say).not.toHaveBeenCalled();
      await click('Send');
      expect(api.say).toHaveBeenCalledWith('s1', 'a squared');
    });

    it.each([[null, 'Working out'], [30, 'ready, 30%'], [100, 'Working out']])('shows progress (%s)', async (loading, words) => {
      start({ ear: ear(() => new Promise(() => {})), loading });
      await click('Speak');
      await click('Stop and send');
      expect(screen.getByText(new RegExp(words))).toBeInTheDocument();
    });

    it('explains problems', async () => {
      const { view } = start({ ear: { start: async () => { throw new Error('No microphone'); } } });
      await click('Speak');
      expect(await screen.findByRole('alert')).toHaveTextContent('No microphone');
      view.unmount();
      start({ ear: ear(async () => { throw new Error('Nothing heard'); }) });
      await click('Speak');
      await click('Stop and send');
      expect(await screen.findByRole('alert')).toHaveTextContent('Nothing heard');
    });

    it('closes the microphone when the lesson closes', async () => {
      const stop = vi.fn(async () => { throw new Error(); });
      const one = start({ ear: ear(stop) });
      await click('Speak');
      one.view.unmount();
      expect(stop).toHaveBeenCalledTimes(1);

      let open = (_: { stop(): Promise<string> }) => {};
      const two = start({ ear: { start: () => new Promise((r) => { open = r; }) } });
      await click('Speak');
      two.view.unmount();
      await act(async () => open({ stop }));
      expect(stop).toHaveBeenCalledTimes(2);

      let say = (_: string) => {};
      const three = start({ ear: ear(() => new Promise((r) => { say = r; })) });
      await click('Speak');
      await click('Stop and send');
      three.view.unmount();
      await act(async () => say('hello there'));
      expect(three.api.say).not.toHaveBeenCalled();
    });
  });
});

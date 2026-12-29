import { expect, test, type Page } from '@playwright/test';

async function open(page: Page, name: RegExp) {
  await page.goto('/');
  await page.getByRole('button', { name: 'Sound is on' }).click();
  await page.getByRole('button', { name: /^Chapter 6/ }).click();
  await page.getByRole('button', { name }).first().click();
  await expect(page.getByRole('log')).toContainText(/question|Let's try/);
}
const noSideways = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);

const steps = (page: Page) => page.getByLabel('Your steps');
const check = (page: Page) => page.getByRole('button', { name: /Check/ }).click();

test('photo, a marked mistake, a correction, help and the spoken check', async ({ page }, info) => {
  await page.goto('/');
  await expect(page.getByRole('button', { name: /^Chapter 6/ })).toBeVisible();
  expect(await noSideways(page)).toBe(true);
  await page.screenshot({ path: `test-results/${info.project.name}-home.png` });
  await open(page, /^Expand \(a \+ b\)\^2/);

  await page.getByRole('button', { name: 'Show my notebook' }).click();
  await page.locator('.camera input[type=file]').setInputFiles('e2e/fixtures/notebook.jpg');
  // It isn't sure of line 2, so it asks once before marking.
  await expect(page.getByText('Is this right?')).toBeVisible({ timeout: 30_000 });
  await page.getByRole('button', { name: /matches my notebook/ }).click();
  await expect(page.getByText('Mistake here')).toBeVisible();
  await expect(steps(page)).toHaveValue('(a + b)(a + b)\n= a^2 + b^2');
  await expect(page.locator('.under mark')).toHaveText('a^2 + b^2');
  await expect(page.locator('.fix')).toContainText('Should be');
  await expect(page.getByRole('log')).toContainText(/is missing|left out/);
  await page.waitForTimeout(1200);
  await page.screenshot({ path: `test-results/${info.project.name}-marked.png`, fullPage: true });
  expect(await noSideways(page)).toBe(true);

  await page.getByRole('button', { name: 'Show me a picture' }).click();
  await expect(page.getByRole('table', { name: 'Area picture' })).toBeVisible();
  await page.getByLabel('Type to Diya').fill('2ab');
  await page.getByRole('button', { name: 'Send', exact: true }).click();
  await expect(page.getByRole('log')).toContainText('compare that with your line');

  await steps(page).fill('(a+b)(a+b)\n=a^2+2ab+');
  await expect(page.locator('.under mark')).toHaveCount(0);
  await page.getByRole('button', { name: 'squared' }).click();
  await expect(steps(page)).toHaveValue('(a+b)(a+b)\n=a^2+2ab+a^2');
  await check(page);
  await expect(page.locator('.under mark')).toHaveText('+a^2');
  await steps(page).fill('(a+b)(a+b)\n=a^2+2ab+b^2');
  await check(page);
  await expect(page.getByText('Right', { exact: true })).toHaveCount(2);
  await page.waitForTimeout(800);
  await page.screenshot({ path: `test-results/${info.project.name}-correct.png`, fullPage: true });
  await page.getByRole('button', { name: 'Back to chapter' }).click();
  await expect(page.getByRole('button', { name: /^Expand \(a \+ b\)\^2, Done with help/ })).toBeVisible();
});

test('formulas copied from the board paste as typed maths, and the underline sits under the text', async ({ page, context }, info) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write']);
  await open(page, /^Work out 98\^2/);
  await page.getByRole('button', { name: "I don't know how to start" }).click();
  await page.getByRole('button', { name: 'Show me an example' }).click();
  await expect(page.locator('.board')).toContainText('2704');
  await page.waitForTimeout(1000);
  await page.locator('.board').evaluate((board) => getSelection()!.selectAllChildren(board));
  await page.keyboard.press('Control+C');
  await steps(page).focus();
  await page.keyboard.press('Control+V');
  await expect(steps(page)).toHaveValue('52^2\n(50 + 2)^2\n50^2 + 2 × 50 × 2 + 2^2\n2500 + 200 + 4\n2704');

  await steps(page).fill('(100 - 2)^2\n10000 - 400 + 4\n\n9600 + 14 which is a rather long line, to see that wrapping keeps in step'.replace(/ which.*/, ' + 1 - 1 + 2 - 2 + 3 - 3 + 4 - 4 + 5 - 5 + 6 - 6 + 7 - 7'));
  await check(page);
  await expect(page.locator('.under mark').first()).toBeVisible();
  const [box, under] = await page.evaluate(() => ['.editor textarea', '.under'].map((q) => {
    const el = document.querySelector(q) as HTMLElement;
    return { width: el.clientWidth, text: el.scrollHeight, box: el.clientHeight, font: getComputedStyle(el).font };
  }));
  expect(box.width).toBe(under.width);
  expect(box.font).toBe(under.font);
  expect(box.text).toBeLessThanOrEqual(box.box);
  await page.screenshot({ path: `test-results/${info.project.name}-wrap.png`, fullPage: true });
});

test('the live camera opens and an empty picture gets a clear message', async ({ browser }) => {
  const context = await browser.newContext({ permissions: ['camera'] });
  const page = await context.newPage();
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = async () => {
      const canvas = document.createElement('canvas');
      [canvas.width, canvas.height] = [800, 600];
      const pen = canvas.getContext('2d')!;
      setInterval(() => { pen.fillStyle = '#eee'; pen.fillRect(0, 0, 800, 600); }, 50);
      return canvas.captureStream(20);
    };
  });
  await open(page, /^Expand 3\(x \+ 2\)/);
  await page.getByRole('button', { name: 'Show my notebook' }).click();
  await page.waitForFunction(() => (document.querySelector('video')?.videoWidth ?? 0) > 0);
  await page.getByRole('button', { name: 'Capture' }).click();
  await expect(page.getByRole('alert')).toContainText('blurred, or the page is empty');
  await context.close();
});

test('a worksheet with words and a drawing: spinner, only the maths kept, checking works', async ({ page }, info) => {
  await open(page, /^Expand 3\(x \+ 2\)/);
  await page.getByRole('button', { name: 'Show my notebook' }).click();
  await page.locator('.camera input[type=file]').setInputFiles('e2e/fixtures/worksheet.jpg');
  await expect(page.locator('.work .spinner')).toBeVisible();
  await page.screenshot({ path: `test-results/${info.project.name}-reading.png` });
  const start = Date.now();
  await expect(page.locator('.work .spinner')).toBeHidden({ timeout: 30_000 });
  console.log(info.project.name, 'read in', Date.now() - start, 'ms', await steps(page).inputValue());
  await expect(page.getByText(/I skipped \d lines? that/)).toBeVisible();
  await page.screenshot({ path: `test-results/${info.project.name}-worksheet.png`, fullPage: true });
  await steps(page).fill('3x+6');
  await check(page);
  await expect(page.getByText('Right', { exact: true })).toBeVisible();
});

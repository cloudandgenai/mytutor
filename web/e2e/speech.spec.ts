import { chromium, expect, test } from '@playwright/test';
import { resolve } from 'node:path';

for (const [file, seconds] of [['help', 3500], ['maths', 5000]] as const) {
  test(`the real speech model hears: ${file}`, async ({ baseURL }) => {
    const browser = await chromium.launch({ channel: 'chrome', args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream',
      `--use-file-for-fake-audio-capture=${resolve(`e2e/fixtures/${file}.wav`)}%noloop`] });
    const page = await browser.newPage({ baseURL });
    page.on('console', (m) => m.type() === 'error' && console.log(m.text()));
    await page.goto('/');
    expect(await page.evaluate(() => crossOriginIsolated)).toBe(true);
    await page.getByRole('button', { name: 'Sound is on' }).click();
    await page.getByRole('button', { name: /^Chapter 6/ }).click();
    await page.getByRole('button', { name: /^Expand \(a \+ b\)\^2/ }).first().click();
    await page.getByRole('button', { name: 'Speak' }).click();
    await page.waitForTimeout(seconds);
    const start = Date.now();
    await page.getByRole('button', { name: 'Stop and send' }).click();
    if (file === 'help') {
      await expect(page.locator('.messages .student')).toContainText(/stuck/i, { timeout: 45_000 });
      await expect(page.getByRole('log')).toContainText('two brackets');
    } else {
      await expect(page.getByText('I heard this')).toBeVisible({ timeout: 45_000 });
      console.log('heard:', await page.getByLabel('Type to Diya').inputValue());
      await page.getByRole('button', { name: 'Send', exact: true }).click();
      await expect(page.getByText('Right', { exact: true })).toBeVisible();
    }
    console.log(file, 'took', Date.now() - start, 'ms');
    await browser.close();
  });
}

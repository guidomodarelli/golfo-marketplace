/** @file Exercises the portable decision example without network or client-side scripting. */
import assert from 'node:assert/strict';
import { after, before, describe, test } from 'node:test';
import { chromium } from 'playwright-core';

const EXAMPLE = new URL('../assets/decision.html', import.meta.url).href;
const SCREEN_WIDTHS = [320, 1280];

describe('Explicación de menos a más', () => {
  let browser;

  before(async () => {
    browser = await chromium.launch({ executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE });
  });
  after(async () => browser?.close());

  for (const width of SCREEN_WIDTHS) {
    test(`conserva decisión, costos y evidencia al desplegar con teclado a ${width} px`, async (context) => {
      const page = await browser.newPage({
        viewport: { width, height: 850 },
        javaScriptEnabled: false,
        offline: true,
      });
      context.after(() => page.close());
      await page.goto(EXAMPLE);
      const summary = page.locator('summary');
      const detail = page.locator('details p').first();
      const main = page.getByRole('main');

      assert.equal(await detail.isVisible(), false);
      assert.equal(await main.getByRole('heading', { level: 1 }).isVisible(), true);
      assert.match(await main.innerText(), /8\s*\/10/);
      assert.match(await main.innerText(), /Probada por una persona/);
      assert.match(await main.innerText(), /Si se pierde un turno/);
      assert.match(await main.innerText(), /USD\s*0 por mes/);
      assert.match(await main.innerText(), /USD\s*15 por única vez/);
      assert.deepEqual(await main.locator('meter').evaluate(({ value, max }) => [value, max]), [8, 10]);

      await page.keyboard.press('Tab');
      assert.equal(await summary.evaluate((element) => element.matches(':focus-visible')), true);
      await page.keyboard.press('Enter');

      assert.equal(await detail.isVisible(), true);
      assert.match(await main.innerText(), /USD\s*30 por hora/);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width);
      await page.keyboard.press('Space');
      assert.equal(await detail.isVisible(), false);
      assert.equal(await summary.evaluate((element) => document.activeElement === element), true);
    });
  }
});

/**
 * The interaction recorder in a real browser: real pointer, keyboard and wheel input on pages served
 * from a routed origin, so sessionStorage and full navigations behave as in a project's dev server.
 *
 * Needs Playwright with a Chromium build (playwright-core is a devDependency; CI installs Chromium
 * with `pnpm exec playwright-core install --with-deps chromium`). PLAYWRIGHT_MODULE overrides the
 * package to load and PLAYWRIGHT_CHROMIUM_EXECUTABLE the browser binary. Without Playwright the
 * suite is skipped locally and fails in CI.
 */
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import path from 'node:path';
import { after, before, describe, test } from 'node:test';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const TESTS_DIRECTORY = path.dirname(fileURLToPath(import.meta.url));
const RECORDER_PATH = path.join(TESTS_DIRECTORY, '..', 'scripts', 'interaction-recorder.js');
const PLAYWRIGHT_CANDIDATES = [process.env.PLAYWRIGHT_MODULE, 'playwright', 'playwright-core'].filter(Boolean);
const ORIGIN = 'http://recorder.test';
const VIEWPORT = { width: 1280, height: 800 };
const SUITE_TIMEOUT_MS = 120_000;
// The «ñ» is missing from Playwright's US layout: it arrives as inserted text without a keydown, like
// the typing of most browser automation tools, and still has to count once.
const SECRET_TEXT = 'contraseña-secreta';
const INSERTED_TEXT = 'año 2026';

/** Centers of the two fixture buttons, used to compute the expected pointer travel. */
const NEAR_BUTTON_CENTER = { x: 80, y: 40 };
const FAR_BUTTON_CENTER = { x: 680, y: 440 };
const FAR_BUTTON_SIZE = 40;

const FORM_PAGE = `<!doctype html>
<html lang="es"><head><meta charset="utf-8"><title>Formulario</title>
<style>
  body { margin: 0; font: 14px sans-serif; }
  .absolute { position: absolute; }
  #near { left: 20px; top: 20px; width: 120px; height: 40px; }
  #far { left: 620px; top: 420px; width: 120px; height: 40px; }
  #name { left: 20px; top: 120px; width: 200px; height: 30px; }
  #open-dialog { left: 20px; top: 200px; width: 120px; height: 40px; }
  #go { left: 160px; top: 200px; width: 120px; height: 40px; }
  #tiny { left: 300px; top: 200px; width: 16px; height: 16px; padding: 0; }
  #next-page { left: 20px; top: 280px; }
  #close-dialog { width: 120px; height: 40px; }
  #product-card { left: 800px; top: 20px; width: 200px; height: 120px; cursor: pointer; }
  #spacer { height: 3000px; }
</style></head>
<body>
  <button id="near" class="absolute">Primero</button>
  <button id="far" class="absolute">Lejano</button>
  <input id="name" class="absolute" aria-label="Nombre">
  <button id="open-dialog" class="absolute" onclick="document.getElementById('category-dialog').showModal()">Nueva categoría</button>
  <button id="go" class="absolute" onclick="history.pushState({}, '', '/categorias')">Categorías</button>
  <button id="tiny" class="absolute" aria-label="Cerrar aviso">x</button>
  <a id="next-page" class="absolute" href="/second.html">Siguiente</a>
  <div id="product-card" class="absolute" onclick="this.dataset.opened = 'true'"><span id="product-name">Almohadón</span> <small>12 u.</small></div>
  <dialog id="category-dialog" aria-label="Nueva categoría">
    <button id="close-dialog" onclick="document.getElementById('category-dialog').close()">Cancelar</button>
  </dialog>
  <div id="spacer"></div>
</body></html>`;

const SECOND_PAGE = `<!doctype html>
<html lang="es"><head><meta charset="utf-8"><title>Segunda</title></head>
<body>
  <button id="confirm">Confirmar</button>
  <a id="back-to-form" href="/form.html">Volver al formulario</a>
</body></html>`;

const PAGES = new Map([['/form.html', FORM_PAGE], ['/second.html', SECOND_PAGE]]);

const loadPlaywright = () => {
  for (const candidate of PLAYWRIGHT_CANDIDATES) {
    try {
      return require(candidate);
    } catch (moduleError) {
      // Try the next candidate.
    }
  }
  return null;
};
const playwright = loadPlaywright();
const missingPlaywright = `Playwright not found (tried ${PLAYWRIGHT_CANDIDATES.join(', ')}); run pnpm install or set PLAYWRIGHT_MODULE`;
// In CI the browser suite is mandatory: a silent skip would hide a recorder that stopped measuring.
if (!playwright && process.env.CI) throw new Error(`interaction-recorder.browser.test.mjs: ${missingPlaywright}`);

describe('interaction recorder in a real browser', { skip: playwright ? false : missingPlaywright, timeout: SUITE_TIMEOUT_MS }, () => {
  let browser;

  /**
   * Opens a fresh tab with the recorder injected in every document it loads.
   *
   * @param {string} [pathname] Fixture page to open.
   * @returns {Promise<{page: import('playwright-core').Page, problems: string[]}>} The page and its errors.
   */
  const openPage = async (pathname = '/form.html') => {
    const context = await browser.newContext({ viewport: VIEWPORT, reducedMotion: 'reduce' });
    await context.route(`${ORIGIN}/**`, (route) => {
      const { pathname: requestedPath } = new URL(route.request().url());
      const body = PAGES.get(requestedPath);
      return body
        ? route.fulfill({ status: 200, contentType: 'text/html; charset=utf-8', body })
        : route.fulfill({ status: 404, contentType: 'text/plain', body: `No fixture for ${requestedPath}` });
    });
    await context.addInitScript({ path: RECORDER_PATH });
    const page = await context.newPage();
    const problems = [];
    page.on('pageerror', (pageError) => problems.push(String(pageError)));
    page.on('console', (message) => {
      if (message.type() === 'error' || message.type() === 'warning') problems.push(message.text());
    });
    await page.goto(`${ORIGIN}${pathname}`);
    return { page, problems };
  };

  const startRecording = (page, label) => page.evaluate((taskLabel) => window.interactionRecorder.start(taskLabel), label);
  const stopRecording = (page) => page.evaluate(() => window.interactionRecorder.stop());

  before(async () => {
    browser = await playwright.chromium.launch({ executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE || undefined });
  });

  after(async () => {
    await browser?.close();
  });

  test('measures pointer travel and the Fitts difficulty between consecutive targets', async () => {
    const { page, problems } = await openPage();
    await startRecording(page, 'distancia');
    await page.click('#near');
    await page.click('#far');
    const report = await stopRecording(page);

    const expectedDistance = Math.hypot(FAR_BUTTON_CENTER.x - NEAR_BUTTON_CENTER.x, FAR_BUTTON_CENTER.y - NEAR_BUTTON_CENTER.y);
    const expectedDifficulty = Math.log2(expectedDistance / FAR_BUTTON_SIZE + 1);
    assert.equal(report.pointerActions, 2);
    assert.ok(Math.abs(report.pointerTravelPx - expectedDistance) <= 2, `travel ${report.pointerTravelPx} ≈ ${expectedDistance}`);
    assert.ok(Math.abs(report.maxIndexOfDifficulty - expectedDifficulty) <= 0.05, `difficulty ${report.maxIndexOfDifficulty} ≈ ${expectedDifficulty}`);
    assert.deepEqual(report.steps.map((step) => step.target), ['Primero', 'Lejano']);
    assert.equal(report.recording, false);
    assert.deepEqual(problems, []);
  });

  test('counts keystrokes and hand switches without storing what was typed', async () => {
    const { page, problems } = await openPage();
    await startRecording(page, 'tipeo');
    await page.click('#name');
    await page.keyboard.type(SECRET_TEXT);
    await page.keyboard.press('Enter');
    await page.click('#near');
    const report = await stopRecording(page);

    assert.equal(report.typedCharacters, SECRET_TEXT.length);
    assert.equal(report.commandKeys, 1);
    assert.equal(report.keystrokes, SECRET_TEXT.length + 1);
    assert.equal(report.handSwitches, 2, 'pointer → keyboard → pointer');
    assert.deepEqual(report.steps.find((step) => step.kind === 'typing'), { kind: 'typing', field: 'Nombre', characters: SECRET_TEXT.length });
    const storedState = await page.evaluate(() => window.sessionStorage.getItem('interaction-recorder:state'));
    assert.ok(!JSON.stringify(report).includes(SECRET_TEXT), 'the report never carries typed text');
    assert.ok(!storedState.includes(SECRET_TEXT), 'sessionStorage never carries typed text');
    assert.deepEqual(problems, []);
  });

  test('counts text inserted without keydown events, the way browser automation tools type', async () => {
    const { page } = await openPage();
    await startRecording(page, 'texto insertado');
    await page.click('#name');
    await page.keyboard.insertText(INSERTED_TEXT);
    const report = await stopRecording(page);

    assert.equal(report.typedCharacters, INSERTED_TEXT.length);
    assert.equal(report.keystrokes, INSERTED_TEXT.length);
    assert.equal(report.handSwitches, 1);
    assert.deepEqual(report.steps.at(-1), { kind: 'typing', field: 'Nombre', characters: INSERTED_TEXT.length });
  });

  test('treats keys outside a text field as commands and keyboard activation as no pointer action', async () => {
    const { page } = await openPage();
    await page.focus('#near');
    await startRecording(page, 'teclado');
    await page.keyboard.press('Control+k');
    await page.keyboard.press('n');
    await page.keyboard.press('Space');
    await page.keyboard.press('Enter');
    const report = await stopRecording(page);

    assert.equal(report.pointerActions, 0);
    assert.deepEqual(report.steps.map((step) => step.key), ['Control+k', 'n', 'Space', 'Enter']);
    assert.equal(report.commandKeys, 4);
    assert.equal(report.typedCharacters, 0);
  });

  test('detects opened layers, in-page screen changes and targets under 24 px', async () => {
    const { page } = await openPage();
    await startRecording(page, 'capas');
    await page.click('#open-dialog');
    await page.click('#close-dialog');
    await page.click('#go');
    await page.click('#tiny');
    await page.click('#product-name');
    await page.mouse.click(1000, 700);
    const report = await stopRecording(page);

    assert.equal(report.layersOpened, 1);
    assert.equal(report.screenChanges, 1);
    assert.deepEqual(report.screensVisited, ['/form.html', '/categorias']);
    assert.deepEqual(report.smallTargets, ['Cerrar aviso']);
    const cardClick = report.steps.at(-2);
    assert.equal(cardClick.target, 'Almohadón 12 u.', 'a clickable card without a role is measured as a whole');
    assert.equal(cardClick.targetSizePx, 120);
    const backgroundClick = report.steps.at(-1);
    assert.equal(backgroundClick.target, 'fondo de la página');
    assert.ok(backgroundClick.distancePx > 0);
    assert.equal(backgroundClick.indexOfDifficulty, undefined, 'a click on the background has no Fitts difficulty');
  });

  test('keeps recording across full navigations and reports the screens visited twice', async () => {
    const { page } = await openPage();
    await startRecording(page, 'ida y vuelta');
    await page.click('#near');
    await Promise.all([page.waitForURL('**/second.html'), page.click('#next-page')]);
    await page.click('#confirm');
    await Promise.all([page.waitForURL('**/form.html'), page.click('#back-to-form')]);
    await page.click('#near');
    const report = await stopRecording(page);

    assert.equal(report.pointerActions, 5);
    assert.equal(report.screenChanges, 2);
    assert.deepEqual(report.screensVisited, ['/form.html', '/second.html', '/form.html']);
    assert.deepEqual(report.revisitedScreens, ['/form.html']);
  });

  test('groups a burst of wheel scrolling into one gesture and counts its pixels', async () => {
    const { page } = await openPage();
    await startRecording(page, 'scroll');
    await page.mouse.move(400, 400);
    await page.mouse.wheel(0, 600);
    await page.waitForFunction(() => window.scrollY >= 600);
    const report = await stopRecording(page);

    assert.equal(report.scrollGestures, 1);
    assert.ok(report.scrolledPx >= 600, `scrolled ${report.scrolledPx} px`);
  });

  test('estimates physical time with the KLM operators and compares two reports', async () => {
    const { page } = await openPage();
    await startRecording(page, 'antes');
    await page.click('#near');
    await page.click('#far');
    await page.click('#name');
    await page.keyboard.type('abc');
    const before = await stopRecording(page);
    await startRecording(page, 'después');
    await page.click('#name');
    await page.keyboard.type('abc');
    const afterReport = await stopRecording(page);
    const comparison = await page.evaluate(
      ([beforeReport, candidateReport]) => window.interactionRecorder.compare(beforeReport, candidateReport),
      [before, afterReport],
    );

    // 3 pointer actions × (1.1 + 0.2) + 3 keystrokes × 0.28 + 1 hand switch × 0.4
    assert.equal(before.estimatedPhysicalSeconds, 5.1);
    assert.equal(before.mentalOperatorsIncluded, false);
    assert.deepEqual(comparison.pointerActions, { before: 3, after: 1, delta: -2 });
    assert.ok(comparison.pointerTravelPx.delta < 0);
  });

  test('evaluating the script twice in the same document does not double count', async () => {
    const { page } = await openPage();
    await page.addScriptTag({ path: RECORDER_PATH });
    await startRecording(page, 'idempotente');
    await page.click('#near');
    const report = await stopRecording(page);

    assert.equal(report.pointerActions, 1);
  });
});

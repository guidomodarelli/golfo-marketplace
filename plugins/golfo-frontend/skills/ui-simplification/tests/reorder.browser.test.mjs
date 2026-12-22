/**
 * El componente assets/reorder.js en un navegador real, porque jsdom no implementa el arrastre nativo.
 * Usa Playwright y Chromium igual que interaction-recorder.browser.test.mjs: se omite en local si faltan y falla en CI.
 */
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { after, before, describe, test } from 'node:test';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const REORDER_PATH = fileURLToPath(new URL('../assets/reorder.js', import.meta.url));
const TESTS_DIRECTORY = fileURLToPath(new URL('.', import.meta.url));
const ITEM_SIZE = 40;
const NEAR_START = { x: 3, y: 3 };
const NEAR_END = { x: ITEM_SIZE - 3, y: ITEM_SIZE - 3 };

/** Página con una lista ordenable `abcd` y otra lista ajena con el ítem `x`. */
const FIXTURE = `
  import { bindReorderItem, bindReorderList, moveItemBy } from ${JSON.stringify(REORDER_PATH)};
  window.mountList = (axis) => {
    let ids = ['a', 'b', 'c', 'd'];
    let cleanups = [];
    window.moves = 0;
    const list = document.querySelector('#list');
    list.style.display = axis === 'horizontal' ? 'flex' : 'block';
    const getIds = () => ids;
    const render = () => {
      cleanups.forEach((cleanup) => cleanup());
      list.innerHTML = ids.map((id) => '<li id="' + id + '">' + id + '</li>').join('');
      cleanups = ids.map((id) => bindReorderItem({ element: document.getElementById(id), id, kind: 'letters', axis }));
    };
    const onMove = (from, to) => {
      const next = [...ids];
      next.splice(to, 0, ...next.splice(from, 1));
      ids = next;
      window.moves += 1;
      render();
    };
    render();
    bindReorderItem({ element: document.querySelector('#x'), id: 'x', kind: 'others', axis });
    const stopList = bindReorderList({ kind: 'letters', axis, getIds, onMove });
    window.order = () => ids.join('');
    window.moveBy = (id, offset) => moveItemBy({ id, offset, getIds, onMove });
    window.unmount = () => { cleanups.forEach((cleanup) => cleanup()); stopList(); };
  };`;
const PAGE = `<!doctype html><style>
  * { margin: 0; padding: 0; } li { list-style: none; width: ${ITEM_SIZE}px; height: ${ITEM_SIZE}px; }
  #x, #outside { position: absolute; left: 400px; width: 80px; height: 40px; } #x { top: 0; } #outside { top: 300px; }
</style><ul id="list"></ul><div id="x">x</div><div id="outside">afuera</div>`;

/** Carga un paquete o devuelve null; en CI su falta es un error, para que la suite no se omita en silencio. */
const load = (names) => {
  for (const name of names.filter(Boolean)) {
    try {
      return require(name);
    } catch (error) {
      if (error.code !== 'MODULE_NOT_FOUND') throw error;
    }
  }
  if (process.env.CI) throw new Error(`reorder.browser.test.mjs: falta ${names.filter(Boolean).join(' o ')}; correr pnpm install`);
  return null;
};
const playwright = load([process.env.PLAYWRIGHT_MODULE, 'playwright', 'playwright-core']);
const esbuild = load(['esbuild']);
const skip = playwright && esbuild ? false : 'Faltan Playwright o esbuild; correr pnpm install';

describe('ordenar arrastrando en un navegador real', { skip, timeout: 120_000 }, () => {
  let browser;
  let bundle;

  before(async () => {
    const { outputFiles } = await esbuild.build({
      stdin: { contents: FIXTURE, resolveDir: TESTS_DIRECTORY }, bundle: true, write: false, format: 'iife',
      define: { 'process.env.NODE_ENV': '"production"' },
    });
    bundle = outputFiles[0].text;
    browser = await playwright.chromium.launch({ executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE || undefined });
  });
  after(() => browser?.close());

  /** Abre la lista y devuelve cómo arrastrar y leer el orden. */
  const openList = async (context, axis = 'vertical') => {
    const page = await browser.newPage();
    context.after(() => page.close());
    await page.setContent(PAGE);
    await page.addScriptTag({ content: bundle });
    await page.evaluate((value) => window.mountList(value), axis);
    const order = () => page.evaluate(() => window.order());
    const drag = async (from, to, targetPosition) => {
      await page.dragAndDrop(`#${from}`, `#${to}`, { targetPosition });
      return order();
    };
    return { page, order, drag };
  };

  for (const axis of ['vertical', 'horizontal']) {
    test(`mueve el ítem al borde donde se suelta (${axis})`, async (context) => {
      const { page, drag } = await openList(context, axis);
      assert.equal(await drag('a', 'c', NEAR_END), 'bcad');
      assert.equal(await drag('d', 'b', NEAR_START), 'dbca');
      assert.equal(await page.locator('[data-drop-edge]').count(), 0);
    });
  }

  test('marca el borde donde va a caer mientras se arrastra', async (context) => {
    const { page } = await openList(context);
    await page.hover('#a');
    await page.mouse.down();
    // Por coordenadas: durante el arrastre la librería tapa el puntero y `hover` no terminaría nunca.
    const target = await page.locator('#c').boundingBox();
    await page.mouse.move(target.x + NEAR_START.x, target.y + NEAR_START.y, { steps: 3 });
    await page.mouse.move(target.x + NEAR_END.x, target.y + NEAR_END.y, { steps: 3 });
    await page.locator('#c[data-drop-edge="bottom"]').waitFor();
    await page.mouse.up();
  });

  test('soltar afuera o arrastrar desde otra lista no cambia nada', async (context) => {
    const { page, drag } = await openList(context);
    assert.equal(await drag('a', 'outside'), 'abcd');
    assert.equal(await drag('x', 'c', NEAR_END), 'abcd');
    assert.equal(await page.evaluate(() => window.moves), 0);
  });

  test('la alternativa sin arrastrar da el mismo resultado y se detiene en los extremos', async (context) => {
    const { page, order } = await openList(context);
    await page.evaluate(() => { window.moveBy('a', 1); window.moveBy('a', 1); });
    assert.equal(await order(), 'bcad');
    await page.evaluate(() => { window.moveBy('b', -1); window.moveBy('d', 1); window.moveBy('ausente', 1); });
    assert.equal(await order(), 'bcad');
    assert.equal(await page.evaluate(() => window.moves), 2);
  });

  test('después de la limpieza no se arrastra más', async (context) => {
    const { page, drag } = await openList(context);
    await page.evaluate(() => window.unmount());
    assert.equal(await drag('a', 'c', NEAR_END), 'abcd');
  });
});

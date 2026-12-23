/** Prueba el sistema visual compartido en Chromium con el ejemplo de cada skill y con defectos provocados. */
import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test, { after, before } from 'node:test';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { promisify } from 'node:util';
import { chromium } from 'playwright-core';

const run = promisify(execFile);
const plugin = fileURLToPath(new URL('../', import.meta.url));
const examples = {
  'demo-tech-deck': ['offline_deck.py', 'deck', 'deck/deck.html'],
  'demo-ux-product': ['offline_demo.py', 'product.html', 'product.html'],
  'spatial-slide-deck': ['sunlight.py', 'talk.html', 'talk.html'],
};
let directory;
let browser;
const pages = {};

before(async () => {
  directory = await mkdtemp(join(tmpdir(), 'demo-stage-'));
  browser = await chromium.launch();
  await Promise.all(Object.entries(examples).map(async ([skill, [script, argument, page]]) => {
    await run('python3', ['-B', '-I', join(plugin, 'skills', skill, 'examples', script), join(directory, argument)]);
    pages[skill] = join(directory, page);
  }));
});
after(async () => {
  await browser?.close();
  await rm(directory, { recursive: true, force: true });
});

/** Corre el verificador y devuelve las reglas que no aprobaron. */
async function failedRules(file) {
  const { stdout } = await run('node', [join(plugin, 'tools/check_stage.mjs'), file, '--json']).catch(error => error);
  return JSON.parse(stdout).results.filter(({ status }) => status === 'failed').map(({ rule, problems }) => ({ rule, problems }));
}

test('los tres ejemplos cumplen todas las reglas del verificador', async () => {
  const results = await Promise.all(Object.keys(examples).map(async skill => [skill, await failedRules(pages[skill])]));
  for (const [skill, failed] of results) assert.deepEqual(failed, [], skill);
});

test('el verificador detecta desborde, bajo contraste, animación con movimiento reducido, red y errores', async () => {
  const source = await readFile(pages['spatial-slide-deck'], 'utf8');
  const broken = join(directory, 'broken.html');
  await writeFile(broken, source.replace('</head>', `<style>
    .lead{color:#d5dde9!important} .body{min-height:900px!important}
    @keyframes blink{to{opacity:.9}} h1{animation:blink 1s infinite} .hud button:focus-visible{outline:none!important}
    </style><script>fetch('https://red.example.invalid/x').catch(() => {}); setTimeout(() => { throw new Error('falla provocada'); });</script></head>`));
  const rules = (await failedRules(broken)).map(({ rule }) => rule);
  for (const rule of ['overflow', 'contrast-aa', 'reduced-motion', 'focus-visible', 'console', 'offline']) {
    assert.ok(rules.includes('stage/' + rule), `no detectó ${rule}: ${rules}`);
  }
});

test('el verificador detecta un viaje que empieza de cero al interrumpirlo', async () => {
  const source = await readFile(pages['spatial-slide-deck'], 'utf8');
  const start = 'const isInterrupted = layers.length > 0;';
  assert.ok(source.includes(start));
  const restarting = join(directory, 'restarting.html');
  await writeFile(restarting, source.replace(start, 'land(); ' + start));
  assert.deepEqual((await failedRules(restarting)).map(({ rule }) => rule), ['stage/continuity']);
});

test('cada viaje dura según lo que cambia: el más lento es el del teléfono que cambia de lugar', async () => {
  const longest = async (skill, start) => {
    const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
    await page.goto(pathToFileURL(pages[skill]).href + '#' + start);
    await page.keyboard.press('ArrowRight');
    return page.evaluate(() => Math.max(...document.getAnimations().filter(animation => animation.id === 'deck-motion')
      .map(animation => animation.effect.getTiming().duration)));
  };
  const [technical, topic, phoneTravels, phoneStays] = await Promise.all([longest('demo-tech-deck', 1),
    longest('spatial-slide-deck', 1), longest('demo-ux-product', 2), longest('demo-ux-product', 4)]);
  assert.ok(phoneTravels > topic && topic > technical, `${phoneTravels} > ${topic} > ${technical}`);
  assert.ok(phoneStays < topic, `con el teléfono quieto dura ${phoneStays} ms`);
});

/** Recorre un deck de punta a punta y devuelve el movimiento de cada paso y las partes que viajaron sueltas. */
async function moves(skill, steps, key, from = 1) {
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  await page.goto(pathToFileURL(pages[skill]).href + '#' + from);
  const seen = [];
  const parts = new Set();
  for (let step = 0; step < steps; step += 1) {
    await page.keyboard.press(key);
    seen.push(await page.evaluate(() => document.documentElement.dataset.move));
    await page.waitForFunction(() => document.querySelector('.leaving'));
    const names = await page.evaluate(() => [...document.querySelectorAll('.flying')].map(part => part.dataset.morph));
    names.forEach(name => parts.add(name));
    await page.waitForFunction(() => !document.documentElement.dataset.move);
  }
  return { seen, parts: [...parts] };
}

test('al terminar el viaje las marcas de la captura ya están quietas y a la vista', async () => {
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  await page.goto(pathToFileURL(pages['demo-ux-product']).href + '#2');
  const arrival = await page.evaluate(() => new Promise(resolve => {
    new MutationObserver((_, observer) => {
      if (document.documentElement.dataset.move) return;
      observer.disconnect();
      const marker = document.querySelector('.scene:not(.leaving) #points button');
      resolve({ opacity: getComputedStyle(marker).opacity, animations: marker.getAnimations().length });
    }).observe(document.documentElement, { attributeFilter: ['data-move'] });
    document.body.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }));
  }));
  assert.deepEqual(arrival, { opacity: '1', animations: 0 });
});

test('volver deshace el movimiento que hizo avanzar', async () => {
  const [forward, back] = await Promise.all([
    moves('spatial-slide-deck', 5, 'ArrowRight'), moves('spatial-slide-deck', 5, 'ArrowLeft', 6)]);
  const undo = { advance: 'back', deepen: 'surface', surface: 'deepen' };
  assert.ok(forward.seen.includes('deepen'));
  assert.deepEqual(back.seen, forward.seen.map(move => undo[move]).reverse());
});

test('la demo técnica pasa siempre de costado, con cada lámina entera', async () => {
  const [forward, back] = await Promise.all([
    moves('demo-tech-deck', 6, 'ArrowRight'), moves('demo-tech-deck', 6, 'ArrowLeft', 7)]);
  assert.deepEqual(forward, { seen: Array(6).fill('advance'), parts: [] });
  assert.deepEqual(back, { seen: Array(6).fill('back'), parts: [] });
});

test('el teléfono cambia de lado solo al pasar de lo que sale bien a lo que falla', async () => {
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 }, reducedMotion: 'reduce' });
  await page.goto(pathToFileURL(pages['demo-ux-product']).href + '#3');
  const sides = [];
  while (sides.length < 8) {
    if (await page.locator('.scene.board').count() === 0) {
      const [phone, text] = await Promise.all(['.shot .frame', '.story h1'].map(selector => page.locator(selector).boundingBox()));
      sides.push(phone.x < text.x ? 'izquierda' : 'derecha');
    }
    await page.keyboard.press('ArrowRight');
  }
  assert.deepEqual(sides, [...Array(4).fill('izquierda'), ...Array(4).fill('derecha')]);
});

test('durante un viaje se puede hacer clic en los controles', async () => {
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  await page.goto(pathToFileURL(pages['demo-ux-product']).href);
  const next = await page.getByRole('button', { name: 'Siguiente' }).boundingBox();
  const portuguese = await page.locator('.corner label').last().boundingBox();
  const clickAt = box => page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  await clickAt(next);
  await page.waitForFunction(() => document.querySelector('.leaving'));
  await clickAt(next);
  await clickAt(portuguese);
  await page.waitForFunction(() => !document.documentElement.dataset.move);
  assert.equal(await page.locator('.count').innerText(), '3 / 11');
  assert.equal(await page.locator('html').getAttribute('lang'), 'pt-BR');
});

test('lo que se repite viaja entre láminas y lo que no tiene pareja queda en la suya', async () => {
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  await page.goto(pathToFileURL(pages['spatial-slide-deck']).href + '#3');
  const traveling = async key => {
    await page.keyboard.press(key);
    await page.waitForFunction(() => document.querySelector('.leaving'));
    const parts = await page.evaluate(() => document.querySelectorAll('.flying').length);
    await page.waitForFunction(() => !document.documentElement.dataset.move);
    return parts;
  };
  assert.equal(await traveling('ArrowRight'), 2, 'Tierra y Marte están en las dos láminas');
  assert.equal(await traveling('ArrowRight'), 0);
  assert.equal(await page.locator('.flying,.leaving,.sheet-paper,.pane-copy').count(), 0, 'al llegar no quedan copias');
});

test('los controles siguen activos durante un viaje y el cURL se copia', async () => {
  const context = await browser.newContext({ viewport: { width: 1280, height: 720 }, permissions: ['clipboard-read', 'clipboard-write'] });
  const page = await context.newPage();
  await page.goto(pathToFileURL(pages['demo-tech-deck']).href);
  const next = page.getByRole('button', { name: 'Siguiente' });
  for (let step = 0; step < 4; step += 1) await next.click({ noWaitAfter: true });
  await page.getByRole('heading', { level: 1, name: 'Pedido y respuesta' }).waitFor();
  await page.waitForFunction(() => !document.documentElement.dataset.move);
  await page.getByRole('button', { name: 'Copiar cURL' }).click();
  assert.match(await page.evaluate(() => navigator.clipboard.readText()), /^curl .*\/v1\/reservations/s);
});

test('el tablero anticipa los casos, lleva a cada uno y marca lo visto', async () => {
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  await page.goto(pathToFileURL(pages['demo-ux-product']).href + '#2');
  const quiet = () => page.waitForFunction(() => !document.documentElement.dataset.move);
  const group = name => page.locator('.case-group').filter({ has: page.getByRole('heading', { name, exact: true }) });
  assert.equal(await group('Sale bien').getByRole('button').count(), 2);
  assert.equal(await group('Puede fallar').getByRole('button').count(), 2);
  assert.match(await group('Puede fallar').getByRole('button').first().innerText(), /Le falta saldo\s+Simulado/);

  const thumbnail = await group('Puede fallar').locator('.frame').first().boundingBox();
  await group('Puede fallar').getByRole('button').first().click();
  const departure = await page.waitForFunction(() => {
    const phone = document.querySelector('.flying[data-morph=device]');
    const scale = phone?.getAnimations().map(animation => animation.effect.getKeyframes()[0].scale).find(Boolean);
    if (!scale) return undefined;
    const [horizontal, vertical = horizontal] = scale.split(' ').map(Number);
    return phone.offsetWidth * horizontal / (phone.offsetHeight * vertical);
  });
  assert.ok(Math.abs(await departure.jsonValue() - thumbnail.width / thumbnail.height) < .02, 'el teléfono sale con la forma de su miniatura');
  await page.getByRole('heading', { level: 1, name: 'Pide más de lo que tiene' }).waitFor();
  await quiet();
  const phone = () => page.locator('.shot .frame').boundingBox();
  const before = await phone();
  await page.locator('#points').getByRole('button', { name: 'Tocar Enviar' }).click();
  assert.equal(await page.locator('#points .tapped').count(), 1, 'primero se ve el toque');
  await page.waitForFunction(() => document.documentElement.hasAttribute('data-anchored'));
  await page.getByRole('heading', { level: 1, name: 'Le falta saldo' }).waitFor();
  await quiet();
  assert.deepEqual(await phone(), before, 'el teléfono no se mueve dentro de un caso');
  assert.equal(await page.locator('.verdict').innerText(), 'Puede fallar');

  await page.getByRole('button', { name: 'Casos', exact: true }).click();
  await page.getByRole('heading', { level: 1, name: 'Qué vas a ver' }).waitFor();
  assert.match(await group('Puede fallar').getByRole('button').first().innerText(), /Visto/);
  assert.equal(await page.getByText('Visto').count(), 1);
  await page.getByRole('radio', { name: 'Português' }).click();
  assert.equal(await group('Pode falhar').count(), 1);
  await quiet();
  await page.setViewportSize({ width: 360, height: 740 });
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
});

test('el teléfono de la portada viaja al tablero y volver durante el toque no cambia la escena', async () => {
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  await page.goto(pathToFileURL(pages['demo-ux-product']).href);
  await page.keyboard.press('ArrowRight');
  await page.waitForFunction(() => document.querySelector('.flying[data-morph=device]'));
  await page.waitForFunction(() => !document.documentElement.dataset.move);
  await page.keyboard.press('ArrowRight');
  await page.getByRole('heading', { level: 1, name: 'Envía $ 5.000 a Ana' }).waitFor();
  await page.waitForFunction(() => !document.documentElement.dataset.move);
  await page.keyboard.press('ArrowRight');
  await page.keyboard.press('ArrowLeft');
  await page.waitForFunction(() => !document.getAnimations().some(animation => animation.playState === 'running'));
  assert.equal(await page.getByRole('heading', { level: 1 }).innerText(), 'Envía $ 5.000 a Ana');
  assert.equal(await page.locator('.count').innerText(), '3 / 11');
});

test('cada grupo de casos vuelve al tablero, «Siguiente» sigue con el que falta y «Anterior» deshace el camino', async () => {
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 }, reducedMotion: 'reduce' });
  await page.goto(pathToFileURL(pages['demo-ux-product']).href);
  const shown = async () => Number((await page.locator('.count').innerText()).split(' ')[0]);
  const press = async (key, times) => {
    const route = [];
    for (let step = 0; step < times; step += 1) {
      await page.keyboard.press(key);
      route.push(await shown());
    }
    return route;
  };
  const upNext = () => page.locator('.case.up-next b').allInnerTexts();
  await page.keyboard.press('ArrowRight');
  assert.deepEqual(await upNext(), ['Sabe que llegó']);
  await page.keyboard.press('ArrowLeft');
  const forward = [2, 3, 4, 5, 6, 2, 7, 8, 9, 10, 2, 11];
  assert.deepEqual(await press('ArrowRight', forward.length), forward);
  assert.equal(await page.getByRole('button', { name: 'Siguiente' }).isDisabled(), true);
  assert.deepEqual(await press('ArrowLeft', forward.length), [...forward].reverse().slice(1).concat(1));
  assert.deepEqual(await press('ArrowRight', 5), forward.slice(0, 5));

  await page.keyboard.press('End');
  assert.equal(await shown(), 11);
  assert.deepEqual(await press('ArrowLeft', 3), [2, 10, 9], 'desde el final, la flecha retrocede una escena');
  await page.keyboard.press('Home');
  await page.keyboard.press('End');
  await page.keyboard.press('Home');
  assert.deepEqual(await press('ArrowRight', 3), [2, 3, 4], 'desde el principio, la flecha avanza una escena');
  await page.keyboard.press('End');
  assert.deepEqual(await press('ArrowLeft', forward.length), [...forward].reverse().slice(1).concat(1));
  assert.deepEqual(await press('ArrowRight', 2), [2, 3]);

  await page.reload();
  await page.keyboard.press('ArrowRight');
  await page.getByRole('button', { name: /Le falta saldo/ }).click();
  assert.equal(await shown(), 7, 'el orden lo puede elegir quien presenta');
  assert.deepEqual(await press('ArrowRight', 6), [8, 9, 10, 2, 3, 4]);
  await page.getByRole('button', { name: 'Casos', exact: true }).click();
  assert.equal(await page.getByText('Visto').count(), 3);
  assert.deepEqual(await upNext(), ['Queda programado'], 'señala el primero que falta');
});

test('entre casos la pantalla nueva sube al avanzar, en cualquier orden, y baja solo al volver', async () => {
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  await page.goto(pathToFileURL(pages['demo-ux-product']).href + '#2');
  const quiet = () => page.waitForFunction(() => !document.documentElement.dataset.move);
  /** Desde dónde entra la pantalla, en porcentaje del alto del teléfono: positivo es desde abajo. */
  const entersFrom = async key => {
    await page.keyboard.press(key);
    const origin = await page.evaluate(() => document.querySelector('.scene:not(.leaving) [data-morph=screen]').getAnimations()
      .map(animation => animation.effect.getKeyframes()[0].translate).find(Boolean));
    await quiet();
    return parseFloat(origin.split(' ')[1]);
  };
  // El segundo caso que falla, primero: el que queda tiene un número menor.
  await page.getByRole('button', { name: /No salió, y lo sabe/ }).click();
  await quiet();
  await page.keyboard.press('ArrowRight');
  await page.getByRole('heading', { level: 1, name: 'No salió, y lo sabe' }).waitFor();
  await quiet();
  assert.equal(await entersFrom('ArrowRight'), 100);
  assert.equal(await page.locator('.count').innerText(), '7 / 11');
  assert.equal(await entersFrom('ArrowLeft'), -100);
});

test('un tablero con diez casos por grupo entra en pantalla y se puede recorrer', async () => {
  const program = 'import sys; sys.path[:0] = sys.argv[1:3]; import offline_demo, product_slides; '
    + 'intro, board, *rest = offline_demo.SLIDES; good, bad = [rest[1], rest[3]], [rest[5], rest[7]]; '
    + 'open(sys.argv[3], "w").write(product_slides.render([intro, board, *good * 5, *bad * 5, rest[-1]]))';
  const file = join(directory, 'large.html');
  const skill = join(plugin, 'skills/demo-ux-product');
  await run('python3', ['-B', '-c', program, join(skill, 'scripts'), join(skill, 'examples'), file]);
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 }, reducedMotion: 'reduce' });
  await page.goto(pathToFileURL(file).href + '#2');
  assert.equal(await page.locator('.dense .case').count(), 20);
  const { lowest, controls, narrowest } = await page.evaluate(() => {
    const boxes = [...document.querySelectorAll('.case')].map(button => button.getBoundingClientRect());
    return { lowest: Math.max(...boxes.map(box => box.bottom)), controls: document.querySelector('.hud').getBoundingClientRect().top,
      narrowest: Math.min(...boxes.map(box => box.width)) };
  });
  assert.ok(lowest <= controls, `el tablero llega a ${lowest} y los controles empiezan en ${controls}`);
  assert.ok(narrowest > 200, `un caso quedó en ${narrowest} px de ancho`);
  await page.setViewportSize({ width: 360, height: 740 });
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);

  // Los casos repiten la misma imagen: avanzar rápido no puede traerla de vuelta desde arriba.
  const moving = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  await moving.goto(pathToFileURL(file).href + '#3');
  const heights = await moving.evaluate(async () => {
    const origins = [];
    for (let step = 0; step < 6; step += 1) {
      document.body.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }));
      const screen = document.querySelector('.scene:not(.leaving) [data-morph=screen]');
      const first = screen.getAnimations().map(animation => animation.effect.getKeyframes()[0].translate).find(Boolean);
      if (first) origins.push(parseFloat(first.split(' ')[1]));
      await new Promise(done => setTimeout(done, 200));
    }
    return origins;
  });
  assert.ok(heights.length >= 3 && heights.every(height => height > 0), `entró desde ${heights}`);
});

test('los controles se esconden al presentar y vuelven con el mouse o el teclado', async () => {
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  await page.goto(pathToFileURL(pages['demo-tech-deck']).href);
  const controls = opacity => page.waitForFunction(expected =>
    getComputedStyle(document.querySelector('.hud nav')).opacity === expected, opacity);
  await controls('0');
  assert.equal(await page.locator('.progress').evaluate(element => getComputedStyle(element).opacity), '1');
  await page.keyboard.press('ArrowRight');
  await page.waitForFunction(() => !document.documentElement.dataset.move);
  await controls('0');
  await page.mouse.move(300, 300);
  await page.mouse.move(320, 310);
  await controls('1');
  await controls('0');
  await page.keyboard.press('Tab');
  await controls('1');
});

test('cualquier color de marca conserva el contraste', async () => {
  const program = 'import sys; sys.path[:0] = sys.argv[1:3]; import offline_demo, product_slides; '
    + 'open(sys.argv[3], "w").write(product_slides.render(offline_demo.SLIDES, accent=sys.argv[4]))';
  await Promise.all(['#FFD400', '#E11D48', '#111827'].map(async accent => {
    const file = join(directory, `accent-${accent.slice(1)}.html`);
    const skill = join(plugin, 'skills/demo-ux-product');
    await run('python3', ['-B', '-c', program, join(skill, 'scripts'), join(skill, 'examples'), file, accent]);
    assert.deepEqual(await failedRules(file), [], accent);
  }));
});

test('imprimir saca una hoja por lámina y sin JavaScript se lee todo', async () => {
  const page = await browser.newPage();
  await page.goto(pathToFileURL(pages['spatial-slide-deck']).href);
  const pdf = (await page.pdf({ preferCSSPageSize: true })).toString('latin1');
  assert.equal(pdf.match(/\/Type\s*\/Page\b/g).length, 6);
  const context = await browser.newContext({ javaScriptEnabled: false });
  const plain = await context.newPage();
  await plain.goto(pathToFileURL(pages['spatial-slide-deck']).href);
  assert.equal(await plain.getByRole('heading', { level: 1 }).count(), 6);
});

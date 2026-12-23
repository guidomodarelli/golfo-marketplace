#!/usr/bin/env node
/**
 * Verifica en Chromium cómo se ve y se navega una presentación de golfo-demo.
 *
 * Uso: node check_stage.mjs <presentacion.html> [--json] [--fps] [--channel chrome] [--headed]
 * Requiere `playwright-core` instalado en el proyecto desde donde se corre. Sale con 1 si una regla falla y con 2 si
 * no pudo evaluar. `--fps` mide solo los cuadros por segundo: depende del equipo, y sin GPU (`--headed --channel chrome`)
 * el resultado describe el dibujo por software.
 */
import { createRequire } from 'node:module';
import { existsSync } from 'node:fs';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { parseArgs } from 'node:util';

const VIEWPORT = { width: 1280, height: 720 };
const TRAVEL_LIMIT_MS = 8000;
// Un tablero se muestra una vez por caso: el recorrido completo no llega a este múltiplo de las láminas.
const MAXIMUM_VISITS = 3;
// Cubre el toque y el viaje más largo.
const FRAME_WINDOW_MS = 1700;
// El segundo cambio llega cuando el toque de una demo interactiva ya terminó.
const INTERRUPTIONS_MS = [520, 200];
// Píxeles, o puntos de opacidad. Cubre el cambio de perspectiva de la cámara entre dos cuadros.
const JUMP_TOLERANCE = 8;
const SLOW_FRAME_MS = 25;
const MINIMUM_FPS = 55;

const heading = () => [...document.querySelectorAll('.slide h1')].find(title => title.checkVisibility())?.innerText;

/** Elementos que se salen de la lámina o recortan su contenido. Los planos en 3D y lo que va a sangre son dibujos, no texto. */
function findOverflow() {
  const sheet = [...document.querySelectorAll('[data-slide]')].find(section => section.checkVisibility());
  const box = sheet.getBoundingClientRect();
  // Los controles flotan al pie de la lámina: el contenido termina antes.
  const floor = Math.min(box.bottom, document.querySelector('.hud').getBoundingClientRect().top);
  const describe = element => element.tagName.toLowerCase() + (element.className ? '.' + String(element.className).split(' ')[0] : '');
  const found = [...sheet.querySelectorAll('*')].filter(element => element.checkVisibility() && !element.closest('.planes,[data-bleed]'))
    .filter(element => {
      const rect = element.getBoundingClientRect();
      const outside = rect.right > box.right + 1 || rect.bottom > floor + 1 || rect.left < box.left - 1 || rect.top < box.top - 1;
      const clips = getComputedStyle(element).overflowY !== 'visible' &&
        (element.scrollHeight > element.clientHeight + 1 || element.scrollWidth > element.clientWidth + 1);
      return outside || (clips && element.clientHeight > 0);
    }).map(describe);
  const page = document.documentElement;
  if (page.scrollHeight > innerHeight || page.scrollWidth > innerWidth) found.push('página');
  return [...new Set(found)];
}

/** Texto con contraste menor al de WCAG AA, medido contra el fondo opaco más cercano. */
function findLowContrast() {
  const canvas = new OffscreenCanvas(1, 1).getContext('2d', { willReadFrequently: true });
  const parse = color => {
    canvas.clearRect(0, 0, 1, 1);
    canvas.fillStyle = color;
    canvas.fillRect(0, 0, 1, 1);
    return [...canvas.getImageData(0, 0, 1, 1).data];
  };
  const luminance = color => color.slice(0, 3).map(channel => channel / 255)
    .map(channel => channel <= .04045 ? channel / 12.92 : ((channel + .055) / 1.055) ** 2.4)
    .reduce((sum, channel, position) => sum + channel * [.2126, .7152, .0722][position], 0);
  const ratio = (first, second) => {
    const [light, dark] = [luminance(first), luminance(second)].sort((one, other) => other - one);
    return (light + .05) / (dark + .05);
  };
  /** Todos los colores posibles del fondo: uno liso o cada parada de un degradado. */
  const backgrounds = element => {
    for (let current = element; current; current = current.parentElement) {
      // Los controles no tienen fondo propio: se leen sobre la lámina.
      if (current.matches('.hud,.corner')) current = [...document.querySelectorAll('[data-slide]')].find(sheet => sheet.checkVisibility());
      const style = getComputedStyle(current);
      const stops = style.backgroundImage.match(/(?:rgba?|oklab|color)\([^()]*\)/g)?.map(parse).filter(color => color[3] === 255);
      if (stops?.length) return stops;
      const flat = parse(style.backgroundColor);
      if (flat[3] === 255) return [flat];
    }
    return [[255, 255, 255, 255]];
  };
  const found = [];
  for (const element of document.querySelectorAll('.stage *')) {
    const text = [...element.childNodes].filter(node => node.nodeType === 3).map(node => node.data).join('').trim();
    if (!text || !element.checkVisibility() || element.closest(':disabled,noscript,script,style')) continue;
    const style = getComputedStyle(element);
    const large = parseFloat(style.fontSize) >= 24 || (parseFloat(style.fontSize) >= 18.66 && Number(style.fontWeight) >= 700);
    const worst = Math.min(...backgrounds(element).map(background => ratio(parse(style.color), background)));
    if (worst < (large ? 3 : 4.5)) found.push(`«${text.slice(0, 30)}» ${worst.toFixed(2)}`);
  }
  return found;
}

/**
 * Interrumpe un viaje y compara, en el mismo cuadro, dónde estaba cada texto e imagen antes y después.
 * Devuelve lo que cambió de lugar, tamaño u opacidad.
 */
async function findJump([keys, pauses, tolerance]) {
  const look = () => {
    const seen = [];
    for (const element of document.querySelectorAll('.space *')) {
      const text = [...element.childNodes].filter(node => node.nodeType === 3).map(node => node.data).join('').trim();
      const content = element.tagName === 'IMG' ? element.src : text;
      if (!content || !element.checkVisibility({ visibilityProperty: true })) continue;
      let opacity = 1;
      for (let current = element; current; current = current.parentElement) opacity *= Number(getComputedStyle(current).opacity);
      const box = element.getBoundingClientRect();
      if (opacity < .05 || !box.width || box.right < 0 || box.left > innerWidth) continue;
      seen.push({ content, label: text.slice(0, 30) || 'imagen', values: [box.left, box.top, box.width, opacity * 100] });
    }
    return seen;
  };
  const press = key => document.activeElement.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true }));
  const jumps = [];
  press(keys[0]);
  for (const [position, key] of keys.slice(1).entries()) {
    await new Promise(done => setTimeout(done, pauses[position]));
    const before = look();
    press(key);
    const after = look();
    for (const { content, label, values } of before) {
      const distances = after.filter(other => other.content === content)
        .map(other => Math.max(...other.values.map((value, axis) => Math.abs(value - values[axis]))));
      const distance = Math.min(...distances);
      if (distance > tolerance) jumps.push(`«${label}» ${distances.length ? `saltó ${Math.round(distance)}` : 'desapareció'}`);
    }
  }
  return jumps;
}

/** Cuadros por segundo y peor cuadro de un viaje, contados con requestAnimationFrame. */
async function measureFrames([key, frameWindow]) {
  const times = [];
  let running = true;
  const tick = time => {
    times.push(time);
    if (running) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
  await new Promise(done => setTimeout(done, 80));
  document.body.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true }));
  await new Promise(done => setTimeout(done, frameWindow));
  running = false;
  const deltas = times.slice(1).map((time, position) => time - times[position]).sort((one, other) => one - other);
  return deltas;
}

async function audit(browser, address) {
  const results = [];
  const report = (rule, problems, fix) => results.push({ rule, status: problems.length ? 'failed' : 'passed', problems, fix });
  const errors = [];
  const requests = [];
  const open = async options => {
    const context = await browser.newContext({ viewport: VIEWPORT, ...options });
    const page = await context.newPage();
    page.on('pageerror', error => errors.push(error.message));
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
    page.on('request', request => {
      if (!/^(data|blob|about):/.test(request.url()) && request.url().split('#')[0] !== address) requests.push(request.url());
    });
    await page.goto(address);
    return page;
  };
  const arrive = (page, expected) => page.waitForFunction(([wanted, source]) => {
    const settled = !document.documentElement.dataset.move && !document.querySelector('.leaving') &&
      document.getAnimations().every(animation => animation.playState !== 'running');
    return settled && new Function('return (' + source + ')()')() === wanted;
  }, [expected, heading.toString()], { timeout: TRAVEL_LIMIT_MS }).then(() => '', () => page.evaluate(heading));

  // Sin movimiento: define qué título corresponde a cada posición y revisa la lámina quieta.
  const still = await open({ reducedMotion: 'reduce' });
  const total = Number((await still.locator('.count').innerText()).split('/')[1]);
  // Títulos en el orden en que los muestra «Siguiente»: un tablero de casos aparece más de una vez.
  const titles = [];
  const shownCounts = new Set();
  const overflow = [];
  const contrast = [];
  const moving = [];
  for (let count = await still.locator('.count').innerText(), before; count !== before && titles.length < total * MAXIMUM_VISITS;) {
    titles.push(await still.evaluate(heading));
    shownCounts.add(count);
    const label = `lámina ${count.split(' ')[0]}: `;
    overflow.push(...(await still.evaluate(findOverflow)).map(problem => label + problem));
    contrast.push(...(await still.evaluate(findLowContrast)).map(problem => label + problem));
    const animations = await still.evaluate(() => document.getAnimations().length);
    if (animations) moving.push(label + animations + ' animaciones');
    before = count;
    await still.keyboard.press('ArrowRight');
    count = await still.locator('.count').innerText();
  }
  const steps = titles.length;
  const unreachable = shownCounts.size === total ? [] : [`«Siguiente» mostró ${shownCounts.size} de ${total} láminas`];
  report('stage/overflow', overflow, 'Sacá contenido o dividí la lámina.');
  report('stage/contrast-aa', contrast, 'Usá los colores del sistema: 4.5 en texto común y 3 en texto grande.');
  report('stage/reduced-motion', moving, 'Con prefers-reduced-motion la lámina cambia sin animaciones.');

  const hidden = await still.evaluate(() => {
    const missing = [];
    for (const button of document.querySelectorAll('.hud button:enabled')) {
      button.focus({ focusVisible: true });
      if (getComputedStyle(button).outlineStyle === 'none') missing.push(button.getAttribute('aria-label') ?? button.innerText);
    }
    return missing;
  });
  report('stage/focus-visible', hidden, 'Cada control enfocado con teclado lleva un contorno visible.');

  /** Recorre la ida y la vuelta. Corta en la primera falla: las siguientes parten de una posición equivocada. */
  const walk = async page => {
    const route = [];
    for (let position = 1; position < steps; position += 1) route.push(['ArrowRight', position]);
    for (let position = steps - 2; position >= 0; position -= 1) route.push(['ArrowLeft', position]);
    for (const [key, position] of route) {
      await page.keyboard.press(key);
      const shown = await arrive(page, titles[position]);
      if (shown) return [`${key} hacia «${titles[position]}» dejó «${shown}» o no terminó de moverse`];
    }
    return [];
  };
  /** Teclas a intervalos que interrumpen el viaje antes, durante y después de la captura. */
  const hurry = async page => {
    for (const pause of [0, 15, 60, 180, 420]) {
      let position = 0;
      // Lo ya visto cambia el recorrido: cada ritmo empieza con la presentación recién abierta.
      await page.goto('about:blank');
      await page.goto(address);
      for (const direction of [1, 1, 1, -1, 1, -1, -1, 1, 1]) {
        await page.keyboard.press(direction > 0 ? 'ArrowRight' : 'ArrowLeft');
        position = Math.min(steps - 1, Math.max(0, position + direction));
        if (pause) await page.waitForTimeout(pause);
      }
      const shown = await arrive(page, titles[position]);
      if (shown) return [`cada ${pause} ms: se esperaba «${titles[position]}» y quedó «${shown}» o no terminó de moverse`];
      const visible = await page.evaluate(() => [...document.querySelectorAll('[data-slide]')].filter(section => section.checkVisibility()).length);
      if (visible !== 1) return [`cada ${pause} ms: quedaron ${visible} láminas visibles`];
    }
    return [];
  };
  /** Va, vuelve y va de nuevo desde cada lámina, sin esperar a que termine ningún viaje. */
  const interrupt = async page => {
    const problems = [];
    for (let position = 0; position < steps - 1; position += 1) {
      const jumps = await page.evaluate(findJump, [['ArrowRight', 'ArrowLeft', 'ArrowRight'], INTERRUPTIONS_MS, JUMP_TOLERANCE]);
      problems.push(...jumps.map(jump => `desde «${titles[position]}»: ${jump}`));
      const shown = await arrive(page, titles[position + 1]);
      if (shown) return [...problems, `desde «${titles[position]}» terminó en «${shown}»`];
    }
    return problems;
  };
  // Cada recorrido usa su propia página: el orden de uno no cambia el historial de otro.
  const [walked, hurried, interrupted] = await Promise.all([open().then(walk), open().then(hurry), open().then(interrupt)]);
  report('stage/navigation', [...unreachable, ...walked], 'Avanzar y volver dejan visible la lámina que indica el contador.');
  report('stage/rapid-navigation', hurried, 'Interrumpir un viaje deja visible la última lámina pedida.');
  report('stage/continuity', interrupted, 'Un viaje interrumpido sigue desde donde se ve cada elemento.');
  report('stage/console', errors, 'Corregí el error de la consola.');
  report('stage/offline', requests, 'Incrustá el recurso como data URI.');

  results.push({ rule: 'stage/frame-rate', status: 'unchecked', problems: [], fix: 'Medilo aparte con --fps en un equipo con GPU.' });
  return results;
}

/** Mide los cuadros de todos los viajes, sin otras páginas abiertas que compitan por el equipo. */
async function auditFrames(browser, address) {
  const page = await browser.newPage({ viewport: VIEWPORT });
  await page.goto(address);
  const deltas = [];
  for (const key of ['ArrowRight', 'ArrowLeft']) {
    for (let count = await page.locator('.count').innerText(), before; count !== before;) {
      before = count;
      deltas.push(...await page.evaluate(measureFrames, [key, FRAME_WINDOW_MS]));
      count = await page.locator('.count').innerText();
    }
  }
  deltas.sort((one, other) => one - other);
  const average = 1000 / (deltas.reduce((sum, delta) => sum + delta, 0) / deltas.length);
  const passed = average >= MINIMUM_FPS;
  return [{ rule: 'stage/frame-rate', status: passed ? 'passed' : 'failed',
    measured: { fps: Number(average.toFixed(1)), p95Ms: Number(deltas[Math.floor(deltas.length * .95)].toFixed(1)),
      worstMs: Number(deltas.at(-1).toFixed(1)), slowFrames: deltas.filter(delta => delta > SLOW_FRAME_MS).length, frames: deltas.length },
    problems: passed ? [] : [`${average.toFixed(1)} cuadros por segundo; el mínimo es ${MINIMUM_FPS}`],
    fix: 'Reducí sombras, filtros o el tamaño de las capturas.' }];
}

async function main() {
  const { values, positionals } = parseArgs({ allowPositionals: true, options: {
    json: { type: 'boolean' }, fps: { type: 'boolean' }, headed: { type: 'boolean' }, channel: { type: 'string' } } });
  if (positionals.length !== 1) throw new Error('check_stage: pasá un único archivo HTML');
  const file = resolve(positionals[0]);
  if (!existsSync(file)) throw new Error(`check_stage: no existe el archivo ${file}`);
  let chromium;
  try {
    ({ chromium } = createRequire(resolve('package.json'))('playwright-core'));
  } catch (error) {
    throw new Error('check_stage: falta playwright-core en este proyecto (npm install --save-dev playwright-core)', { cause: error });
  }
  const browser = await chromium.launch({ headless: !values.headed, channel: values.channel });
  try {
    const results = await (values.fps ? auditFrames : audit)(browser, pathToFileURL(file).href);
    const failed = results.filter(result => result.status === 'failed');
    if (values.json) console.log(JSON.stringify({ file, browser: browser.version(), results }, null, 2));
    else for (const { rule, status, problems, measured, fix } of results) {
      const [symbol, word] = { passed: ['✓', 'bien'], failed: ['✗', 'falla'], unchecked: ['·', 'sin evaluar'] }[status];
      console.log(`${symbol} ${rule} ${word}${measured ? ' ' + JSON.stringify(measured) : ''}`);
      problems.forEach(problem => console.log('    ' + problem));
      if (status !== 'passed') console.log('    → ' + fix);
    }
    process.exitCode = failed.length ? 1 : 0;
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(error.message);
  process.exitCode = 2;
});

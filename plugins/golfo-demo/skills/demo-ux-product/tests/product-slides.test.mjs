import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtemp, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { pathToFileURL } from 'node:url';
import { chromium } from 'playwright-core';

async function visualStyle(page) {
  return page.evaluate(() => {
    // Cada demo elige su acento: con el mismo, todo lo derivado tiene que coincidir.
    document.documentElement.style.setProperty('--accent', '#1D4ED8');
    const style = (selector, pseudo) => getComputedStyle(document.querySelector(selector), pseudo);
    return {
      sheet: style('.slide').backgroundImage,
      bar: style('html').backgroundColor,
      typeface: style('h1').fontFamily,
      brand: style('.brand b').font,
      frame: style('.shot .frame').border,
    };
  });
}

/** Espera el título de una escena y que termine el viaje: hasta entonces también está la que sale. */
const showsTitle = async (container, name) => {
  await container.getByRole('heading', { level: 1, name, exact: true }).waitFor();
  await container.locator('.leaving').first().waitFor({ state: 'detached' });
};

test('ES y PT conservan el caso, el idioma y la evidencia local al navegar', async context => {
  const directory = await mkdtemp(join(tmpdir(), 'demo-ux-'));
  context.after(() => rm(directory, { recursive: true, force: true }));
  const browser = await chromium.launch();
  context.after(() => browser.close());
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  execFileSync('python3', ['-B', 'offline_deck.py', directory], {
    cwd: new URL('../../demo-tech-deck/examples/', import.meta.url),
  });
  await page.goto(pathToFileURL(join(directory, 'slides', 'slide-03.html')).href);
  const reference = await visualStyle(page);
  assert.notEqual(reference.sheet, 'none');
  const slides = [{
    kind: 'intro',
    es: { title: 'Elegí un turno', body: 'Reservá en un paso' },
    'pt-BR': { title: 'Escolha um horário', body: 'Reserve em uma etapa' },
  }];
  for (const [kind, title, translation] of [
    ['success', 'Turno confirmado', 'Horário confirmado'],
    ['error', 'Turno ocupado', 'Horário indisponível'],
  ]) {
    const image = join(directory, kind + '.png');
    await page.setContent('<style>h1{width:350px;height:750px}</style><h1>' + title + '</h1>');
    await page.locator('h1').screenshot({ path: image });
    slides.push({
      kind, image,
      es: { title, body: 'Ver agenda', action: 'Consultar', alt: title, source: 'Ensayo 1.2' },
      'pt-BR': { title: translation, body: 'Ver horários', action: 'Consultar horários', alt: translation, source: 'Ensaio 1.2' },
    });
  }
  slides.push({
    kind: 'error',
    es: { title: 'Sin red', body: '</script><script>alert(1)</script>', reason: 'Sin permiso' },
    'pt-BR': { title: 'Sem rede', body: 'Tente novamente', reason: 'Sem permissão' },
  });
  const html = execFileSync('python3', ['-B', '-c',
    'import json, sys, product_slides; print(product_slides.render(json.load(sys.stdin)))'],
    { cwd: new URL('../scripts/', import.meta.url), input: JSON.stringify(slides) });
  const file = join(directory, 'demo.html');
  await writeFile(file, html);
  await rm(slides[1].image);
  await rm(slides[2].image);
  await page.goto(pathToFileURL(file).href);
  await showsTitle(page, 'Elegí un turno');
  await page.getByRole('radio', { name: 'Português' }).click();
  await showsTitle(page, 'Escolha um horário');
  assert.equal(await page.locator('html').getAttribute('lang'), 'pt-BR');
  for (const slide of slides.slice(1, 3)) {
    await page.getByRole('button', { name: 'Próximo' }).click();
    await showsTitle(page, slide['pt-BR'].title);
    const image = page.getByRole('img', { name: slide['pt-BR'].alt });
    await image.evaluate(element => element.decode());
    assert.equal(await page.locator('#action p').innerText(), 'Consultar horários');
    assert.deepEqual(await visualStyle(page), reference);
    // El lado dice cómo termina: lo que sale bien a la izquierda del texto y lo que falla a la derecha.
    const [capture, text] = await Promise.all([image, page.locator('.exits')].map(part => part.boundingBox()));
    assert.ok(slide.kind === 'success' ? capture.x + capture.width < text.x : text.x + text.width < capture.x, slide.kind);
    assert.equal(await page.locator('figcaption').innerText(), 'Ensaio 1.2');
    assert.equal(await page.locator('.exit.main p').innerText(), 'Ver horários');
    assert.equal(await page.evaluate(() => document.body.scrollHeight <= innerHeight), true);
  }
  await page.getByRole('radio', { name: 'Português' }).press('ArrowLeft');
  await showsTitle(page, 'Turno ocupado');
  assert.equal(await page.locator('figcaption').innerText(), 'Ensayo 1.2');
  await page.setViewportSize({ width: 360, height: 740 });
  assert.equal(await page.evaluate(() => document.body.scrollWidth <= innerWidth), true);
  await page.getByRole('button', { name: 'Siguiente' }).click();
  await showsTitle(page, 'Sin red');
  assert.equal(await page.getByRole('img').count(), 0);
  assert.match(await page.locator('aside').innerText(), /Sin permiso/);
  assert.equal(await page.locator('.exit.main p').innerText(), slides[3].es.body);
  await page.getByRole('radio', { name: 'Português' }).click();
  assert.match(await page.locator('aside').innerText(), /Sem permissão/);
  await page.getByRole('button', { name: 'Anterior' }).click();
  await showsTitle(page, 'Horário indisponível');
  await page.goto(pathToFileURL(file).href + '#2');
  await page.reload();
  await showsTitle(page, 'Turno confirmado');
  assert.deepEqual(errors, []);
});

test('iframe sin red ni almacenamiento compartido permite explorar, recuperar y reiniciar', async context => {
  const browser = await chromium.launch();
  context.after(() => browser.close());
  const page = await browser.newPage({ reducedMotion: 'reduce', viewport: { width: 1024, height: 768 } });
  const requests = [];
  const errors = [];
  page.setDefaultTimeout(5000);
  page.on('pageerror', error => errors.push(error.message));
  await page.route('**/*', route => {
    requests.push(route.request().url());
    return route.abort();
  });
  const directory = await mkdtemp(join(tmpdir(), 'ux-iframe-'));
  context.after(() => rm(directory, { recursive: true, force: true }));
  const image = join(directory, 'captura.png');
  await page.setContent('<h1>Horarios</h1>');
  await page.screenshot({ path: image });
  const scenes = ['intro', 'success', 'error', 'closing'].map((kind, index) => ({
    kind, image,
    es: { title: ['Inicio', 'Listo', 'Ocupado', 'Cierre'][index], body: 'Turnos', alt: 'Agenda', source: 'Ejemplo' },
    'pt-BR': { title: ['Início', 'Pronto', 'Indisponível', 'Fim'][index], body: 'Horários', alt: 'Agenda', source: 'Exemplo' },
  }));
  scenes[0].choices = [
    { target: 2, es: 'Elegir 10', 'pt-BR': 'Escolher 10', point: [0.25, 0.4] },
    { target: 3, es: 'Elegir 11', 'pt-BR': 'Escolher 11', point: [0.75, 0.4] },
  ];
  scenes[2].choices = [
    { target: 2, es: 'Otro horario', 'pt-BR': 'Outro horário' },
    { target: 1, es: 'Volver al inicio', 'pt-BR': 'Voltar ao início' },
  ];
  scenes[1].choices = [{ target: 4, es: 'Terminar', 'pt-BR': 'Terminar' }];
  const html = execFileSync('python3', ['-B', '-c',
    'import json, sys, product_slides; print(product_slides.render(json.load(sys.stdin)))'],
    { cwd: new URL('../scripts/', import.meta.url), input: JSON.stringify(scenes), encoding: 'utf8' });
  await rm(image);
  await page.setContent('<iframe sandbox="allow-scripts" width="980" height="720"></iframe>');
  await page.locator('iframe').evaluate((frame, content) => { frame.srcdoc = content; }, html);
  const demo = page.frameLocator('iframe');
  const title = demo.locator('h1');
  await demo.locator('#points').getByRole('button', { name: 'Elegir 11' }).click();
  await showsTitle(demo, 'Ocupado');
  await demo.getByRole('radio', { name: 'Português' }).click();
  await demo.getByRole('button', { name: 'Outro horário' }).press('Enter');
  await showsTitle(demo, 'Pronto');
  assert.equal(await title.evaluate(element => element.ownerDocument.getAnimations().length), 0);
  await demo.getByRole('button', { name: 'Anterior' }).click();
  await showsTitle(demo, 'Indisponível');
  const dialog = demo.getByRole('dialog');
  await demo.getByRole('button', { name: 'Explorar' }).click();
  await dialog.getByRole('button', { name: /Pronto.*Visitado/ }).click();
  await demo.getByRole('button', { name: 'Terminar' }).click();
  await showsTitle(demo, 'Fim');
  assert.equal(await demo.locator('#summary button').count(), 3);
  await demo.getByRole('button', { name: 'Reiniciar' }).click();
  await showsTitle(demo, 'Início');
  await demo.getByRole('button', { name: 'Explorar' }).click();
  assert.equal(await dialog.getByText(/Visitado/).count(), 1);
  await dialog.getByRole('button', { name: 'Fechar' }).click();
  await demo.locator('#choices').getByRole('button', { name: 'Escolher 10' }).click();
  await showsTitle(demo, 'Pronto');
  // Reiniciar olvida el camino aunque ya se esté en la primera escena.
  await demo.getByRole('button', { name: 'Reiniciar' }).click();
  await showsTitle(demo, 'Início');
  await demo.locator('#choices').getByRole('button', { name: 'Escolher 11' }).click();
  await showsTitle(demo, 'Indisponível');
  await demo.getByRole('button', { name: 'Voltar ao início' }).click();
  await showsTitle(demo, 'Início');
  await demo.getByRole('button', { name: 'Reiniciar' }).click();
  assert.equal(await demo.getByRole('button', { name: 'Anterior' }).isDisabled(), true);
  await demo.locator('#choices').getByRole('button', { name: 'Escolher 11' }).click();
  await showsTitle(demo, 'Indisponível');
  await demo.getByRole('button', { name: 'Anterior' }).click();
  await showsTitle(demo, 'Início');
  await demo.getByRole('button', { name: 'Reiniciar' }).click();
  await demo.locator('#next').click();
  await showsTitle(demo, 'Pronto');
  assert.deepEqual(requests, []);
  assert.deepEqual(errors, []);
});

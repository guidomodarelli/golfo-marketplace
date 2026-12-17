/**
 * Staged reading and viewer links in a real browser (DESIGN.md, "Lectura por etapas" and "Copiar enlace a
 * una sección"), on the example manual built from the template and the DESIGN.md boilerplate.
 *
 * Needs Playwright with a Chromium build: playwright-core is a devDependency, and CI installs Chromium with
 * `pnpm exec playwright-core install --with-deps chromium`. Resolution order: PLAYWRIGHT_MODULE (path or package
 * name), then the packages playwright and playwright-core. PLAYWRIGHT_CHROMIUM_EXECUTABLE points to a Chromium
 * binary when the one of that Playwright version is not installed. Without Playwright the suite is skipped
 * locally and fails in CI. The local viewer does not certify a published viewer: that check is manual.
 */
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { after, before, describe, test } from 'node:test';
import { CHECK_RENDERED_PATH, DOCUMENT_ID, PUBLIC_VIEW_URL, startManualServers } from './support/manual-server.mjs';

const require = createRequire(import.meta.url);
const PLAYWRIGHT_CANDIDATES = [process.env.PLAYWRIGHT_MODULE, 'playwright', 'playwright-core'].filter(Boolean);
const MIN_TEXT_CONTRAST = 4.5;
const DESKTOP = { width: 1280, height: 900 };
const PHONE = { width: 390, height: 844 };
const STAGE_SECTIONS = {
	orientation: ['purpose', 'audience', 'permissions'],
	workflow: ['access', 'happy-path', 'practice', 'unhappy-paths'],
	reference: ['limits', 'faq', 'glossary'],
};
const ALL_SECTIONS = Object.values(STAGE_SECTIONS).flat();
const RESPONSIVE_WIDTHS = [390, 740, 819, 820, 1048, 1280, 1600];
const DESKTOP_MENU_MIN_WIDTH = 820;
const STEP_TIMEOUT_MS = 10000;
const SUITE_TIMEOUT_MS = 600000;

const loadPlaywright = () => {
	for (const candidate of PLAYWRIGHT_CANDIDATES) {
		try { return require(candidate); } catch (moduleError) { /* next candidate */ }
	}
	return null;
};
const playwright = loadPlaywright();
const missingPlaywright = `Playwright not found (tried ${PLAYWRIGHT_CANDIDATES.join(', ')}); run pnpm install or set PLAYWRIGHT_MODULE to run the staged reading browser tests`;
// In CI the browser suite is mandatory: a silent skip would hide navigation regressions.
if (!playwright && process.env.CI) throw new Error(`staged-reading.browser.test.mjs: ${missingPlaywright}`);
const skipReason = playwright ? false : missingPlaywright;

describe('staged reading in a real browser', { skip: skipReason, timeout: SUITE_TIMEOUT_MS }, () => {
	let browser;
	let servers;

	before(async () => {
		const executablePath = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE || undefined;
		browser = await playwright.chromium.launch({ executablePath });
		servers = await startManualServers();
	});
	after(async () => {
		await browser?.close();
		await servers?.close();
	});

	const openPage = async (pathname, { viewport = DESKTOP, reducedMotion = 'no-preference', origin = servers.origin } = {}) => {
		const context = await browser.newContext({ viewport, reducedMotion });
		await context.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: servers.origin });
		await context.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: servers.foreignOrigin });
		const page = await context.newPage();
		const warnings = [];
		page.on('console', (message) => { if (message.type() === 'warning') warnings.push(message.text()); });
		page.on('pageerror', (error) => warnings.push(`pageerror: ${error.message}`));
		await page.goto(`${origin}${pathname}`);
		return { page, context, warnings };
	};
	const manualFrame = async (page) => {
		const frame = page.frames().find((candidate) => candidate !== page.mainFrame());
		await frame.waitForFunction(() => window.HeritageViewer && window.HeritageNavigation, null, { timeout: STEP_TIMEOUT_MS });
		return frame;
	};
	const stageState = (target) => target.evaluate(() => window.HeritageStages.state());
	const shownSections = (target) => target.evaluate(() => [...document.querySelectorAll('section.section')].filter((section) => section.getClientRects().length).map((section) => section.getAttribute('aria-labelledby')));
	// The destination has focus and is in view, under any sticky bar (the last sections cannot reach the top).
	const waitForLanding = (target, id) => target.waitForFunction((targetId) => {
		const element = document.getElementById(targetId);
		if (!element || document.activeElement !== element) return false;
		const box = element.getBoundingClientRect();
		const bar = document.querySelector('.folio-tools') || document.querySelector('.stage-bar');
		const barBottom = bar && bar.getClientRects().length ? bar.getBoundingClientRect().bottom : 0;
		return box.top >= barBottom && box.bottom <= window.innerHeight;
	}, id, { timeout: STEP_TIMEOUT_MS });
	const runRenderedChecks = async (target) => {
		await target.addScriptTag({ path: CHECK_RENDERED_PATH });
		return target.evaluate(() => window.__umCheckRendered());
	};

	/** Measures opaque sRGB text against the closest painted ancestor of each visible element.
	 * @param {import('playwright-core').Page} page - Manual in its current theme.
	 * @param {string[]} selectors - Text and icon samples that must be visible.
	 * @returns {Promise<void>} Rejects when a sample is absent or below the design threshold.
	 */
	const checkContrast = async (page, selectors) => {
		const samples = await page.evaluate((targets) => {
			const luminance = (color) => {
				const [red, green, blue] = color.match(/\d+/g).map((channel) => Number(channel) / 255)
					.map((value) => value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4);
				return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
			};
			return targets.map((selector) => {
				const elements = [...document.querySelectorAll(selector)].filter((element) => element.getClientRects().length);
				const ratios = elements.map((element) => {
					let surface = element;
					while (getComputedStyle(surface).backgroundColor === 'rgba(0, 0, 0, 0)') surface = surface.parentElement;
					const ink = luminance(getComputedStyle(element).color);
					const paper = luminance(getComputedStyle(surface).backgroundColor);
					return (Math.max(ink, paper) + 0.05) / (Math.min(ink, paper) + 0.05);
				});
				return [selector, ratios.length ? Math.min(...ratios) : 0];
			});
		}, selectors);
		for (const [selector, ratio] of samples) assert.ok(ratio >= MIN_TEXT_CONTRAST, selector + ' ' + ratio.toFixed(2));
	};

	describe('Portada y buscador de DESIGN.md', () => {
		test('sin JavaScript se puede leer el contenido completo sin controles inertes de búsqueda', async () => {
			const context = await browser.newContext({ javaScriptEnabled: false, viewport: PHONE });
			try {
				const page = await context.newPage();
				await page.goto(servers.origin + '/manual.html');
				assert.deepEqual(await shownSections(page), ALL_SECTIONS);
				assert.equal(await page.locator('.folio-book:visible, .folio-search:visible, .folio-bookmark:visible').count(), 0);
				assert.ok(await page.getByRole('heading', { name: 'Límites' }).isVisible());
			} finally { await context.close(); }
		});

		for (const reducedMotion of ['reduce', 'no-preference']) {
			test(`la hoja del libro responde al foco según la preferencia de movimiento (${reducedMotion})`, async () => {
				const { page, context } = await openPage('/linear.html', { reducedMotion });
				try {
					await page.locator('.folio-tools .folio-search').focus();
					const turned = await page.locator('.folio-leaf').evaluate(async (leaf) => {
						await Promise.all(leaf.getAnimations().map((effect) => effect.finished));
						return getComputedStyle(leaf).transform !== 'none';
					});
					assert.equal(turned, reducedMotion === 'no-preference');
					await page.getByRole('button', { name: 'Modo noche' }).click();
					const moon = await page.locator('.folio-moon').evaluate(async (element) => {
						const transitions = element.getAnimations();
						await Promise.all(transitions.map((effect) => effect.finished));
						return { animated: transitions.length > 0, opacity: getComputedStyle(element).opacity };
					});
					assert.deepEqual(moon, { animated: reducedMotion === 'no-preference', opacity: '1' });
					await page.locator('.folio-tools .folio-search').focus();
					await page.keyboard.press('Enter');
					await page.keyboard.press('Tab');
					assert.ok(await page.getByRole('button', { name: 'Cerrar' }).evaluate((button) => button.matches(':focus')));
					await page.keyboard.press('Tab');
					assert.ok(await page.getByRole('combobox').evaluate((input) => input.matches(':focus')));
				} finally { await context.close(); }
			});
		}

		test('el texto y la selección conservan el contraste al leer de noche y el papel recupera su tinta al imprimir', async () => {
			const { page, context, warnings } = await openPage('/manual.html', { reducedMotion: 'reduce' });
			try {
				const paper = () => page.locator('body').evaluate((body) => getComputedStyle(body).backgroundColor);
				const day = await paper();
				for (const night of [false, true]) {
					if (night) await page.getByRole('button', { name: 'Modo noche' }).click();
					assert.equal((await paper()) !== day, night);
					await checkContrast(page, ['body', '.doc-title', '.doc-label', '.section>p', '.section-num', '.stage-option-num',
						'.stage-option-title', '.folio-theme', '.folio-index', '.folio-tools .folio-search', '.section-pill']);
					await page.keyboard.press('Control+k');
					await page.getByRole('combobox').fill('limite');
					await checkContrast(page, ['.folio-query input', '.folio-group', '[role=option][aria-selected=true]', '#folio-results small', 'mark']);
					await page.keyboard.press('Escape');
				}
				await page.emulateMedia({ media: 'print' });
				assert.equal(await paper(), 'rgb(255, 255, 255)');
				assert.equal(await page.locator('.folio-theme:visible').count(), 0);
				await page.emulateMedia({ media: 'screen' });
				await page.keyboard.press('Control+k');
				await page.getByRole('option', { name: 'Modo día' }).click();
				assert.equal(await paper(), day);
				assert.deepEqual(warnings, []);
			} finally { await context.close(); }
		});

		test('la navegación conserva el índice, la píldora blanca e Inicio con tinta uniforme', async () => {
			const { page, context } = await openPage('/manual.html#practice', { reducedMotion: 'reduce' });
			try {
				await waitForLanding(page, 'practice');
				const bar = page.getByRole('navigation', { name: 'Navegación del manual' });
				const indexButton = bar.getByRole('button', { name: 'Índice' });
				await indexButton.click();
				await page.locator('#toc-sheet').waitFor({ state: 'visible' });
				await page.keyboard.press('Escape');
				assert.ok(await indexButton.evaluate((button) => button.matches(':focus')));
				const pill = page.locator('.section-pill');
				await pill.hover();
				assert.equal(await pill.evaluate((button) => getComputedStyle(button).backgroundColor), 'rgb(255, 255, 255)');
				// Sample the composited pixels. An overlay outside the button is invisible to getComputedStyle.
				const screenshot = await page.locator('.back-to-top').screenshot();
				const [upper, lower] = await page.evaluate(async (encoded) => {
					const image = new Image();
					image.src = 'data:image/png;base64,' + encoded;
					await image.decode();
					const canvas = document.createElement('canvas');
					canvas.width = image.width;
					canvas.height = image.height;
					const drawing = canvas.getContext('2d');
					drawing.drawImage(image, 0, 0);
					const pixel = (y) => Array.from(drawing.getImageData(Math.floor(image.width / 2), y, 1, 1).data);
					return [pixel(6), pixel(image.height - 7)];
				}, screenshot.toString('base64'));
				assert.deepEqual(upper, lower);
				await checkContrast(page, ['.back-to-top', '.section-pill-num', '.section-pill-title']);
			} finally { await context.close(); }
		});

		test('Ver todo mantiene espacio entre el texto y el foco aun al seleccionarlo con teclado', async () => {
			const { page, context } = await openPage('/manual.html', { reducedMotion: 'reduce' });
			try {
				const button = page.getByRole('button', { name: 'Ver todo' });
				await button.focus();
				await page.keyboard.press('Enter');
				assert.equal(await button.getAttribute('aria-pressed'), 'true');
				const spacing = await button.evaluate((control) => {
					const label = new Range();
					label.selectNodeContents(control);
					const box = control.getBoundingClientRect();
					const offset = parseFloat(getComputedStyle(control).outlineOffset);
					return {
						left: label.getBoundingClientRect().left - box.left + offset,
						height: box.height,
						focused: control.matches(':focus-visible'),
						inside: offset <= 0
					};
				});
				assert.ok(spacing.focused && spacing.inside && spacing.left >= 10 && spacing.height >= 44, JSON.stringify(spacing));
			} finally { await context.close(); }
		});

		for (const variant of ['/manual.html', '/linear.html']) {
			test(`copia enlaces y código resaltado sin alterar la sangría ni el foco en ${variant}`, async () => {
				const { page, context } = await openPage(variant + '#practice', { reducedMotion: 'reduce' });
				try {
					await waitForLanding(page, 'practice');
					const section = page.locator('section[aria-labelledby="practice"]');
					const toast = page.locator('.copy-toast[role=status]');
					const link = section.getByRole('button', { name: /Copiar enlace/ });
					assert.equal(await link.evaluate((button) => getComputedStyle(button).opacity), '1');
					await link.click();
					await toast.filter({ hasText: 'Enlace copiado' }).waitFor();
					assert.equal(await page.evaluate(() => navigator.clipboard.readText()), await page.locator('meta[name="heritage:share-url"]').getAttribute('content') + '#practice');
					const snippet = section.locator('pre');
					assert.equal(await snippet.locator('.c-num').textContent(), '2');
					const colors = await snippet.locator('span').evaluateAll((tokens) => tokens.map((token) => getComputedStyle(token).color));
					assert.ok(new Set(colors).size >= 3);
					const copy = section.getByRole('button', { name: 'Copiar código' });
					await copy.focus();
					await page.keyboard.press('Enter');
					await toast.filter({ hasText: 'Código copiado' }).waitFor();
					assert.equal(await page.evaluate(() => navigator.clipboard.readText()), await snippet.textContent());
					assert.ok(await section.locator('.code-copy:focus').isVisible());
					assert.equal(await toast.evaluate((notice) => notice.getAnimations().length), 0);
					await page.emulateMedia({ media: 'print' });
					assert.equal(await page.locator('.copy-action:visible, .copy-toast:visible, .practice-action:visible').count(), 0);
				} finally { await context.close(); }
			});
		}

		for (const reducedMotion of ['no-preference', 'reduce']) {
			test(`el glosario permite ir y volver sin superponer dos marcadores (${reducedMotion})`, async () => {
				const { page, context, warnings } = await openPage('/manual.html', { reducedMotion });
				try {
					const term = page.locator('a.term').first();
					await term.click();
					await page.locator('#term-request:focus .is-marked-term').waitFor({ timeout: STEP_TIMEOUT_MS });
					assert.equal(await page.locator('.hotspot-spotlight.is-on:visible').count(), reducedMotion === 'reduce' ? 0 : 1);
					await page.locator('.glossary-mentions a').first().click();
					await page.locator('a.term.is-marked-term:focus').waitFor({ timeout: STEP_TIMEOUT_MS });
					assert.equal(await page.locator('.is-marked-term').count(), 1);
					assert.equal(await page.locator('.term-card:visible').count(), 0);
					assert.equal(await page.evaluate(() => location.hash), '#' + await term.getAttribute('id'));
					assert.deepEqual(warnings, []);
				} finally { await context.close(); }
			});
		}

		test('el número de la sección mantiene contraste al pasar el puntero y el resultado abre el acordeón correspondiente', async () => {
			const { page, context } = await openPage('/linear.html#purpose', { reducedMotion: 'reduce' });
			try {
				await waitForLanding(page, 'purpose');
				await page.locator('.section-pill').hover();
				await checkContrast(page, ['.section-pill-num', '.section-pill-title']);
				await page.locator('#faq').evaluate((title) => {
					const accordion = document.createElement('details');
					accordion.className = 'acc';
					accordion.innerHTML = '<summary>Plazos</summary><div class="acc-body"><p>Caduca el mie\u0301rcoles al mediodía.</p></div>';
					title.after(accordion);
				});
				await page.keyboard.press('Control+k');
				const input = page.getByRole('combobox');
				await input.fill('solicitudes enviadas en la práctica');
				assert.equal(await page.getByRole('option').count(), 0);
				await input.fill('miercoles');
				assert.equal(await page.getByRole('option').locator('mark').textContent(), 'miércoles');
				await page.keyboard.press('Enter');
				await waitForLanding(page, 'faq');
				assert.ok(await page.locator('details[open]').getByText(/Caduca el/).isVisible());
				assert.equal(await page.locator('details[open] .folio-match').count(), 1);
				await page.keyboard.press('Tab');
				assert.equal(await page.locator('.folio-match').count(), 0);
			} finally { await context.close(); }
		});

		test('el menú bilingüe conserva sus parámetros y no muestra los controles de lectura del manual', async () => {
			const { page, context } = await openPage('/menu.html?source=docs#top');
			try {
				await page.getByRole('radio', { name: 'Português' }).click();
				assert.equal(await page.getByRole('heading').textContent(), 'Limites de uso');
				assert.equal(await page.locator('.folio-search').count(), 0);
				assert.equal(new URL(page.url()).search, '?source=docs&lang=pt');
				await page.reload();
				assert.equal(await page.getByRole('heading').textContent(), 'Limites de uso');
				await page.getByRole('radio', { name: 'Español' }).click();
				assert.equal(await page.getByRole('heading').textContent(), 'Límites');
				assert.equal(new URL(page.url()).search, '?source=docs');
				assert.equal(new URL(page.url()).hash, '#top');
			} finally { await context.close(); }
		});

		test('la búsqueda y la marca siguen al idioma activo sin perder la sección', async () => {
			const { page, context } = await openPage('/bilingual.html');
			try {
				await page.getByRole('button', { name: 'Marcar Límites para esta visita' }).click();
				await page.getByRole('radio', { name: 'Português' }).click();
				assert.equal(new URL(page.url()).search, '?lang=pt');
				await page.keyboard.press('Control+k');
				const input = page.getByRole('combobox', { name: 'Buscar no manual' });
				assert.match(await page.getByRole('option', { selected: true }).innerText(), /Voltar à minha marca\s*Limites de uso/);
				await input.fill('de uso');
				await page.keyboard.press('Enter');
				await waitForLanding(page, 'limits');
				await page.getByRole('radio', { name: 'Español' }).click();
				assert.equal(new URL(page.url()).search, '');
				assert.equal(new URL(page.url()).hash, '#limits');
				assert.equal(await page.getByRole('button', { name: 'Marcar Límites para esta visita' }).getAttribute('aria-pressed'), 'true');
				await page.getByRole('radio', { name: 'Português' }).click();
				await page.reload();
				await waitForLanding(page, 'limits');
				assert.equal(await page.locator('#limits').textContent(), 'Limites de uso');
				assert.equal(await page.getByRole('button', { name: 'Marcar Limites de uso para esta visita' }).getAttribute('aria-pressed'), 'false');
			} finally { await context.close(); }
		});

		test('Ctrl+K encuentra una etapa oculta, prioriza títulos y permite elegir una coincidencia en la prosa', async () => {
			const { page, context, warnings } = await openPage('/manual.html');
			try {
				await page.keyboard.press('Control+k');
				const query = page.getByRole('combobox', { name: 'Buscar en el manual' });
				assert.ok(await query.evaluate((element) => element.matches(':focus')));
				await page.getByRole('dialog').evaluate((dialog) => Promise.all(dialog.getAnimations().map((animation) => animation.finished)));
				const top = (await query.boundingBox()).y;
				await query.fill('liMITE');
				const selected = page.getByRole('option', { selected: true });
				assert.equal(await selected.locator('mark').textContent(), 'Límite');
				assert.equal((await query.boundingBox()).y, top);
				await page.keyboard.press('ArrowDown');
				assert.match(await selected.textContent(), /fecha límite/);
				assert.equal(await query.getAttribute('aria-activedescendant'), await selected.getAttribute('id'));
				await page.keyboard.press('Enter');
				await waitForLanding(page, 'happy-path');
				assert.equal((await stageState(page)).stage, 'workflow');
				assert.equal(new URL(page.url()).hash, '#happy-path');
				assert.equal(await page.getByRole('dialog').count(), 0);
				assert.deepEqual(warnings, []);
			} finally { await context.close(); }
		});

		test('Meta+K abre el buscador, respeta edición y otros diálogos y devuelve el foco al cancelar', async () => {
			const { page, context } = await openPage('/linear.html');
			try {
				const origin = page.locator('.toc a[href="#audience"]');
				await origin.focus();
				await page.keyboard.press('Meta+k');
				const query = page.getByRole('combobox');
				await query.fill('<img src=x onerror=alert(1)>');
				assert.equal(await page.getByRole('option').count(), 0);
				assert.equal(await page.locator('.folio-palette img').count(), 0);
				await page.keyboard.press('Enter');
				await page.getByRole('button', { name: 'Borrar búsqueda' }).click();
				assert.equal(await query.inputValue(), '');
				await page.keyboard.press('ArrowUp');
				assert.match(await page.getByRole('option', { selected: true }).innerText(), /Glosario/);
				await page.keyboard.press('Escape');
				assert.ok(await origin.evaluate((element) => element.matches(':focus')));
				await page.locator('.section-pill').click();
				await page.keyboard.press('Control+k');
				assert.equal(await query.count(), 0);
				assert.ok(await page.locator('#toc-sheet').isVisible());
				await page.keyboard.press('Escape');
				await page.locator('#toc-sheet').waitFor({ state: 'hidden' });
				for (const tag of ['input', 'textarea', 'select', 'div']) {
					const intercepted = await page.evaluate((name) => {
						const field = document.body.appendChild(document.createElement(name));
						if (name === 'div') field.contentEditable = 'true';
						field.focus();
						const event = new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, bubbles: true, cancelable: true });
						field.dispatchEvent(event);
						field.remove();
						return event.defaultPrevented;
					}, tag);
					assert.equal(intercepted, false, tag);
				}
				assert.equal(await query.count(), 0);
			} finally { await context.close(); }
		});

		test('la marca sobrevive al cambio de etapa, conserva el simulador y se olvida al recargar', async () => {
			const { page, context } = await openPage('/manual.html#practice', { viewport: PHONE, reducedMotion: 'reduce' });
			try {
				await waitForLanding(page, 'practice');
				await page.locator('.simulator-send').click();
				const bookmark = page.getByRole('button', { name: /^Marcar Práctica/ });
				await bookmark.click();
				assert.equal(await bookmark.getAttribute('aria-pressed'), 'true');
				const magnifier = page.locator('.folio-tools .folio-search');
				await magnifier.click();
				await page.getByRole('combobox').fill('09');
				await page.keyboard.press('Enter');
				await waitForLanding(page, 'faq');
				await magnifier.click();
				assert.match(await page.getByRole('option', { selected: true }).innerText(), /Volver a mi marca/);
				await page.keyboard.press('Enter');
				await waitForLanding(page, 'practice');
				assert.equal(await page.locator('.simulator-count').textContent(), '1');
				await page.reload();
				assert.equal(await bookmark.getAttribute('aria-pressed'), 'false');
			} finally { await context.close(); }
		});

		test('la portada móvil, los controles fijos y la lectura ampliada caben en 320 px y desaparecen al imprimir', async () => {
			const { page, context } = await openPage('/linear.html', { viewport: { width: 320, height: 640 }, reducedMotion: 'reduce' });
			try {
				const size = () => page.locator('section p').first().evaluate((element) => parseFloat(getComputedStyle(element).fontSize));
				const initial = await size();
				await page.locator('.folio-tools .folio-search').click();
				assert.equal(await page.getByRole('dialog').evaluate((element) => element.getAnimations().length), 0);
				await page.getByRole('option', { name: 'Ampliar texto' }).click();
				assert.ok(await size() > initial);
				await page.evaluate(() => window.scrollTo({ top: document.documentElement.scrollHeight, behavior: 'instant' }));
				await page.locator('.back-to-top').waitFor({ state: 'visible' });
				assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth &&
					document.querySelector('.section-pill').getBoundingClientRect().right < document.querySelector('.back-to-top').getBoundingClientRect().left));
				await page.locator('.folio-tools .folio-search').click();
				await page.emulateMedia({ media: 'print' });
				assert.equal(await page.locator('.folio-tools:visible, .folio-palette:visible, .folio-book:visible, .folio-bookmark:visible, .folio-search:visible').count(), 0);
				assert.equal(await size(), initial);
				await page.emulateMedia({ media: 'screen' });
				await page.getByRole('option', { name: 'Restablecer texto' }).click();
				assert.equal(await size(), initial);
			} finally { await context.close(); }
		});

		test('el buscador dentro del visor conserva el idioma y enlaza el destino público', async () => {
			const { page, context } = await openPage(`/d/${DOCUMENT_ID}/view?lang=pt`);
			try {
				const frame = await manualFrame(page);
				await frame.locator('.folio-tools .folio-search').click();
				await frame.getByRole('combobox').fill('preguntas');
				await frame.getByRole('option', { name: /Preguntas frecuentes/, selected: true }).click();
				await waitForLanding(frame, 'faq');
				const location = new URL(page.url());
				assert.equal(location.searchParams.get('href'), 'faq');
				assert.equal(location.searchParams.get('lang'), 'pt');
			} finally { await context.close(); }
		});
	});

	for (const reducedMotion of ['reduce', 'no-preference']) {
		test(`El índice lineal señala el destino por teclado y respeta el movimiento (${reducedMotion})`, async () => {
			const { page, context } = await openPage('/linear.html', { viewport: { ...PHONE, width: 360 }, reducedMotion });
			try {
				const entry = page.locator('.toc a[href="#audience"]');
				await entry.focus();
				assert.ok((await entry.boundingBox()).height >= 44);
				await page.keyboard.press('Enter');
				await waitForLanding(page, 'audience');
				const destination = page.locator('#audience');
				const marker = await destination.evaluate((title) => {
					const style = getComputedStyle(title, '::after');
					return { duration: parseFloat(style.transitionDuration), width: style.width, focus: title.matches(':focus-visible') };
				});
				assert.ok(marker.focus);
				assert.equal(marker.width, '48px');
				assert.equal(marker.duration > 0, reducedMotion === 'no-preference');
				assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
				await page.emulateMedia({ media: 'print' });
				assert.equal(await page.locator('.section-pill').isVisible(), false);
				assert.equal(await destination.evaluate((title) => getComputedStyle(title, '::after').content), 'none');
			} finally {
				await context.close();
			}
		});
	}

	test('shows one stage with its orientation, reading estimate and recap', async () => {
		const { page, context, warnings } = await openPage('/manual.html');
		assert.deepEqual(await stageState(page), { mode: 'stage', stage: 'orientation', stages: Object.keys(STAGE_SECTIONS) });
		assert.deepEqual(await shownSections(page), STAGE_SECTIONS.orientation);
		const reading = await page.locator('#stage-orientation .stage-reading').textContent();
		assert.match(reading, /^Lectura estimada: [1-9]\d* min \(referencia de 200 palabras por minuto; no incluye ejercicios ni simuladores\)\.$/);
		assert.equal(await page.locator('[data-stage-recap="orientation"] .stage-concepts > li').count(), 3);
		assert.equal(await page.locator('[data-stage-recap="workflow"]').isVisible(), false);
		assert.equal(await page.locator('.stage-menu').isVisible(), true);
		assert.equal(await page.locator('.stage-bar').isVisible(), false);
		assert.deepEqual(warnings, []);
		await context.close();
	});

	test('the menu lists the chapters and sections of the active stage and jumps to them', async () => {
		const { page, context } = await openPage('/manual.html');
		assert.equal(await page.locator('#stage-outline-orientation').isVisible(), true);
		assert.equal(await page.locator('#stage-outline-workflow').isVisible(), false);
		await page.locator('.stage-menu .stage-option', { hasText: 'Usar el flujo' }).click();
		const outline = page.locator('#stage-outline-workflow');
		assert.deepEqual(await outline.locator('.stage-outline-chapter > .stage-outline-link').allTextContents(), ['Crear una solicitud', 'Practicar y resolver errores']);
		assert.deepEqual(await outline.locator('.stage-outline-sections a').evaluateAll((links) => links.map((link) => link.getAttribute('href').slice(1))), STAGE_SECTIONS.workflow);
		await outline.locator('a[href="#unhappy-paths"]').click();
		await waitForLanding(page, 'unhappy-paths');
		assert.equal(new URL(page.url()).hash, '#unhappy-paths');
		await outline.locator('a[href="#chapter-practice-and-errors"]').click();
		await waitForLanding(page, 'chapter-practice-and-errors');
		await context.close();
	});

	test('la tipografía refleja etapa, capítulo y sección a cada ancho y la píldora sigue la introducción', async () => {
		const { page, context } = await openPage('/manual.html#stage-workflow', { reducedMotion: 'reduce' });
		try {
			await waitForLanding(page, 'stage-workflow');
			await page.locator('.stage-option-all').click();
			for (const width of [1280, 820, 360, 320]) {
				await page.setViewportSize({ width, height: 850 });
				await page.evaluate(() => window.HeritageNavigation.scrollTo(document.getElementById('stage-workflow'), false));
				await page.waitForFunction(() => document.querySelector('.section-pill-title').textContent === document.getElementById('access').textContent);
				const sizes = await page.evaluate(() => ['.doc-title', '#stage-workflow .stage-title', '#chapter-create .stage-chapter-title', '#access', '#access + p']
					.map((selector) => parseFloat(getComputedStyle(document.querySelector(selector)).fontSize)));
				assert.ok(sizes.every((size, index) => !index || size < sizes[index - 1]), JSON.stringify({ width, sizes }));
			}
		} finally { await context.close(); }
	});

	test('chapters: reading estimate, grouped index sheet and deep links', async () => {
		const { page, context } = await openPage('/manual.html#chapter-create', { viewport: PHONE });
		await waitForLanding(page, 'chapter-create');
		assert.equal((await stageState(page)).stage, 'workflow');
		assert.deepEqual(await page.evaluate(() => window.HeritageStages.chaptersOf('workflow')), [
			{ id: 'create', sections: ['access', 'happy-path'] },
			{ id: 'practice-and-errors', sections: ['practice', 'unhappy-paths'] },
		]);
		assert.match(await page.locator('#chapter-create .stage-chapter-reading').textContent(), /^[1-9]\d* min de lectura$/);
		// Screen readers hear stage > chapter > section, although section titles stay h2.
		const levels = await page.evaluate(() => ({
			chapter: document.querySelector('#chapter-create .stage-chapter-title').getAttribute('aria-level'),
			chapterSection: document.getElementById('access').getAttribute('aria-level'),
			stageSection: document.getElementById('purpose').getAttribute('aria-level'),
			sectionTag: document.getElementById('access').tagName,
		}));
		assert.deepEqual(levels, { chapter: '3', chapterSection: '4', stageSection: '3', sectionTag: 'H2' });
		await page.locator('.section-pill').click();
		const groups = await page.locator('#toc-sheet .stage-sheet-group .toc-label').allTextContents();
		assert.deepEqual(groups, ['Etapa 1 · Antes de empezar', 'Etapa 2 · Usar el flujo', 'Crear una solicitud', 'Practicar y resolver errores', 'Etapa 3 · Resolver y consultar']);
		// Every section is still listed once, in order, between the group labels.
		const indexed = await page.locator('#toc-sheet a').evaluateAll((links) => links.map((link) => link.getAttribute('href').slice(1)));
		assert.deepEqual(indexed.filter((id) => ALL_SECTIONS.includes(id)), ALL_SECTIONS);
		await context.close();
	});

	test('recap: position, reading progress and previous / next stage', async () => {
		const { page, context } = await openPage('/manual.html');
		const recap = page.locator('[data-stage-recap="orientation"]');
		assert.match(await recap.locator('.stage-recap-meta').textContent(), /^Etapa 1 de 3 · [1-9]\d* min$/);
		assert.equal(await recap.locator('.stage-pager-previous').count(), 0);
		assert.equal(await page.locator('.stage-menu .stage-option[data-read]').count(), 0);
		// A recap that barely enters the window is not read yet.
		await recap.evaluate((element) => window.scrollTo({ top: element.getBoundingClientRect().top + window.scrollY - window.innerHeight + 8, behavior: 'instant' }));
		await page.waitForTimeout(400);
		assert.deepEqual(await page.evaluate(() => window.HeritageStages.progress()), []);
		await recap.scrollIntoViewIfNeeded();
		await page.waitForFunction(() => window.HeritageStages.progress().includes('orientation'), null, { timeout: STEP_TIMEOUT_MS });
		const orientationOption = page.locator('.stage-menu .stage-option', { hasText: 'Antes de empezar' });
		assert.equal(await orientationOption.locator('.stage-option-status').textContent(), 'leída');
		assert.equal(await orientationOption.locator('.stage-option-status').isVisible(), true);
		await recap.locator('.stage-pager-next').click();
		await waitForLanding(page, 'stage-workflow');
		assert.equal((await stageState(page)).stage, 'workflow');
		await page.locator('[data-stage-recap="workflow"] .stage-pager-previous').click();
		await waitForLanding(page, 'stage-orientation');
		assert.equal(await page.locator('[data-stage-recap="reference"] .stage-pager-next').count(), 0);
		await context.close();
	});

	test('Alt+I opens the index sheet when there is no top index', async () => {
		const { page, context } = await openPage('/manual.html');
		await page.locator('body').click({ position: { x: 5, y: 5 } });
		await page.keyboard.press('Alt+KeyI');
		await page.locator('#toc-sheet').waitFor({ state: 'visible' });
		await context.close();
	});

	test('a 320 px la barra integra idioma, menú y etapas sin tapar el destino de la búsqueda', async () => {
		const { page, context, warnings } = await openPage('/bilingual-stages.html#practice', {
			viewport: { width: 320, height: 640 }, reducedMotion: 'reduce'
		});
		try {
			await waitForLanding(page, 'practice');
			const bar = page.getByRole('navigation', { name: 'Navegación del manual' });
			await bar.getByRole('radio', { name: 'Português' }).click();
			const translated = page.getByRole('navigation', { name: 'Navegação do manual' });
			assert.ok(await translated.getByRole('link', { name: 'Ir ao menu' }).isVisible());
			await translated.locator('.stage-bar-toggle').click();
			await page.keyboard.press('Escape');
			await translated.getByRole('button', { name: 'Buscar no manual' }).click();
			await page.getByRole('combobox').fill('de uso');
			await page.keyboard.press('Enter');
			await waitForLanding(page, 'limits');
			assert.equal(await page.locator('.folio-search').count(), 1);
			assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
			const layout = await translated.evaluate((tools) => ({
				top: tools.getBoundingClientRect().top,
				gap: tools.querySelector('.stage-bar').getBoundingClientRect().top - tools.querySelector('.lang-switch').getBoundingClientRect().bottom,
				clearance: document.querySelector('#limits').closest('section').getBoundingClientRect().top - tools.getBoundingClientRect().bottom
			}));
			assert.equal(layout.top, 0);
			assert.ok(layout.gap >= 0 && layout.clearance >= 15, JSON.stringify(layout));
			assert.deepEqual(warnings, []);
		} finally { await context.close(); }
	});

	test('the index reaches a section of a hidden stage and shows the full current title', async () => {
		const { page, context } = await openPage('/manual.html#practice', { viewport: PHONE });
		await waitForLanding(page, 'practice');
		await page.locator('.section-pill').click();
		const sheet = page.locator('#toc-sheet');
		await sheet.waitFor({ state: 'visible' });
		const current = page.locator('.toc-sheet-current');
		assert.equal(await current.textContent(), 'Sección actual · 06 · Práctica guiada con un simulador de solicitudes pendientes de revisión');
		assert.equal(await current.evaluate((element) => element.scrollWidth <= element.clientWidth && element.getBoundingClientRect().top >= 0), true);
		assert.equal(await sheet.locator('a[aria-current="location"]').count(), 1);
		// The sheet is the complete index: hidden stages included.
		const indexed = await sheet.locator('a').evaluateAll((links) => links.map((link) => link.getAttribute('href').slice(1)));
		assert.deepEqual(indexed.filter((id) => ALL_SECTIONS.includes(id)), ALL_SECTIONS);
		await sheet.locator('a[href="#faq"]').click();
		await waitForLanding(page, 'faq');
		assert.equal((await stageState(page)).stage, 'reference');
		assert.equal(new URL(page.url()).hash, '#faq');
		await context.close();
	});

	test('direct links, reload and history reveal the stage of their destination', async () => {
		const { page, context } = await openPage('/manual.html#limits');
		await waitForLanding(page, 'limits');
		assert.equal((await stageState(page)).stage, 'reference');
		await page.reload();
		await waitForLanding(page, 'limits');
		await page.goto(`${servers.origin}/manual.html#purpose`);
		await waitForLanding(page, 'purpose');
		await page.locator('#purpose ~ p a[href="#faq"]').click();
		await waitForLanding(page, 'faq');
		assert.equal((await stageState(page)).stage, 'reference');
		await page.goBack();
		await waitForLanding(page, 'purpose');
		assert.equal((await stageState(page)).stage, 'orientation');
		await page.goForward();
		await waitForLanding(page, 'faq');
		await context.close();
	});

	test('changing stages and «Ver todo» keep nodes, listeners and simulator state', async () => {
		const { page, context } = await openPage('/manual.html');
		const originalIds = await page.evaluate(() => [...document.querySelectorAll('section.section')].map((section) => section.id || section.getAttribute('aria-labelledby')));
		await page.locator('.stage-menu .stage-option', { hasText: 'Usar el flujo' }).click();
		await waitForLanding(page, 'stage-workflow');
		assert.equal(new URL(page.url()).hash, '#access');
		await page.evaluate(() => { window.simulatorNode = document.getElementById('request-simulator'); });
		const send = page.locator('.simulator-send');
		await send.click();
		await send.click();
		await page.locator('.stage-menu .stage-option', { hasText: 'Antes de empezar' }).click();
		assert.deepEqual(await shownSections(page), STAGE_SECTIONS.orientation);
		await page.locator('.stage-menu .stage-option-all').click();
		assert.deepEqual(await shownSections(page), ALL_SECTIONS);
		assert.equal(await page.locator('.stage-option-all').getAttribute('aria-pressed'), 'true');
		assert.equal(await page.evaluate(() => document.getElementById('request-simulator') === window.simulatorNode), true);
		assert.equal(await page.locator('.simulator-count').textContent(), '2');
		await send.click();
		assert.equal(await page.locator('.simulator-count').textContent(), '3');
		const finalIds = await page.evaluate(() => [...document.querySelectorAll('section.section')].map((section) => section.id || section.getAttribute('aria-labelledby')));
		assert.deepEqual(finalIds, originalIds);
		// Every rail mark is back once every section shows.
		assert.equal(await page.locator('.section-rail li[hidden]').count(), 0);
		await context.close();
	});

	test('keyboard: the stage menu works with Tab and Enter, Alt+arrows stay in the shown stage', async () => {
		const { page, context } = await openPage('/manual.html');
		let focusedTitle = '';
		for (let attempt = 0; attempt < 80 && !focusedTitle.includes('Usar el flujo'); attempt += 1) {
			await page.keyboard.press('Tab');
			focusedTitle = await page.evaluate(() => (document.activeElement.matches('.stage-option') ? document.activeElement.textContent : ''));
		}
		assert.match(focusedTitle, /Usar el flujo/);
		await page.keyboard.press('Enter');
		await waitForLanding(page, 'stage-workflow');
		const visited = [];
		for (let step = 0; step < STAGE_SECTIONS.workflow.length + 2; step += 1) {
			await page.keyboard.press('Alt+ArrowDown');
			await page.waitForTimeout(1200);
			visited.push(await page.evaluate(() => document.activeElement.id));
		}
		assert.ok(visited.every((id) => STAGE_SECTIONS.workflow.includes(id)), `Alt+↓ left the stage: ${visited.join(', ')}`);
		assert.equal((await stageState(page)).stage, 'workflow');
		await context.close();
	});

	test('phone sidebar: modal focus, Escape, tap outside, choosing a stage and crossing the breakpoint', async () => {
		const { page, context } = await openPage('/manual.html', { viewport: PHONE });
		const toggle = page.locator('.stage-bar-toggle');
		const drawer = page.locator('#stage-drawer');
		const scrollLocked = () => page.evaluate(() => document.documentElement.classList.contains('has-open-stage-drawer'));
		const focusInDrawer = () => page.evaluate(() => document.getElementById('stage-drawer').contains(document.activeElement));
		assert.equal(await page.locator('.stage-menu').isVisible(), false);
		await toggle.click();
		await drawer.waitFor({ state: 'visible' });
		assert.equal(await scrollLocked(), true);
		assert.equal(await toggle.getAttribute('aria-expanded'), 'true');
		for (let step = 0; step < 8; step += 1) {
			await page.keyboard.press('Tab');
			assert.equal(await focusInDrawer(), true, 'focus left the modal sidebar');
		}
		await drawer.evaluate((element) => Promise.all(element.getAnimations().map((animation) => animation.finished)));
		const drawerBox = await drawer.boundingBox();
		assert.ok(Math.abs(drawerBox.x + drawerBox.width - PHONE.width) <= 1 && drawerBox.width <= 340, 'the sidebar opens from the right');
		await page.keyboard.press('Escape');
		await drawer.waitFor({ state: 'hidden' });
		assert.equal(await page.evaluate(() => document.activeElement.classList.contains('stage-bar-toggle')), true);
		assert.equal(await scrollLocked(), false);

		await toggle.click();
		await drawer.waitFor({ state: 'visible' });
		await page.mouse.click(10, PHONE.height / 2);
		await drawer.waitFor({ state: 'hidden' });
		assert.equal(await page.evaluate(() => document.activeElement.classList.contains('stage-bar-toggle')), true);

		await toggle.click();
		await drawer.locator('.stage-option', { hasText: 'Resolver y consultar' }).click();
		await drawer.waitFor({ state: 'hidden' });
		await waitForLanding(page, 'stage-reference');
		assert.match(await page.locator('.stage-bar-status').textContent(), /^Etapa 3\/3 · Resolver y consultar$/);

		await toggle.click();
		await drawer.waitFor({ state: 'visible' });
		await page.evaluate(() => { window.controlsNode = document.querySelector('.stage-controls'); });
		await page.setViewportSize(DESKTOP);
		await drawer.waitFor({ state: 'hidden' });
		assert.equal(await scrollLocked(), false);
		assert.equal(await page.evaluate(() => document.querySelector('.stage-menu .stage-controls') === window.controlsNode), true);
		assert.equal(await page.locator('[id="stage-drawer"]').count(), 1);
		await context.close();
	});

	test('the sidebar slides in, and does not with reduced motion', async () => {
		for (const [reducedMotion, animated] of [['no-preference', true], ['reduce', false]]) {
			const { page, context } = await openPage('/manual.html', { viewport: PHONE, reducedMotion });
			await page.locator('.stage-bar-toggle').click();
			const animations = await page.locator('#stage-drawer').evaluate((drawer) => drawer.getAnimations().length);
			assert.equal(animations > 0, animated, `reducedMotion=${reducedMotion}`);
			await context.close();
		}
	});

	test('rendered checks pass at every width: layout, print state and its restoration', async () => {
		for (const width of RESPONSIVE_WIDTHS) {
			const { page, context } = await openPage('/manual.html#happy-path', { viewport: { width, height: 900 } });
			await waitForLanding(page, 'happy-path');
			const result = await runRenderedChecks(page);
			assert.deepEqual(result.stages, [], `width ${width}: ${JSON.stringify(result.stages)}`);
			assert.equal(result.ok, true, `width ${width}`);
			assert.equal(await page.locator('.stage-menu').isVisible(), width >= DESKTOP_MENU_MIN_WIDTH, `menu at ${width}`);
			assert.equal(await page.locator('.stage-bar').isVisible(), width < DESKTOP_MENU_MIN_WIDTH, `bar at ${width}`);
			assert.equal((await stageState(page)).stage, 'workflow');
			await context.close();
		}
	});

	test('rendered checks report a stage menu over the content', async () => {
		const { page, context } = await openPage('/manual.html');
		await page.addStyleTag({ content: 'html.has-stages body{padding-right:24px;}' });
		const result = await runRenderedChecks(page);
		assert.equal(result.ok, false);
		assert.ok(result.stages.includes('the stage menu overlaps the content'), JSON.stringify(result.stages));
		await context.close();
	});

	test('print media shows every stage without the stage navigation', async () => {
		const { page, context } = await openPage('/manual.html');
		await page.emulateMedia({ media: 'print' });
		assert.deepEqual(await shownSections(page), ALL_SECTIONS);
		assert.equal(await page.locator('.stage-menu').isVisible(), false);
		await page.emulateMedia({ media: 'screen' });
		assert.deepEqual(await shownSections(page), STAGE_SECTIONS.orientation);
		await context.close();
	});

	test('the linear variant keeps its top index and navigation', async () => {
		const { page, context } = await openPage('/linear.html');
		assert.equal(await page.locator('.stage-menu, .stage-bar').count(), 0);
		await page.locator('nav.toc a[href="#faq"]').click();
		await waitForLanding(page, 'faq');
		assert.equal(new URL(page.url()).hash, '#faq');
		assert.deepEqual(await shownSections(page), ALL_SECTIONS);
		assert.equal(await page.locator('.section-rail li[hidden]').count(), 0);
		await page.locator('.section-pill').click();
		assert.equal(await page.locator('.toc-sheet-current').textContent(), 'Sección actual · 09 · Preguntas frecuentes');
		assert.equal(await page.locator('#toc-sheet a[aria-current="location"]').count(), 1);
		await context.close();
	});

	test('document viewer adapter, same origin and same document: public URL, copy and viewer history', async () => {
		const { page, context } = await openPage(`/d/${DOCUMENT_ID}/view?href=faq`);
		const frame = await manualFrame(page);
		await waitForLanding(frame, 'faq');
		assert.equal(await frame.evaluate(() => window.HeritageViewer.reason), 'synchronized');
		assert.equal((await stageState(frame)).stage, 'reference');
		await frame.locator('section[aria-labelledby="limits"] .section-link').click();
		await frame.locator('section[aria-labelledby="limits"] .section-link', { hasText: 'Enlace copiado' }).waitFor();
		// Synchronized, the public URL is the one the reader sees in the viewer.
		assert.equal(await page.evaluate(() => navigator.clipboard.readText()), `${servers.origin}/d/${DOCUMENT_ID}/view?href=limits`);
		assert.equal(new URL(page.url()).search, '?href=limits');
		// Viewer history (Back/Forward on the public URL) moves the manual, revealing the stage.
		await page.evaluate(() => {
			history.pushState(null, '', '?href=permissions');
			history.pushState(null, '', '?href=glossary');
		});
		await page.goBack();
		await waitForLanding(frame, 'permissions');
		assert.equal((await stageState(frame)).stage, 'orientation');
		await context.close();
	});

	test('document viewer adapter keeps the viewer language in copied links', async () => {
		const { page, context } = await openPage(`/d/${DOCUMENT_ID}/view?lang=pt`);
		const frame = await manualFrame(page);
		await frame.locator('section[aria-labelledby="purpose"] .section-link').click();
		await frame.locator('section[aria-labelledby="purpose"] .section-link.is-copied').waitFor();
		assert.equal(await page.evaluate(() => navigator.clipboard.readText()), `${servers.origin}/d/${DOCUMENT_ID}/view?lang=pt&href=purpose`);
		assert.equal(new URL(page.url()).search, '?lang=pt&href=purpose');
		await context.close();
	});

	test('document viewer adapter keeps old viewer hash links working and then drops the old hash', async () => {
		const { page, context } = await openPage(`/d/${DOCUMENT_ID}/view#faq`);
		const frame = await manualFrame(page);
		await waitForLanding(frame, 'faq');
		assert.equal((await stageState(frame)).stage, 'reference');
		await frame.locator('section[aria-labelledby="limits"] .section-link').click();
		await frame.locator('section[aria-labelledby="limits"] .section-link.is-copied').waitFor();
		const viewerUrl = new URL(page.url());
		assert.equal(viewerUrl.search, '?href=limits');
		assert.equal(viewerUrl.hash, '');
		await context.close();
	});

	for (const { name, pathname, origin, reason } of [
		{ name: 'another document', pathname: '/d/doc-2/view', reason: 'different-document' },
		{ name: 'an unrecognized host', pathname: '/other/view', reason: 'unrecognized-host' },
		{ name: 'another origin', pathname: `/d/${DOCUMENT_ID}/view`, origin: 'foreign', reason: 'cross-origin' },
	]) {
		test(`document viewer adapter in ${name}: local navigation only, viewer URL untouched`, async () => {
			const { page, context, warnings } = await openPage(pathname, { origin: origin === 'foreign' ? servers.foreignOrigin : servers.origin });
			const viewerUrl = page.url();
			const frame = await manualFrame(page);
			assert.equal(await frame.evaluate(() => window.HeritageViewer.reason), reason);
			await frame.locator('section[aria-labelledby="purpose"] .section-link').click();
			await frame.locator('section[aria-labelledby="purpose"] .section-link.is-copied').waitFor();
			assert.equal(page.url(), viewerUrl);
			assert.equal(new URL(frame.url()).hash, '#purpose');
			// Without a verified viewer, the public link comes from the declared share URL, in the viewer format.
			assert.equal(await page.evaluate(() => navigator.clipboard.readText()), `${PUBLIC_VIEW_URL}?href=purpose`);
			assert.ok(warnings.some((warning) => warning.includes('Heritage:documentViewer') && warning.includes(reason)), 'the limitation is declared');
			await frame.locator('.section-pill').click();
			await frame.locator('#toc-sheet a[href="#glossary"]').click();
			await waitForLanding(frame, 'glossary');
			assert.equal(page.url(), viewerUrl);
			await context.close();
		});
	}
});

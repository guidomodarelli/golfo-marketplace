/**
 * Local servers for the user-manual browser tests: the example manuals built from the real template and
 * DESIGN.md boilerplate, and a local viewer that embeds the manual in an iframe on the same origin or on
 * another one. Two servers on different ports are two different origins.
 */
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { buildExample, MANUAL_SCRIPTS, refreshManual } from '../../scripts/build-manual.mjs';

const TESTS_DIR = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const VIEWER_TEMPLATE_PATH = path.join(TESTS_DIR, 'fixtures', 'local-viewer.html');
export const CHECK_RENDERED_PATH = path.join(TESTS_DIR, '..', 'scripts', 'check-rendered.js');
export const DOCUMENT_ID = 'doc-1';
export const PUBLIC_VIEW_URL = `https://docs.example.com/d/${DOCUMENT_ID}/view`;
const LOOPBACK_HOST = '127.0.0.1';

const listen = (routes) => new Promise((resolve) => {
	const server = http.createServer((request, response) => {
		const { pathname } = new URL(request.url, `http://${LOOPBACK_HOST}`);
		const body = routes(pathname);
		if (body === null) { response.writeHead(404).end(); return; }
		response.writeHead(200, { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store' }).end(body);
	});
	server.listen(0, LOOPBACK_HOST, () => resolve({ server, origin: `http://${LOOPBACK_HOST}:${server.address().port}` }));
});

/** Builds the bilingual examples with their original inline scripts.
 * @param {string} linear - Standalone linear manual produced by the public builder.
 * @param {string} staged - Manual with stages and an optional menu link.
 * @returns {{manual: string, stages: string, menu: string}} Fixtures with the same translation table and language switch.
 */
const translatedExamples = (linear, staged) => {
	const marker = (name) => MANUAL_SCRIPTS.find((script) => script.name === name).marker;
	const controls = `<div class="lang-switch" role="radiogroup" aria-label="Idioma">
		<button type="button" role="radio" data-lang="es" lang="es" aria-checked="true">Español</button>
		<button type="button" role="radio" data-lang="pt" lang="pt-BR" aria-checked="false">Português</button>
	</div>`;
	const translations = `<script type="application/json" id="heritage-translations">{"pt":{"htmlLang":"pt-BR","document":{"Límites":"Limites de uso","Ir al menú":"Ir ao menu"}}}</script>
	<script>\n${marker('language')}\n</script>`;
	const translate = (manual, link = '') => refreshManual(manual
		.replace('<body>', () => '<body>' + link + controls)
		.replace('</footer>', () => '</footer>' + translations));
	return {
		manual: translate(linear),
		stages: translate(staged, '<a class="menu-back" href="/menu.html"><span aria-hidden="true">←</span> Ir al menú</a>'),
		menu: refreshManual(`<!DOCTYPE html><html lang="es"><head><meta name="heritage:kind" content="menu"></head>
			<body>${controls}<h1>Límites</h1>${translations}<script>\n${marker('document links')}\n</script></body></html>`),
	};
};

/** Starts the manual origin and a second, foreign origin for the cross-origin viewer. */
export const startManualServers = async () => {
	const staged = buildExample();
	const linear = buildExample({ linear: true });
	// Published in a document viewer: the share URL names the same document as the iframe path.
	const embedded = buildExample({ viewer: 'document' }).replace(/<meta name="heritage:share-url" content="[^"]*">/, `<meta name="heritage:share-url" content="${PUBLIC_VIEW_URL}">`);
	const viewerTemplate = fs.readFileSync(VIEWER_TEMPLATE_PATH, 'utf8');
	const viewer = (manualSource) => viewerTemplate.replace('{{MANUAL_SRC}}', manualSource);
	const bilingual = translatedExamples(linear, staged);
	const manualRoutes = {
		'/bilingual.html': bilingual.manual,
		'/bilingual-stages.html': bilingual.stages,
		'/menu.html': bilingual.menu,
		'/manual.html': staged,
		'/linear.html': linear,
		[`/d/${DOCUMENT_ID}/raw`]: embedded,
		[`/d/${DOCUMENT_ID}/view`]: viewer(`/d/${DOCUMENT_ID}/raw`),
		'/d/doc-2/view': viewer(`/d/${DOCUMENT_ID}/raw`),
		'/other/view': viewer(`/d/${DOCUMENT_ID}/raw`),
	};
	const manualServer = await listen((pathname) => manualRoutes[pathname] ?? null);
	const foreignServer = await listen((pathname) => (pathname === `/d/${DOCUMENT_ID}/view` ? viewer(`${manualServer.origin}/d/${DOCUMENT_ID}/raw`) : null));
	return {
		origin: manualServer.origin,
		foreignOrigin: foreignServer.origin,
		close: () => Promise.all([manualServer, foreignServer].map(({ server }) => new Promise((resolve) => server.close(resolve)))),
	};
};

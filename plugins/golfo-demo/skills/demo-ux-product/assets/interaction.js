const slides = JSON.parse(document.querySelector('#slides').textContent);
const labels = {
  es: {map:'Explorar', reset:'Reiniciar', close:'Cerrar', visited:'Visitado',
       decide:'Elegí cómo seguir', summary:'Tu recorrido', intro:'Apertura', step:'Recorrido', success:'Éxito', error:'Error', closing:'Cierre',
       does:'Qué hace la persona', result:'Qué ve la persona', action:'Qué puede hacer', cases:'Casos', good:'Sale bien', bad:'Puede fallar', seen:'Visto', upNext:'Sigue', live:'En vivo', simulated:'Simulado', recorded:'Grabado',
       pending:'Pendiente', previous:'Anterior', next:'Siguiente', missing:'Sin captura', failed:'No se pudo abrir la captura'},
  'pt-BR': {map:'Explorar', reset:'Reiniciar', close:'Fechar', visited:'Visitado',
       decide:'Escolha como seguir', summary:'Seu percurso', intro:'Abertura', step:'Percurso', success:'Sucesso', error:'Erro', closing:'Encerramento',
       does:'O que a pessoa faz', result:'O que a pessoa vê', action:'O que pode fazer', cases:'Casos', good:'Dá certo', bad:'Pode falhar', seen:'Visto', upNext:'A seguir', live:'Ao vivo', simulated:'Simulado', recorded:'Gravado',
       pending:'Pendente', previous:'Anterior', next:'Próximo', missing:'Sem captura', failed:'Não foi possível abrir a captura'}
};
const initial = Number(location.hash.slice(1));
let index = Number.isInteger(initial) && initial > 0 && initial <= slides.length ? initial - 1 : 0;
const previous = document.querySelector('#previous');
const next = document.querySelector('#next');
const scene = document.querySelector('.scene');
const image = scene.querySelector('img');
const note = scene.querySelector('aside');
const kind = document.querySelector('.kicker');
/** Decisiones tomadas y deshechas. «Anterior» vuelve de una decisión a donde se tomó; el resto se mueve por posición. */
const decided = [];
const undecided = [];
const visited = new Set([index]);
const dialog = document.querySelector('dialog');
const details = document.querySelector('#details');
const choices = document.querySelector('#choices');
const points = document.querySelector('#points');
const selectedLanguage = () => document.querySelector('input:checked').value;

const isOutcome = slide => ['success', 'error'].includes(slide.kind);
/** Hasta tres casos por grupo entran con su pantalla grande. Con más, el tablero es una lista de hasta cinco por columna. */
const BOARD = {largePerGroup: 3, rows: 5};
const boardIndex = slides.findIndex(slide => slide.kind === 'cases');
/** Cada caso va de los pasos que llevan a un resultado hasta ese resultado. */
const cases = slides.flatMap((slide, result) => {
  if (!isOutcome(slide)) return [];
  let start = result;
  while (start > 0 && slides[start - 1].kind === 'step') start -= 1;
  return [{start, result}];
});
const caseAt = position => cases.find(({start, result}) => position >= start && position <= result);
/** Orden en que se cuentan los casos: primero los que salen bien. */
const route = ['success', 'error'].flatMap(outcome => cases.filter(({result}) => slides[result].kind === outcome));
/** Casos ya contados en esta vuelta, en orden. Volver a empezar los cuenta de nuevo. */
let told = caseAt(index) ? route.slice(0, route.indexOf(caseAt(index))) : route.filter(({result}) => result < index);
let lastResult;
/** Sin tablero, un resultado está un nivel más adentro que la decisión que lo origina. Con tablero, todo pasa de costado. */
const isInside = position => boardIndex < 0 && isOutcome(slides[position]);
/** Un caso que falla, con los pasos que llevan a él, muestra el teléfono del otro lado. */
const isFailing = position => slides[caseAt(position)?.result]?.kind === 'error';
const place = position => ({index: position, level: isInside(position) ? 1 : 0});
const hasScreen = position => Boolean(slides[position]?.image && !slides[position].failed);
const isStatement = position => ['intro', 'closing'].includes(slides[position].kind) && !hasScreen(position);
let shown = index;
let journey = 0;
/** Con las capturas ya cargadas, una escena nueva tiene su tamaño definitivo desde el primer cuadro. */
const loadedImages = slides.filter(slide => slide.image).map(slide => Object.assign(new Image(), {decoding: 'sync', src: slide.image}));
image.decoding = 'sync';

/** Pantalla que acompaña a la portada y al cierre: el primer resultado de la demo o el último que se vio. */
function coverScreen(position) {
  const results = cases.map(({result}) => result).filter(hasScreen);
  if (slides[position].kind === 'intro') return results[0];
  return results.includes(lastResult) ? lastResult : results.at(-1);
}

/** Diapositiva cuya pantalla se ve en `position`. En el tablero es la del caso que está del otro lado del viaje. */
function screenAt(position, other) {
  if (hasScreen(position)) return position;
  if (isStatement(position)) return coverScreen(position);
  if (position !== boardIndex || other === undefined) return undefined;
  const result = caseAt(screenAt(other))?.result;
  return hasScreen(result) ? result : undefined;
}

const sameGroup = (one, other) => slides[one.result].kind === slides[other.result].kind;

/**
 * Con tablero, los casos de un grupo se cuentan seguidos y al terminarlo se vuelve a él. Desde ahí empieza el grupo que
 * falta. Contados todos, sigue lo que viene después.
 */
function following() {
  if (undecided.at(-1)?.from === index) return undecided.at(-1).to;
  if (boardIndex < 0) return index + 1;
  const current = caseAt(index);
  if (current?.result === index) {
    return route.find(entry => entry !== current && sameGroup(entry, current) && !told.includes(entry))?.start ?? boardIndex;
  }
  if (index !== boardIndex) return index + 1;
  return route.find(entry => !told.includes(entry))?.start ?? cases.at(-1).result + 1;
}

/** El camino inverso de `following`. */
function preceding() {
  if (decided.at(-1)?.to === index) return decided.at(-1).from;
  if (boardIndex < 0) return index - 1;
  const last = told.at(-1);
  if (index === boardIndex) return last?.result ?? index - 1;
  const current = caseAt(index);
  if (current?.start === index) return last && sameGroup(last, current) ? last.result : boardIndex;
  return index === cases.at(-1).result + 1 ? boardIndex : index - 1;
}

/** Da por contado el caso cuyo resultado se está dejando. */
function tellCurrent() {
  const current = caseAt(index);
  if (current?.result === index) told = [...told.filter(entry => entry !== current), current];
}

/** Muestra el toque que causa el cambio de pantalla. Sin movimiento termina enseguida. */
function tap(marker) {
  marker.classList.add('tapped');
  const animations = document.hidden ? [] : marker.getAnimations({subtree: true});
  // Una navegación nueva puede cancelar el toque: el viaje sigue igual.
  return Promise.allSettled(animations.map(animation => animation.finished));
}

/** Olvida las decisiones tomadas: «Anterior» y «Siguiente» dejan de repetirlas. */
function forgetDecisions() {
  decided.length = 0;
  undecided.length = 0;
}

/** Un salto a otro lugar de la presentación empieza un camino nuevo: las flechas siguen desde ahí. */
function jump(target) {
  if (!slides[target]) return;
  forgetDecisions();
  tellCurrent();
  if (target === 0) told = [];
  if (target > (cases.at(-1)?.result ?? target)) told = [...route];
  navigate(target);
}

/** Muestra `target`. `back` deshace un paso y por eso no repite el toque. */
function navigate(target, {back = false, origin} = {}) {
  if (target === index || !slides[target]) return;
  if (back) told = told.filter(({result}) => result !== target);
  index = target;
  visited.add(index);
  if (isOutcome(slides[index])) lastResult = index;
  renderControls();
  const turn = ++journey;
  const marker = !back && points.querySelector(`[data-target="${target}"]`);
  if (marker) tap(marker).then(() => { if (turn === journey) depart(target, {back, origin}); });
  else depart(target, {back, origin});
}

/** Inicia el viaje desde la escena visible hasta `target`. */
function depart(target, {back, origin}) {
  // Ir y volver durante un toque deja la escena donde estaba.
  if (shown === target) return;
  // Entre dos casos importa si se avanza o se vuelve, no su número: se pueden contar en otro orden.
  const [current, upcoming] = [caseAt(shown), caseAt(target)];
  const changesCase = boardIndex >= 0 && current && upcoming && current !== upcoming;
  const move = changesCase ? (back ? 'back' : 'advance') : DeckStage.relate(place(shown), place(target));
  const pairs = [screenAt(shown, target), screenAt(target, shown)].every(screen => screen !== undefined);
  // En una portada la pantalla no se separa de su teléfono: viajan juntos, en perspectiva.
  const partsScreen = !isStatement(shown) && !isStatement(target);
  const leavesBoard = shown === boardIndex;
  const staysInPlace = ['advance', 'back'].includes(move) && hasScreen(shown) && hasScreen(target);
  if (leavesBoard) carryScreen(screenAt(target));
  DeckStage.travel({from: shown, to: target, move, leaving: scene, reuses: true, rises: Boolean(changesCase), origin: leavesBoard ? undefined : origin,
    anchored: staysInPlace && (isFailing(shown) === isFailing(target) || 'moving'),
    shares: key => pairs && (key !== 'screen' || partsScreen), update: () => {
    const from = shown;
    renderScene();
    if (index === boardIndex) carryScreen(screenAt(from));
    scene.querySelector('h1').focus({preventScroll: true});
    scrollTo(0, 0);
    return scene;
  }});
}

/** En el tablero, solo la pantalla del caso de `position` es la misma que la del teléfono grande. */
function carryScreen(position) {
  const current = position === undefined ? undefined : caseAt(position);
  for (const frame of scene.querySelectorAll('#cases .frame')) {
    const matches = current && Number(frame.dataset.result) === current.result && hasScreen(current.result);
    const [device, screen] = [frame, frame.querySelector('img')];
    if (matches) {
      Object.assign(device.dataset, {morph: 'device', morphKind: 'stretch'});
      Object.assign(screen.dataset, {morph: 'screen', morphKind: 'pane'});
    } else {
      delete device.dataset.morph;
      if (screen) delete screen.dataset.morph;
    }
  }
}

/** Expectativas antes de empezar: qué sale bien, qué puede fallar y cómo se muestra cada caso. */
function renderCases(locale, strings) {
  const board = document.querySelector('#cases');
  board.hidden = index !== boardIndex;
  board.replaceChildren();
  if (board.hidden) return;
  const sizes = ['success', 'error'].map(outcome => cases.filter(({result}) => slides[result].kind === outcome).length);
  board.classList.toggle('dense', Math.max(...sizes) > BOARD.largePerGroup);
  const nextStart = caseAt(following())?.start;
  for (const [outcome, title] of [['success', strings.good], ['error', strings.bad]]) {
    const group = document.createElement('section');
    group.className = 'case-group ' + outcome;
    const heading = document.createElement('h2');
    heading.textContent = title;
    const list = document.createElement('div');
    list.className = 'case-list';
    group.style.setProperty('--columns', Math.ceil(sizes[outcome === 'success' ? 0 : 1] / BOARD.rows));
    for (const {start, result} of cases.filter(entry => slides[entry.result].kind === outcome)) {
      const slide = slides[result];
      const button = routeButton(start, '');
      button.className = 'case';
      const frame = document.createElement('span');
      frame.className = 'frame';
      frame.dataset.result = result;
      if (hasScreen(result)) {
        const screen = document.createElement('img');
        screen.alt = '';
        screen.src = slide.image;
        screen.onload = () => frame.style.setProperty('--ratio', screen.naturalWidth / screen.naturalHeight);
        frame.append(screen);
      } else frame.classList.add('empty');
      const name = document.createElement('b');
      name.textContent = slide[locale].title;
      const status = document.createElement('small');
      status.textContent = [slide.mode && strings[slide.mode], !hasScreen(result) && strings.missing].filter(Boolean).join(' · ');
      const isNext = start === nextStart;
      button.classList.toggle('up-next', isNext);
      for (const [applies, className, label] of [[visited.has(result), 'seen', '✓ ' + strings.seen], [isNext, 'next', '→ ' + strings.upNext]]) {
        if (!applies) continue;
        const mark = document.createElement('span');
        mark.className = className;
        mark.textContent = (status.textContent ? ' · ' : '') + label;
        status.append(mark);
      }
      const caption = document.createElement('span');
      caption.className = 'caption';
      caption.append(name, status);
      button.append(frame, caption);
      list.append(button);
    }
    group.append(heading, list);
    board.append(group);
  }
}

/**
 * Botón que lleva a otra escena.
 * @param {() => Element} [origin] Elemento desde el que crece el destino. Lo tiene una decisión, y «Anterior» vuelve de ella.
 */
function routeButton(target, label, origin) {
  const button = document.createElement('button');
  button.type = 'button';
  button.textContent = label;
  button.onclick = () => {
    if (dialog.open) dialog.close();
    if (!origin) return jump(target);
    decided.push({from: index, to: target});
    undecided.length = 0;
    navigate(target, {origin: origin()});
  };
  return button;
}

/** El punto y la opción textual conducen al mismo caso sin modificar la evidencia. */
function renderChoices(slide, locale, strings, hasImage) {
  choices.replaceChildren();
  // Los números solo hacen falta para unir varios puntos con sus opciones.
  const numbered = slide.choices.filter(choice => choice.point).length > 1;
  points.replaceChildren();
  document.querySelector('#decisions').hidden = !slide.choices.length;
  const question = document.querySelector('#decisions h2');
  question.textContent = strings.decide;
  question.hidden = slide.choices.length < 2;
  slide.choices.forEach((choice, position) => {
    const target = choice.target - 1;
    let marker;
    const button = routeButton(target, choice[locale], () => marker ?? button);
    const ordinal = String(position + 1);
    if (numbered) button.dataset.order = ordinal;
    choices.append(button);
    if (!hasImage || !choice.point) return;
    marker = routeButton(target, numbered ? ordinal : '', () => marker);
    marker.dataset.target = target;
    marker.setAttribute('aria-label', choice[locale]);
    marker.style.left = choice.point[0] * 100 + '%';
    marker.style.top = choice.point[1] * 100 + '%';
    marker.onfocus = marker.onmouseenter = () => button.classList.add('linked');
    marker.onblur = marker.onmouseleave = () => button.classList.remove('linked');
    button.onfocus = button.onmouseenter = () => marker.classList.add('linked');
    button.onblur = button.onmouseleave = () => marker.classList.remove('linked');
    points.append(marker);
  });
}

function renderSummary(locale, strings) {
  const summary = document.querySelector('#summary');
  summary.hidden = slides[index].kind !== 'closing' || visited.size < 2;
  summary.replaceChildren();
  if (!summary.hidden) {
    const title = document.createElement('h2');
    title.textContent = strings.summary;
    summary.append(title);
    for (const position of visited) {
      if (position !== index) summary.append(routeButton(position, slides[position][locale].title));
    }
  }
}

function openMap() {
  const locale = selectedLanguage();
  const strings = labels[locale];
  document.querySelector('#dialog-title').textContent = strings.map;
  details.replaceChildren(...slides.map((slide, position) => {
    const button = routeButton(position, slide[locale].title);
    button.dataset.order = String(position + 1);
    if (position === index) button.setAttribute('aria-current', 'step');
    const status = document.createElement('small');
    status.textContent = strings[slide.kind] + (visited.has(position) ? ' · ✓ ' + strings.visited : '');
    button.append(status);
    return button;
  }));
  dialog.showModal();
}

/** Título, posición y botones: cambian al instante, también durante un viaje. */
function renderControls() {
  const language = selectedLanguage();
  const strings = labels[language];
  document.documentElement.lang = language;
  document.title = slides[index][language].title;
  const {mode} = slides[index];
  kind.textContent = strings[slides[index].kind] + (mode ? ' · ' + strings[mode] : '');
  const home = document.querySelector('#board');
  home.hidden = boardIndex < 0;
  home.disabled = index === boardIndex;
  home.textContent = strings.cases;
  document.querySelector('.count').textContent = (index + 1) + ' / ' + slides.length;
  DeckStage.showProgress(slides.length, index, visited);
  for (const key of ['map', 'reset']) document.getElementById(key).textContent = strings[key];
  previous.disabled = !slides[preceding()];
  next.disabled = !slides[following()];
  previous.setAttribute('aria-label', strings.previous);
  next.setAttribute('aria-label', strings.next);
}

/** Dibuja la escena de `index`. */
function renderScene() {
  shown = index;
  const language = selectedLanguage();
  const slide = slides[index];
  const copy = slide[language];
  const strings = labels[language];
  scene.querySelector('h1').textContent = copy.title;
  scene.querySelector('.exit.main p').textContent = copy.body;
  document.querySelector('#result').textContent = isOutcome(slide) ? strings.result : slide.kind === 'step' ? strings.does : strings[slide.kind];
  document.querySelector('#action').hidden = !copy.action;
  document.querySelector('#action h2').textContent = strings.action;
  document.querySelector('#action p').textContent = copy.action || '';
  const hasImage = hasScreen(index);
  const verdict = scene.querySelector('.verdict');
  verdict.hidden = !isOutcome(slide);
  verdict.textContent = slide.kind === 'error' ? strings.bad : strings.good;
  verdict.classList.toggle('error', slide.kind === 'error');
  scene.classList.toggle('board', index === boardIndex);
  scene.classList.toggle('failing', isFailing(index));
  const statement = isStatement(index);
  const screen = statement ? coverScreen(index) : hasImage ? index : undefined;
  const figure = scene.querySelector('figure');
  scene.classList.toggle('bold', statement);
  scene.classList.toggle('paper', !statement);
  figure.hidden = screen === undefined;
  figure.toggleAttribute('data-bleed', statement);
  image.alt = copy.alt || '';
  if (screen === undefined) image.removeAttribute('src');
  else if (image.getAttribute('src') !== slides[screen].image) image.src = slides[screen].image;
  scene.querySelector('figcaption').textContent = copy.source || '';
  note.textContent = slide.failed ? strings.failed : copy.reason ? strings.missing + ' · ' + copy.reason : '';
  note.hidden = !note.textContent;
  renderChoices(slide, language, strings, hasImage);
  renderSummary(language, strings);
  renderCases(language, strings);
  document.querySelector('#close').setAttribute('aria-label', strings.close);
}

function render() {
  renderControls();
  renderScene();
}

image.onerror = () => {
  if (!image.hasAttribute('src')) return;
  slides[screenAt(shown)].failed = true;
  render();
};
document.querySelector('fieldset').onchange = render;
const goBack = () => {
  const target = preceding();
  if (decided.at(-1)?.to === index) undecided.push(decided.pop());
  navigate(target, {back: true});
};
const goForward = () => {
  const target = following();
  if (undecided.at(-1)?.from === index) decided.push(undecided.pop());
  tellCurrent();
  navigate(target);
};
previous.onclick = goBack;
next.onclick = goForward;
document.querySelector('#board').onclick = () => jump(boardIndex);
document.querySelector('#map').onclick = openMap;
document.querySelector('#close').onclick = () => dialog.close();
document.querySelector('#reset').onclick = () => {
  lastResult = undefined;
  visited.clear();
  visited.add(0);
  forgetDecisions();
  told = [];
  if (index === 0) render();
  else jump(0);
};
DeckStage.bindKeys({next: goForward, previous: goBack, first: () => jump(0), last: () => jump(slides.length - 1)});
render();

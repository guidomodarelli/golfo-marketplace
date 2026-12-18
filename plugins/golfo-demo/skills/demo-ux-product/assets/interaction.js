const slides = JSON.parse(document.querySelector('#slides').textContent);
const labels = {
  es: {map:'Explorar', reset:'Reiniciar', zoom:'Ampliar captura', enlarge:'Tamaño original', fit:'Ajustar', close:'Cerrar', visited:'Visitado',
       decide:'Elegí cómo seguir', summary:'Tu recorrido', intro:'Apertura', step:'Recorrido', success:'Éxito', error:'Error', closing:'Cierre',
       result:'Qué ve la persona', action:'Qué puede hacer', previous:'Anterior', next:'Siguiente', missing:'Sin captura', failed:'No se pudo abrir la captura'},
  'pt-BR': {map:'Explorar', reset:'Reiniciar', zoom:'Ampliar captura', enlarge:'Tamanho original', fit:'Ajustar', close:'Fechar', visited:'Visitado',
       decide:'Escolha como seguir', summary:'Seu percurso', intro:'Abertura', step:'Percurso', success:'Sucesso', error:'Erro', closing:'Encerramento',
       result:'O que a pessoa vê', action:'O que pode fazer', previous:'Anterior', next:'Próximo', missing:'Sem captura', failed:'Não foi possível abrir a captura'}
};
const initial = Number(location.hash.slice(1));
let index = Number.isInteger(initial) && initial > 0 && initial <= slides.length ? initial - 1 : 0;
const previous = document.querySelector('#previous');
const next = document.querySelector('#next');
const image = document.querySelector('img');
const note = document.querySelector('aside');
const kind = document.querySelector('#kind');
const trail = [];
const visited = new Set([index]);
const dialog = document.querySelector('dialog');
const details = document.querySelector('#details');
const choices = document.querySelector('#choices');
const points = document.querySelector('#points');
const motion = matchMedia('(prefers-reduced-motion: reduce)');
const selectedLanguage = () => document.querySelector('input:checked').value;

/** Vuelve por las decisiones reales, incluso cuando un error lleva a un paso anterior. */
function navigate(target, direction = 'forward') {
  if (target === index || !slides[target]) return;
  if (direction === 'forward') {
    trail.push(index);
    if (trail.length > 200) trail.shift();
  }
  index = target;
  visited.add(index);
  render();
  document.querySelector('h1').focus({preventScroll:true});
  window.scrollTo(0, 0);
  if (motion.matches) return;
  const offset = 12 * (direction === 'forward' ? 1 : -1);
  document.querySelectorAll('h1, figure, .exit, #decisions, #summary').forEach((element, order) => {
    element.getAnimations().forEach(animation => animation.cancel());
    element.animate([
      {opacity:0, transform:'translateX(' + offset + 'px)'},
      {opacity:1, transform:'none'}
    ], {duration:260, delay:order * 28, easing:'cubic-bezier(.2,.8,.2,1)', fill:'backwards'});
  });
}

function routeButton(target, label) {
  const button = document.createElement('button');
  button.textContent = label;
  button.onclick = () => {
    if (dialog.open) dialog.close();
    navigate(target);
  };
  return button;
}

/** El punto y la opción textual conducen al mismo caso sin modificar la evidencia. */
function renderChoices(slide, locale, strings, hasImage) {
  choices.replaceChildren();
  document.querySelectorAll('.exit .n').forEach((badge, position) => {
    badge.textContent = slide.choices.length ? ['●', '↗'][position] : String(position + 1);
  });
  points.replaceChildren();
  document.querySelector('#decisions').hidden = !slide.choices.length;
  document.querySelector('#decisions h2').textContent = strings.decide;
  slide.choices.forEach((choice, position) => {
    const target = choice.target - 1;
    const button = routeButton(target, choice[locale]);
    const ordinal = String(position + 1);
    button.dataset.order = ordinal;
    choices.append(button);
    if (!hasImage || !choice.point) return;
    const marker = routeButton(target, ordinal);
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

function renderProgress(locale, strings) {
  const progress = document.querySelector('#progress');
  progress.replaceChildren();
  slides.forEach((slide, position) => {
    const segment = document.createElement('span');
    segment.classList.toggle('seen', visited.has(position));
    segment.classList.toggle('current', position === index);
    progress.append(segment);
  });
  const summary = document.querySelector('#summary');
  summary.hidden = slides[index].kind !== 'closing' || !trail.length;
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

function openDialog(mode) {
  const locale = selectedLanguage();
  const strings = labels[locale];
  details.replaceChildren();
  details.className = mode;
  document.querySelector('#dialog-title').textContent = mode === 'zoom' ? slides[index][locale].title : strings.map;
  if (mode === 'zoom') {
    const enlarged = image.cloneNode();
    enlarged.removeAttribute('style');
    const viewport = document.createElement('div');
    viewport.className = 'viewport';
    viewport.tabIndex = 0;
    viewport.append(enlarged);
    const toggle = document.createElement('button');
    toggle.textContent = strings.enlarge;
    toggle.onclick = enlarged.onclick = () => {
      const expanded = enlarged.classList.toggle('expanded');
      toggle.textContent = expanded ? strings.fit : strings.enlarge;
    };
    details.append(viewport, document.querySelector('figcaption').textContent, toggle);
  } else {
    slides.forEach((slide, position) => {
      const button = routeButton(position, slide[locale].title);
      button.dataset.order = String(position + 1);
      if (position === index) button.setAttribute('aria-current', 'step');
      const status = document.createElement('small');
      status.textContent = strings[slide.kind] + (visited.has(position) ? ' · ✓ ' + strings.visited : '');
      button.append(status);
      details.append(button);
    });
  }
  dialog.showModal();
}

function render() {
  const language = selectedLanguage();
  const slide = slides[index];
  const copy = slide[language];
  const strings = labels[language];
  document.documentElement.lang = language;
  document.title = document.querySelector('h1').textContent = copy.title;
  document.querySelector('p').textContent = copy.body;
  const outcome = ['success', 'error', 'step'].includes(slide.kind);
  document.querySelector('#result').textContent = outcome ? strings.result : strings[slide.kind];
  document.querySelector('#action').hidden = !copy.action;
  document.querySelector('#action h2').textContent = strings.action;
  document.querySelector('#action p').textContent = copy.action || '';
  kind.textContent = strings[slide.kind];
  const hasImage = Boolean(slide.image && !slide.failed);
  document.querySelector('main').classList.toggle('illustrated', hasImage);
  document.querySelector('figure').hidden = !hasImage;
  image.alt = copy.alt || '';
  if (!hasImage) image.removeAttribute('src');
  else if (image.getAttribute('src') !== slide.image) image.src = slide.image;
  document.querySelector('figcaption').textContent = copy.source || '';
  note.textContent = slide.failed ? strings.failed : copy.reason ? strings.missing + ' · ' + copy.reason : '';
  note.hidden = !note.textContent;
  document.querySelector('output').textContent = (index + 1) + ' / ' + slides.length;
  renderChoices(slide, language, strings, hasImage);
  renderProgress(language, strings);
  for (const key of ['map', 'reset', 'zoom']) document.getElementById(key).textContent = strings[key];
  document.querySelector('#close').setAttribute('aria-label', strings.close);
  previous.disabled = !trail.length && index === 0;
  next.disabled = index === slides.length - 1;
  previous.setAttribute('aria-label', strings.previous);
  next.setAttribute('aria-label', strings.next);
}
image.onerror = () => {
  if (!image.hasAttribute('src')) return;
  slides[index].failed = true;
  render();
};
document.querySelector('fieldset').onchange = render;
previous.onclick = () => navigate(trail.pop() ?? index - 1, 'back');
next.onclick = () => navigate(index + 1);
document.querySelector('#map').onclick = () => openDialog('map');
document.querySelector('#zoom').onclick = () => openDialog('zoom');
document.querySelector('#close').onclick = () => dialog.close();
document.querySelector('#reset').onclick = () => {
  trail.length = 0;
  visited.clear();
  visited.add(0);
  if (index === 0) render();
  else navigate(0, 'back');
};
document.addEventListener('keydown', event => {
  if (dialog.open || event.target.closest('fieldset') || event.altKey || event.metaKey || event.ctrlKey) return;
  if (event.key === 'ArrowRight') next.click();
  if (event.key === 'ArrowLeft') previous.click();
});
render();

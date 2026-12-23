/**
 * Mueve la cámara entre láminas. Todo viaje se puede interrumpir: cada elemento parte de donde se lo ve en ese
 * momento, así avanzar y volver enseguida continúa el movimiento en vez de empezar otro.
 * View Transitions no sirve para esto: una transición nueva termina de golpe la anterior.
 */
const DeckMotion = (() => {
  const root = document.documentElement;
  const space = document.querySelector('.space');
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
  const OWN = 'deck-motion';
  const FADE_OUT = .26;
  const FADE_IN_DELAY = .2;
  const TILT_PEAK = .38;
  const INTERRUPTED_PACE = .7;
  /** Desde esta parte del ancho, una lámina corrida solo asoma su margen. */
  const OUT_OF_SIGHT = .95;
  const PROPERTIES = ['translate', 'scale', 'rotate', 'opacity', 'transform', 'boxShadow'];
  /** Láminas en escena: la que llega y las que todavía se ven. Vacío cuando no hay viaje. */
  let layers = [];
  let journeyNumber = 0;
  /** Propiedades que el viaje actual ya resolvió para cada elemento. */
  let resolved = new Map();

  const token = name => getComputedStyle(root).getPropertyValue(name).trim();
  const numbers = (value, fallback) => value && value !== 'none' ? value.match(/-?[\d.]+(?:e-?\d+)?/g).map(Number) : fallback;
  const pair = value => { const [x, y = 0] = numbers(value, [0, 0]); return [x, y]; };
  const isVisible = element => element.getClientRects().length > 0;
  const own = () => document.getAnimations().filter(animation => animation.id === OWN);

  /** Estado visible de cada elemento en movimiento. */
  function capture() {
    const state = new Map();
    for (const {effect: {target}} of own()) {
      if (state.has(target)) continue;
      const style = getComputedStyle(target);
      state.set(target, Object.fromEntries(PROPERTIES.map(property => [property, style[property]])));
    }
    return state;
  }

  /** Pasa el estado de una lámina a otra con la misma estructura. */
  function transfer(state, from, to) {
    const [sources, targets] = [from, to].map(sheet => [...sheet.querySelectorAll('*')]);
    sources.forEach((source, position) => {
      if (!state.has(source) || !targets[position]) return;
      state.set(targets[position], state.get(source));
      targets[position].style.transformOrigin = source.style.transformOrigin;
    });
  }

  function move(element, property, values, timing) {
    if (!resolved.has(element)) resolved.set(element, new Set());
    resolved.get(element).add(property);
    if (values.every(value => value === values[0]) && ['none', '0px 0px', '0% 0%', '1', '1 1'].includes(String(values[0]))) return;
    element.animate({[property]: values, ...(timing.offset && {offset: timing.offset})},
      {duration: timing.duration, delay: timing.delay ?? 0, easing: timing.easing, fill: 'both', id: OWN});
  }

  function createLayer(key, sheet) {
    const paper = document.createElement('div');
    paper.className = `sheet-paper leaving slide ${sheet.classList.contains('bold') ? 'bold' : 'paper'}`;
    space.append(paper);
    return {key, sheet, paper, isCopy: false, isFading: false};
  }

  /** Ubicación en reposo, en píxeles de la escena y sin la inclinación propia del elemento. */
  function rest(element) {
    const fit = parseFloat(token('--fit')) || 1;
    const inline = element.style.transform;
    element.style.transform = 'none';
    const [box, frame] = [element.getBoundingClientRect(), space.getBoundingClientRect()];
    element.style.transform = inline;
    return {x: (box.left - frame.left) / fit, y: (box.top - frame.top) / fit, width: box.width / fit, height: box.height / fit,
      tilt: getComputedStyle(element).transform, shadow: getComputedStyle(element).boxShadow};
  }
  const center = ({x, y, width, height}) => [x + width / 2, y + height / 2];

  const partsOf = sheet => new Map([...sheet.querySelectorAll('[data-morph]')].filter(isVisible)
    .map(element => [element.dataset.morph, element]));

  /** Bloques más grandes que no contienen una parte compartida: esos se funden y las partes viajan. */
  function blocks(node, parts) {
    return [...node.children].flatMap(child => {
      if (parts.has(child)) return [];
      return [...parts].some(part => child.contains(part)) ? blocks(child, parts) : [child];
    });
  }

  /** Saca una lámina de la escena y la deja como estaba antes del viaje. */
  function release({sheet, paper, isCopy}) {
    paper.remove();
    if (isCopy) {
      sheet.remove();
      return;
    }
    sheet.hidden = sheet.classList.contains('leaving');
    sheet.inert = false;
    sheet.classList.remove('leaving', 'bare', 'unclipped');
    sheet.querySelectorAll('.flying').forEach(part => part.classList.remove('flying'));
    sheet.querySelectorAll('[style*="transform-origin"],[style*="visibility"]').forEach(element => {
      element.style.transformOrigin = '';
      element.style.visibility = '';
    });
  }

  /** Deja solo la lámina de destino, quieta. */
  function land() {
    own().forEach(animation => animation.cancel());
    layers.forEach(release);
    document.querySelectorAll('.pane-copy').forEach(copy => copy.remove());
    layers = [];
    delete root.dataset.move;
    delete root.dataset.anchored;
  }

  /** Separa del teléfono las pantallas que se ven en él, para que sigan su camino aunque cambie la lámina. */
  function detachPanes(screen, state, scene) {
    if (!screen) return undefined;
    const positionOf = element => pair(state.get(element)?.translate);
    const copies = [...screen.parentElement.querySelectorAll('.pane-copy')].map(element => ({element, position: positionOf(element)}));
    copies.forEach(({element}) => element.remove());
    const image = screen.cloneNode();
    image.dataset.scene = scene;
    return {image, position: positionOf(screen), copies};
  }

  /** Cambia la pantalla del teléfono: la que llega empuja a la que sale, de costado (`axis` 0) o hacia arriba (1). */
  function changePane({panes, screen, scene, axis, way, timing}) {
    const {image, position, copies} = panes;
    const source = screen.getAttribute('src');
    let start = position;
    let outgoing = copies;
    if (image.getAttribute('src') !== source) {
      // Dos escenas pueden mostrar la misma imagen: solo vuelve la pantalla de la escena a la que se vuelve.
      const same = copies.find(({element}) => element.dataset.scene === String(scene));
      const taken = [position, ...copies.map(copy => copy.position)].map(place => place[axis]);
      if (same) start = same.position;
      else start = position.map((value, side) => side !== axis ? value : way > 0 ? Math.max(...taken) + 100 : Math.min(...taken) - 100);
      image.className = 'pane-copy';
      ['id', 'alt', 'style'].forEach(name => image.removeAttribute(name));
      delete image.dataset.morph;
      // Las que ya salieron del teléfono no vuelven a verse.
      outgoing = [...copies.filter(copy => copy !== same && copy.position.every(value => Math.abs(value) < 100)), {element: image, position}];
    }
    screen.parentElement.prepend(...outgoing.map(({element}) => element));
    const translate = place => place.map(value => `${value}%`).join(' ');
    for (const {element, position: from} of [{element: screen, position: start}, ...outgoing]) {
      move(element, 'translate', [translate(from), translate(from.map((value, side) => value - start[side]))], timing);
    }
  }

  /**
   * Lleva la cámara de la lámina visible a otra. Un pedido nuevo cambia el rumbo desde donde está la imagen.
   * @param {object} journey
   * @param {number} journey.from Identifica la lámina visible.
   * @param {number} journey.to Identifica el destino. Si todavía se lo ve, vuelve desde ahí.
   * @param {string} journey.move Viaje que devuelve `relate`.
   * @param {HTMLElement} journey.leaving Lámina visible.
   * @param {() => HTMLElement} journey.update Muestra el destino y devuelve su lámina.
   * @param {boolean} [journey.reuses] `update` cambia el contenido de la misma lámina: la que sale necesita una copia.
   * @param {(key:string) => boolean} [journey.shares] Dice si una parte de la lámina que sale también está en el
   *   destino. Sin pareja no se separa de su lámina.
   * @param {boolean|'moving'} [journey.anchored] La lámina queda quieta y solo cambia el objeto que muestra. Con
   *   `moving`, ese objeto también cambia de lugar.
   * @param {boolean} [journey.rises] La pantalla nueva del teléfono sube en vez de entrar de costado.
   * @param {Element} [journey.origin] Elemento desde el que crece el detalle.
   */
  function travel({from, to, move: gesture, leaving, update, reuses = false, shares = () => true, anchored = false, rises = false, origin}) {
    if (reducedMotion.matches || document.hidden) {
      land();
      update();
      return;
    }
    const isInterrupted = layers.length > 0;
    resolved = new Map();
    const way = gesture === 'back' ? -1 : 1;
    const pans = ['advance', 'back'].includes(gesture) && !anchored;
    const isZoom = ['deepen', 'surface'].includes(gesture);
    root.dataset.move = gesture;
    if (anchored) root.dataset.anchored = anchored === true ? '' : anchored;
    else delete root.dataset.anchored;

    if (!isInterrupted) layers = [createLayer(from, leaving)];
    const state = capture();
    own().forEach(animation => animation.cancel());
    const xOf = layer => pair(state.get(layer.paper)?.translate)[0];
    const current = layers.find(layer => layer.sheet === leaving);
    const currentX = xOf(current);

    // Dónde se ve ahora cada parte compartida.
    const before = new Map([...partsOf(leaving)].filter(([key]) => shares(key)).map(([key, element]) => {
      const box = rest(element);
      const moving = state.get(element);
      const [shiftX, shiftY] = pair(moving?.translate);
      const [scaleX, scaleY = scaleX] = numbers(moving?.scale, [1]);
      const [x, y] = center(box);
      return [key, {element, x: currentX + x + shiftX, y: y + shiftY, width: box.width * scaleX, height: box.height * scaleY,
        tilt: moving?.transform ?? box.tilt, shadow: moving?.boxShadow ?? box.shadow}];
    }));
    const originPoint = origin && center(rest(origin));

    const returning = layers.find(layer => layer.key === to && layer !== current);
    // Con cambios muy seguidos se pide otra lámina antes de ver la anterior: el destino nuevo ocupa su lugar en la fila.
    const isSkipped = layer => layer !== returning && Math.abs(xOf(layer)) > space.offsetWidth * OUT_OF_SIGHT &&
      ![...layer.sheet.querySelectorAll('.flying')].some(part => part.style.visibility !== 'hidden' &&
        (layer !== current || !shares(part.dataset.morph)));
    const skipped = returning ? [] : layers.filter(isSkipped);
    layers = layers.filter(layer => !skipped.includes(layer));
    const isCurrentSkipped = skipped.includes(current);
    const panes = detachPanes(partsOf(leaving).get('screen'), state, from);
    const cleanLiveSheet = () => {
      for (const element of leaving.querySelectorAll('*')) {
        state.delete(element);
        element.style.transformOrigin = '';
        element.style.visibility = '';
        element.classList.remove('flying');
      }
    };
    if (reuses && !isCurrentSkipped) {
      const copy = leaving.cloneNode(true);
      transfer(state, leaving, copy);
      // Dos radios con el mismo nombre se excluyen entre sí: la copia no puede cambiar la elección real.
      copy.querySelectorAll('[name]').forEach(field => field.removeAttribute('name'));
      copy.querySelectorAll('img').forEach(image => { image.decoding = 'sync'; });
      copy.classList.remove('entering');
      copy.setAttribute('aria-hidden', 'true');
      space.append(copy);
      Object.assign(current, {sheet: copy, isCopy: true});
      cleanLiveSheet();
    }
    skipped.forEach(release);
    if (reuses && isCurrentSkipped) cleanLiveSheet();
    if (returning) returning.sheet.inert = false;
    const entering = update();
    if (reuses && returning) {
      transfer(state, returning.sheet, entering);
      returning.sheet.remove();
    }
    const arrival = returning ?? createLayer(to, entering);
    Object.assign(arrival, {sheet: entering, isCopy: false, isFading: false});
    if (!returning) layers.push(arrival);
    if (!pans) current.isFading = true;
    for (const {sheet} of layers) {
      const isArrival = sheet === entering;
      sheet.hidden = false;
      sheet.inert = !isArrival;
      sheet.classList.add('bare');
      sheet.classList.toggle('leaving', !isArrival);
    }
    entering.querySelectorAll('[style*="visibility"]').forEach(element => { element.style.visibility = ''; });

    const parts = new Map([...partsOf(entering)].filter(([key, element]) => before.has(key) &&
      // Una parte dentro de otra ya viaja con ella.
      !element.parentElement.closest('[data-morph]')));
    const after = new Map([...parts].map(([key, element]) => [key, rest(element)]));
    entering.classList.toggle('unclipped', parts.size > 0);

    const carriesDevice = parts.has('device') && anchored !== true;
    const pace = parseFloat(token(carriesDevice ? '--carry-time' : '--travel-time')) * (isInterrupted ? INTERRUPTED_PACE : 1);
    const timing = {duration: pace, easing: token(isInterrupted ? '--ease-interrupted' : carriesDevice ? '--ease-carry' : '--ease-travel')};
    const fadeOut = {duration: pace * FADE_OUT, easing: 'linear'};
    const fadeIn = {duration: pace * (1 - FADE_IN_DELAY), delay: pace * FADE_IN_DELAY, easing: timing.easing};

    // Las láminas son vecinas en una fila. La que llega ocupa un lugar libre, o el que ya tenía, y la fila corre hasta ella.
    const step = space.offsetWidth + parseFloat(token('--sheet-gap'));
    const places = layers.filter(layer => layer !== arrival).map(xOf);
    const arrivalX = returning ? xOf(arrival) : !pans || !places.length ? currentX : way > 0 ? Math.max(...places) + step : Math.min(...places) - step;
    const paperOrder = [...space.querySelectorAll('.sheet-paper')];
    for (const layer of layers) {
      const x = layer === arrival ? arrivalX : xOf(layer);
      for (const element of [layer.paper, layer.sheet]) move(element, 'translate', [`${x}px 0px`, `${x - arrivalX}px 0px`], timing);
      const opacity = Number(state.get(layer.paper)?.opacity ?? (layer === arrival && !returning && !pans ? 0 : 1));
      const isCovering = layer.isFading && paperOrder.indexOf(layer.paper) > paperOrder.indexOf(arrival.paper);
      move(layer.paper, 'opacity', [opacity, layer === arrival ? 1 : isCovering ? 0 : opacity], fadeOut);
    }

    // El zoom usa el elemento tocado o, si no, la parte compartida de la lámina menos profunda.
    const [sharedKey] = parts.keys();
    const shallow = gesture === 'deepen' ? before.get(sharedKey) : after.get(sharedKey);
    const focus = originPoint ?? (shallow && (gesture === 'deepen' ? [shallow.x, shallow.y] : center(shallow))) ??
      [space.offsetWidth / 2, space.offsetHeight / 2];
    const depth = Number(token('--depth'));
    const contentDepth = Number(token('--depth-content'));
    const scaleOf = element => numbers(state.get(element)?.scale, [1])[0];
    const opacityOf = (element, initial) => Number(state.get(element)?.opacity ?? initial);

    for (const layer of layers) {
      if (layer === arrival) continue;
      const hidden = new Set([...layer.sheet.querySelectorAll('[data-morph]')].filter(element => parts.has(element.dataset.morph)));
      hidden.forEach(element => { element.style.visibility = 'hidden'; });
      const items = blocks(layer.sheet, hidden).filter(isVisible);
      const boxes = isZoom && layer === current ? items.map(rest) : [];
      items.forEach((element, position) => {
        const opacity = opacityOf(element, 1);
        const scale = scaleOf(element);
        move(element, 'opacity', [opacity, layer.isFading ? 0 : opacity], fadeOut);
        const recedes = layer === current && isZoom && !state.get(element);
        if (recedes) element.style.transformOrigin = `${focus[0] - boxes[position].x}px ${focus[1] - boxes[position].y}px`;
        move(element, 'scale', [scale, recedes ? (gesture === 'deepen' ? depth : 1 / depth) : scale], timing);
      });
    }

    const flying = new Set(parts.values());
    const isNew = !returning && !pans;
    for (const element of blocks(entering, flying).filter(isVisible)) {
      const arrivesFrom = isNew && isZoom ? (gesture === 'deepen' ? 1 / contentDepth : contentDepth) : 1;
      const start = opacityOf(element, isNew ? 0 : 1);
      move(element, 'opacity', [start, 1], isNew ? fadeIn : timing);
      move(element, 'scale', [state.has(element) ? scaleOf(element) : arrivesFrom, 1], isNew ? fadeIn : timing);
    }

    for (const [key, element] of parts) {
      const [old, target] = [before.get(key), after.get(key)];
      const [x, y] = center(target);
      const scaleX = old.width / target.width;
      const scaleY = element.dataset.morphKind === 'stretch' ? old.height / target.height : scaleX;
      element.classList.add('flying');
      move(element, 'translate', [`${old.x - x - arrivalX}px ${old.y - y}px`, '0px 0px'], timing);
      move(element, 'scale', [`${scaleX} ${scaleY}`, '1 1'], timing);
      if (old.tilt !== target.tilt) move(element, 'transform', [old.tilt, target.tilt], timing);
      if (old.shadow !== target.shadow) move(element, 'boxShadow', [old.shadow, target.shadow], timing);
    }
    const axis = rises ? 1 : 0;
    const screen = parts.has('device') && parts.get('device').querySelector('[data-morph=screen]');
    const stayingScreen = !isCurrentSkipped && partsOf(current.sheet).get('screen');
    if (panes && screen) changePane({panes, screen, scene: to, axis, way, timing});
    else if (panes && stayingScreen) changePane({panes, screen: stayingScreen, scene: from, axis, way, timing});
    const turned = numbers(state.get(space)?.rotate, [0]).at(-1);
    const pulled = scaleOf(space);
    if (pans) {
      const tilted = {...timing, offset: [0, TILT_PEAK, 1], easing: 'ease-in-out'};
      move(space, 'rotate', [`y ${turned}deg`, `y ${parseFloat(token('--camera-turn')) * way}deg`, 'y 0deg'], tilted);
      move(space, 'scale', [pulled, Number(token('--camera-back')), 1], tilted);
    }
    // Lo que venía en movimiento y no forma parte de este viaje termina de llegar a su lugar.
    for (const [element, style] of state) {
      if (!element.isConnected || !isVisible(element)) continue;
      for (const property of PROPERTIES) {
        if (!resolved.get(element)?.has(property)) move(element, property, [style[property], getComputedStyle(element)[property]], timing);
      }
    }

    document.querySelectorAll('.entering').forEach(other => other.classList.remove('entering'));
    entering.classList.add('entering');
    const number = ++journeyNumber;
    Promise.allSettled(own().map(animation => animation.finished)).then(() => { if (number === journeyNumber) land(); });
  }

  return {travel};
})();

/** Escena común: escala, controles, atajos y qué viaje corresponde entre dos láminas. El movimiento está en motion.js. */
const DeckStage = (() => {
  const root = document.documentElement;
  const CANVAS = {width: 1280, height: 720, minimumFit: .5};
  const QUIET_AFTER_MS = 3000;

  /** Escala la escena a la pantalla. El modo fluido se reacomoda en pantallas chicas y solo crece en las grandes. */
  function fit() {
    const scale = Math.min(innerWidth / CANVAS.width, innerHeight / CANVAS.height);
    root.style.setProperty('--fit', Math.max(root.dataset.fit === 'canvas' ? CANVAS.minimumFit : 1, scale));
  }

  /**
   * Elige el viaje según la ubicación de las láminas. Por eso volver siempre deshace lo que hizo avanzar.
   * @param {{index:number, level:number}} from
   * @param {{index:number, level:number}} to
   */
  function relate(from, to) {
    if (to.level > from.level) return 'deepen';
    if (to.level < from.level) return 'surface';
    return to.index > from.index ? 'advance' : 'back';
  }

  /** Dibuja el recorrido al pie. */
  function showProgress(total, current, visited) {
    document.querySelector('.progress').replaceChildren(...Array.from({length: total}, (_, position) => {
      const segment = document.createElement('span');
      segment.classList.toggle('seen', visited.has(position));
      segment.classList.toggle('current', position === current);
      return segment;
    }));
  }

  /** Atajos comunes. Un campo, un diálogo o el botón enfocado conservan sus propias teclas. */
  function bindKeys({next, previous, first, last}) {
    const actions = {ArrowRight: next, PageDown: next, ' ': next, ArrowLeft: previous, PageUp: previous, Home: first, End: last};
    document.addEventListener('keydown', event => {
      const action = actions[event.key];
      if (!action || event.altKey || event.metaKey || event.ctrlKey || document.querySelector('dialog[open]')) return;
      if (event.target.closest('input,textarea,select,[tabindex="0"]')) return;
      if (event.key === ' ' && (event.shiftKey || event.target.closest('button,a'))) return;
      event.preventDefault();
      action();
    });
  }

  /** Esconde los controles mientras se presenta. Las teclas de avance no los traen de vuelta. */
  function quietControls() {
    let timer;
    const wake = () => {
      delete root.dataset.quiet;
      clearTimeout(timer);
      timer = setTimeout(() => { root.dataset.quiet = ''; }, QUIET_AFTER_MS);
    };
    addEventListener('pointermove', event => { if (event.movementX || event.movementY) wake(); });
    addEventListener('pointerdown', wake);
    addEventListener('keydown', event => { if (event.key === 'Tab') wake(); });
    wake();
  }

  quietControls();
  addEventListener('resize', fit);
  fit();
  return {travel: DeckMotion.travel, relate, showProgress, bindKeys};
})();

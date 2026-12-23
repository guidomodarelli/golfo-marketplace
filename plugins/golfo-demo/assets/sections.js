/** Navegación de un deck con todas sus láminas en el documento. Sin JavaScript se leen una debajo de la otra. */
(() => {
  const sheets = [...document.querySelectorAll('.space > [data-slide]')];
  const previous = document.querySelector('#previous');
  const next = document.querySelector('#next');
  if (!previous || !next) return;
  const places = sheets.map((sheet, index) => ({index, level: Number(sheet.dataset.level)}));
  const visited = new Set();
  const fromAddress = () => {
    const number = Number(location.hash.slice(1));
    return Number.isInteger(number) && number >= 1 && number <= sheets.length ? number - 1 : 0;
  };
  let index = fromAddress();

  /** Muestra la lámina de `index`. */
  function render() {
    sheets.forEach((sheet, position) => { sheet.hidden = position !== index; });
    return sheets[index];
  }

  function renderControls() {
    const sheet = sheets[index];
    visited.add(index);
    document.title = sheet.dataset.title;
    document.querySelector('.kicker').textContent = sheet.dataset.kicker;
    document.querySelector('.count').textContent = (index + 1) + ' / ' + sheets.length;
    previous.disabled = index === 0;
    next.disabled = index === sheets.length - 1;
    DeckStage.showProgress(sheets.length, index, visited);
  }

  function rememberAddress() {
    try {
      history.replaceState(null, '', '#' + (index + 1));
    } catch {
      // Un iframe con sandbox no deja cambiar la dirección. La navegación no depende de ella.
    }
  }

  function goTo(target) {
    if (target === index || !sheets[target]) return;
    const from = index;
    index = target;
    renderControls();
    rememberAddress();
    DeckStage.travel({from, to: target, move: DeckStage.relate(places[from], places[target]), leaving: sheets[from],
      shares: key => Boolean(sheets[target].querySelector(`[data-morph="${key}"]`)), update: () => {
      const sheet = render();
      sheet.querySelector('h1').focus({preventScroll: true});
      return sheet;
    }});
  }

  previous.onclick = () => goTo(index - 1);
  next.onclick = () => goTo(index + 1);
  addEventListener('hashchange', () => goTo(fromAddress()));
  DeckStage.bindKeys({next: () => goTo(index + 1), previous: () => goTo(index - 1),
    first: () => goTo(0), last: () => goTo(sheets.length - 1)});
  render();
  renderControls();
})();

// Buscador y señalador Heritage
/** @file Connects the DESIGN.md reader template to the manual's navigation and language. */
(function () {
  'use strict';
  const navigation = window.HeritageNavigation;
  const header = document.querySelector('.doc-header');
  const template = document.getElementById('heritage-reader');
  const pill = document.querySelector('.section-pill');
  if (!navigation || !header || !template || !pill || !window.HTMLDialogElement?.prototype.showModal) return;
  const entries = navigation.sections();
  if (!entries.length) return;

  const { text, shortcuts } = navigation;
  const fragment = template.content.cloneNode(true);
  const dialog = fragment.querySelector('.folio-palette');
  const input = dialog.querySelector('input');
  const results = dialog.querySelector('[role=listbox]');
  const status = dialog.querySelector('[role=status]');
  const clear = dialog.querySelector('.folio-clear');
  const close = dialog.querySelector('.folio-close');
  const launcher = fragment.querySelector('.folio-search');
  const theme = fragment.querySelector('.folio-theme');
  const tools = fragment.querySelector('.folio-tools');
  const indexButton = tools.querySelector('.folio-index');
  const progress = tools.querySelector('.folio-progress');
  const bookmark = fragment.querySelector('.folio-bookmark');
  const bookmarks = new Map();
  const root = document.documentElement;
  let marked = null;
  let options = [];
  let active = -1;
  let index = [];

  // Preserve existing listeners and the single set of language, menu and stage controls.
  tools.querySelector('.folio-links').append(...document.querySelectorAll('body > .menu-back, body > .lang-switch'));
  const stages = document.querySelector('.stage-bar');
  if (stages) tools.querySelector('.folio-controls').prepend(stages);
  document.body.prepend(tools);
  header.append(fragment.querySelector('.folio-book'));
  indexButton.addEventListener('click', navigation.openIndex);
  dialog.querySelector('.folio-query').prepend(launcher.querySelector('svg').cloneNode(true));
  document.body.append(dialog);

  /** Updates the position in the currently visible document, including stage changes.
   * @returns {void} Sets a unitless fraction on a decorative line.
   */
  function updateProgress() {
    const distance = root.scrollHeight - window.innerHeight;
    progress.style.transform = 'scaleX(' + (distance > 0 ? Math.min(1, Math.max(0, window.scrollY / distance)) : 0) + ')';
  }
  window.addEventListener('scroll', updateProgress, { passive: true });
  window.addEventListener('resize', updateProgress);
  new ResizeObserver(updateProgress).observe(document.body);
  updateProgress();

  for (const entry of entries) {
    if (!entry.numberElement) continue;
    const button = bookmark.cloneNode(true);
    entry.numberElement.append(button);
    bookmarks.set(entry, button);
    button.addEventListener('click', () => {
      if (marked) bookmarks.get(marked).setAttribute('aria-pressed', 'false');
      marked = marked === entry ? null : entry;
      button.setAttribute('aria-pressed', String(Boolean(marked)));
      navigation.announce(marked ? text('readerSaved', entry) : text('readerRemoved'));
    });
  }

  function labelTheme() {
    theme.title = text(root.classList.contains('folio-night') ? 'readerDay' : 'readerNight');
    theme.setAttribute('aria-label', theme.title);
  }

  function toggleTheme() {
    root.classList.toggle('folio-night');
    labelTheme();
  }

  theme.addEventListener('click', toggleTheme);

  function localize() {
    labelTheme();
    const label = text('readerSearch');
    tools.setAttribute('aria-label', text('readerBar'));
    indexButton.querySelector('span').textContent = text('readerContents');
    indexButton.title = text('readerIndex') + ' · ' + shortcuts.index;
    launcher.querySelector('span').textContent = label;
    launcher.querySelector('kbd').textContent = shortcuts.search;
    launcher.setAttribute('aria-label', label);
    launcher.title = label + ' · ' + shortcuts.search;
    for (const [entry, button] of bookmarks) {
      button.title = text('readerBookmark', entry);
      button.setAttribute('aria-label', button.title);
    }
    dialog.setAttribute('aria-label', label);
    input.setAttribute('aria-label', label);
    input.placeholder = text('readerPrompt');
    results.setAttribute('aria-label', text('contents'));
    close.setAttribute('aria-label', text('close'));
    clear.textContent = text('readerClear');
    dialog.querySelector('.folio-help').textContent = text('readerHelp');
    if (dialog.open) refreshIndex();
  }
  localize();

  /** Reserves the full bar height even when optional controls wrap or text is enlarged.
   * @returns {void} Keeps the reading surface below the fixed navigation.
   */
  function measureBar() {
    root.style.setProperty('--folio-bar-height', tools.offsetHeight + 'px');
  }
  measureBar();
  new ResizeObserver(measureBar).observe(tools);
  document.addEventListener('heritage:language-change', localize);

  /** Folds Spanish and Portuguese accents without treating the query as a regular expression.
   * @param {string} value - Title, passage or query.
   * @returns {string} Case-insensitive search key.
   */
  function fold(value) {
    return value.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '');
  }

  const PASSAGES = 'p, li:not(.step-item), .step-label, .step-desc, summary, dt, dd, th, td, .figcap';
  const EXCLUDED = 'script, style, .app-frame, .mockup, .example-box, .practice, .glossary-mentions, [aria-hidden=true], .visually-hidden, button, input, textarea, select, output, [contenteditable]';

  /** Reads authored prose without indexing interactive controls or embedded captures.
   * @param {Element} section - A section, including one hidden by staged reading.
   * @returns {{value: string, key: string, block: Element}[]} Searchable passages for this invocation.
   */
  function passages(section) {
    const items = [];
    for (const block of section.querySelectorAll(PASSAGES)) {
      if (block.closest(EXCLUDED) || block.closest('[hidden]:not([data-stage-hidden])')) continue;
      const copy = block.cloneNode(true);
      copy.querySelectorAll(EXCLUDED + ', [hidden], ul, ol, details').forEach((node) => node.remove());
      const value = copy.textContent.replace(/\s+/g, ' ').trim().normalize('NFC');
      if (value) items.push({ value, key: fold(value), block });
    }
    return items;
  }

  /** Returns to the same section URL as the index, including in a document viewer.
   * @param {object} entry - Live section from HeritageNavigation.
   * @param {Element} [passage] - Matching prose inside the section.
   * @returns {void} Reveals the correct stage before measuring the heading.
   */
  function visit(entry, passage) {
    if (passage) {
      for (let parent = passage.closest('details'); parent; parent = parent.parentElement.closest('details')) {
        parent.open = true;
      }
      passage.classList.add('folio-match');
      entry.heading.addEventListener('blur', () => passage.classList.remove('folio-match'), { once: true });
    }
    navigation.scrollTo(entry.heading, true);
  }

  function refreshIndex() {
    index = entries.map((entry) => ({
      entry, label: entry.title, prefix: entry.number, key: fold(entry.title), run: () => visit(entry)
    }));
    render();
  }

  function actions() {
    const commands = [
      { label: text('readerIndex'), prefix: '☰', hint: shortcuts.index, run: navigation.openIndex },
      { label: text(root.classList.contains('folio-large') ? 'readerReset' : 'readerLarger'), prefix: 'Aa', run: navigation.toggleReadingSize },
      { label: theme.title, prefix: root.classList.contains('folio-night') ? '☀' : '☾', run: toggleTheme },
      { label: text('backToTop'), prefix: '↑', run: () => navigation.scrollTo(header, true) }
    ];
    if (marked) commands.unshift({ label: text('readerReturn'), prefix: '↗', detail: marked.title, run: () => visit(marked) });
    return commands;
  }

  /** Prefers titles over body hits and keeps document order within each group.
   * @param {string} query - Folded input, possibly an empty string.
   * @returns {object[]} One result per section, with a short excerpt around the first body hit.
   */
  function findSections(query) {
    const titles = [];
    const excerpts = [];
    const contextLength = 44;
    for (const item of index) {
      if (item.key.includes(query) || item.prefix === query) {
        titles.push(item);
        continue;
      }
      // Visiting a command or scrolling the unfiltered list needs no full-text index.
      item.passages ??= passages(item.entry.section);
      const passage = item.passages.find(({ key }) => key.includes(query));
      if (!passage) continue;
      const start = Math.max(0, passage.key.indexOf(query) - contextLength);
      const end = passage.key.indexOf(query) + query.length + contextLength;
      const detail = (start ? '…' : '') + passage.value.slice(start, end) + (end < passage.value.length ? '…' : '');
      excerpts.push({ ...item, detail, run: () => visit(item.entry, passage.block) });
    }
    return titles.concat(excerpts);
  }

  /** Keeps DOM focus on the combobox while moving the visible selection.
   * @param {number} position - Requested index, wrapping at both ends.
   * @returns {void} Synchronizes the live option and its accessible state.
   */
  function select(position) {
    if (!options.length) return;
    options[active]?.node.setAttribute('aria-selected', 'false');
    active = (position + options.length) % options.length;
    const { node } = options[active];
    node.setAttribute('aria-selected', 'true');
    input.setAttribute('aria-activedescendant', node.id);
    node.scrollIntoView({ block: 'nearest', behavior: 'instant' });
  }

  /** Adds emphasis without parsing document text or user input as markup.
   * @param {Element} element - Destination for the text and optional mark.
   * @param {string} value - Original title or excerpt.
   * @param {string} query - Accent-insensitive query.
   * @returns {void} Only modifies the option being built.
   */
  function highlight(element, value, query) {
    value = value.normalize('NFC');
    const start = query ? fold(value).indexOf(query) : -1;
    if (start < 0) { element.textContent = value; return; }
    const mark = document.createElement('mark');
    mark.textContent = value.slice(start, start + query.length);
    element.append(value.slice(0, start), mark, value.slice(start + query.length));
  }

  function render() {
    const query = fold(input.value.trim());
    const commands = actions().filter((command) => fold(command.label).includes(query));
    const sections = findSections(query);
    const groups = [[text('readerActions'), commands], [text('readerSections'), sections]];
    if (query) groups.reverse();
    options = [];
    active = -1;
    results.replaceChildren();
    input.removeAttribute('aria-activedescendant');
    for (const [label, list] of groups) {
      if (!list.length) continue;
      const group = document.createElement('div');
      group.setAttribute('role', 'group');
      group.setAttribute('aria-label', label);
      const heading = document.createElement('div');
      heading.className = 'folio-group';
      heading.setAttribute('aria-hidden', 'true');
      heading.textContent = label;
      group.append(heading);
      for (const item of list) {
        const node = document.createElement('div');
        node.id = 'folio-option-' + options.length;
        node.setAttribute('role', 'option');
        node.setAttribute('aria-selected', 'false');
        const prefix = document.createElement('span');
        prefix.className = 'folio-prefix';
        prefix.textContent = item.prefix;
        if (!item.key) prefix.setAttribute('aria-hidden', 'true');
        const title = document.createElement('span');
        highlight(title, item.label, query);
        if (item.detail) {
          const detail = document.createElement('small');
          highlight(detail, item.detail, query);
          title.append(detail);
        }
        node.append(prefix, title);
        if (item.hint) {
          const hint = document.createElement('kbd');
          hint.textContent = item.hint;
          node.append(hint);
        }
        options.push({ node, run: item.run });
        group.append(node);
      }
      results.append(group);
    }
    status.textContent = options.length ? text('readerCount', { count: options.length }) : text('readerEmpty');
    status.classList.toggle('visually-hidden', Boolean(options.length));
    clear.hidden = Boolean(options.length);
    results.scrollTop = 0;
    select(0);
  }

  // On mobile the keyboard can shrink the visual viewport without changing CSS viewport units.
  function fitKeyboard() {
    if (dialog.open && window.visualViewport) dialog.style.setProperty('--folio-viewport', window.visualViewport.height + 'px');
  }
  window.visualViewport?.addEventListener('resize', fitKeyboard);

  function open() {
    if (document.querySelector('dialog[open]')) return;
    input.value = '';
    dialog.showModal();
    fitKeyboard();
    input.focus({ preventScroll: true });
    refreshIndex();
  }

  function choose(option) {
    if (!option) return;
    dialog.close();
    option.run();
  }

  launcher.addEventListener('click', open);
  close.addEventListener('click', () => dialog.close());
  clear.addEventListener('click', () => { input.value = ''; input.focus(); render(); });
  dialog.addEventListener('close', () => {
    if (dialog.open) return;
    input.value = '';
    results.replaceChildren();
    input.removeAttribute('aria-activedescendant');
    options = [];
    index = [];
  });
  dialog.addEventListener('click', (event) => {
    if (event.target === dialog) dialog.close();
  });
  results.addEventListener('click', (event) => {
    const node = event.target.closest('[role=option]');
    choose(options.find((option) => option.node === node));
  });
  input.addEventListener('input', render);
  dialog.addEventListener('keydown', (event) => {
    if (event.isComposing) return;
    if (event.key === 'Tab') {
      event.preventDefault();
      const controls = clear.hidden ? [input, close] : [input, close, clear];
      const step = event.shiftKey ? -1 : 1;
      controls[(controls.indexOf(event.target) + step + controls.length) % controls.length].focus();
    } else if (event.target === input && !event.altKey && !event.metaKey && !event.ctrlKey && !event.shiftKey) {
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        select(active + (event.key === 'ArrowDown' ? 1 : -1));
      } else if (event.key === 'Enter') {
        event.preventDefault();
        choose(options[active]);
      }
    }
  });
  document.addEventListener('keydown', (event) => {
    if (event.repeat || event.shiftKey || event.altKey || event.ctrlKey === event.metaKey ||
        event.key.toLowerCase() !== 'k' || navigation.shortcutBlocked(event)) return;
    event.preventDefault();
    open();
  });
})();

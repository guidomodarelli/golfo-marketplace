/**
 * Interaction recorder: measures the interaction cost of a task walked in a real browser.
 *
 * Evaluate this file in the page (a JavaScript tool of the agent's browser, `page.evaluate`, or
 * Playwright's `page.addInitScript({ path })`). It installs `window.interactionRecorder`:
 *
 *   interactionRecorder.start('Cargar producto (antes)')   // resets and starts recording
 *   ... walk the task: clicks, typing, scroll, navigation ...
 *   const before = interactionRecorder.stop()               // stops and returns the report
 *   interactionRecorder.compare(before, after)              // metric by metric deltas
 *
 * What it records, per task:
 * - pointer actions (`pointerdown`), the straight-line distance between consecutive ones and the
 *   Fitts index of difficulty of each move, log2(distance / target size + 1), plus the targets under
 *   24 CSS px (WCAG 2.5.8);
 * - the target of each pointer action: the closest interactive element, else the outermost block with
 *   a pointer cursor (a clickable card), else the page background, which adds travel but no difficulty;
 * - keystrokes, split into typed characters (printable keys in a text field, plus text inserted
 *   without key events, the way automation tools type) and command keys (Enter, Escape, arrows,
 *   shortcuts, and printable keys outside a text field). Typed characters are only counted, never
 *   stored, so passwords and personal data stay out of the report;
 * - hand switches between pointer and keyboard, scroll gestures and scrolled pixels;
 * - layers opened (dialogs, menus, listboxes, open popovers) and the screens visited (pathname and
 *   search), with the ones visited more than once (back and forth);
 * - a physical time estimate with the Keystroke-Level Model operators (pointing plus button press,
 *   keystroke, homing). Mental preparation is not inferable from events and is left out.
 *
 * The state lives in sessionStorage, so a recording survives full-page navigations as long as the
 * script runs again on the new document (addInitScript does it on its own). Evaluating the file
 * twice in the same document does not attach the listeners twice.
 *
 * @returns {object} The `window.interactionRecorder` API.
 */
(() => {
  const RECORDER_VERSION = '1.0.0';
  const STORAGE_KEY = 'interaction-recorder:state';
  /** Keystroke-Level Model operator times in seconds (Card, Moran and Newell; Kieras's average typist). */
  const KLM_SECONDS = Object.freeze({ point: 1.1, buttonPress: 0.2, keystroke: 0.28, homing: 0.4 });
  /** WCAG 2.5.8 Target Size (Minimum), level AA. */
  const MINIMUM_TARGET_SIZE_PX = 24;
  /** Scroll events closer than this belong to the same gesture. */
  const SCROLL_GESTURE_GAP_MS = 150;
  const LABEL_MAX_LENGTH = 40;
  const MODIFIER_KEYS = new Set(['Shift', 'Control', 'Alt', 'Meta', 'CapsLock', 'AltGraph', 'Fn', 'OS']);
  const INTERACTIVE_SELECTOR = [
    'button', 'a[href]', 'input', 'select', 'textarea', 'summary', 'label',
    '[role="button"]', '[role="link"]', '[role="option"]', '[role="menuitem"]', '[role="menuitemcheckbox"]',
    '[role="menuitemradio"]', '[role="tab"]', '[role="checkbox"]', '[role="radio"]', '[role="switch"]',
    '[role="combobox"]', '[role="slider"]', '[role="gridcell"]', '[tabindex]:not([tabindex="-1"])',
  ].join(', ');
  const LAYER_SELECTOR = 'dialog[open], [role="dialog"], [role="alertdialog"], [role="menu"], [role="listbox"]';
  /** Input types that do not take typed text: a printable key on them is a shortcut, not typing. */
  const NON_TEXT_INPUT_TYPES = new Set(['button', 'checkbox', 'color', 'file', 'hidden', 'image', 'radio', 'range', 'reset', 'submit']);
  /** `input` events that insert typed text (not paste, drop, undo or IME composition steps). */
  const TYPED_INPUT_TYPES = new Set(['insertText', 'insertReplacementText']);
  const PAGE_BACKGROUND_LABEL = 'fondo de la página';
  const KEY_NAMES = Object.freeze({ ' ': 'Space' });
  const NUMERIC_METRICS = Object.freeze([
    'pointerActions', 'pointerTravelPx', 'meanIndexOfDifficulty', 'maxIndexOfDifficulty', 'keystrokes',
    'typedCharacters', 'commandKeys', 'handSwitches', 'scrollGestures', 'scrolledPx', 'layersOpened',
    'screenChanges', 'estimatedPhysicalSeconds',
  ]);

  if (window.interactionRecorder && window.interactionRecorder.version === RECORDER_VERSION) {
    return window.interactionRecorder;
  }

  /**
   * Builds an empty recording.
   *
   * @param {string} label Name of the task being measured.
   * @returns {object} Fresh recording state.
   */
  const createState = (label) => ({
    label,
    recording: true,
    startedAt: Date.now(),
    stoppedAt: null,
    pointerActions: 0,
    pointerTravelPx: 0,
    indexesOfDifficulty: [],
    smallTargets: [],
    lastPointer: null,
    keystrokes: 0,
    typedCharacters: 0,
    commandKeys: 0,
    pendingTypedKeydowns: 0,
    lastInputKind: null,
    handSwitches: 0,
    scrollGestures: 0,
    scrolledPx: 0,
    lastScrollAt: 0,
    openLayers: 0,
    layersOpened: 0,
    screensVisited: [currentScreen()],
    steps: [],
  });

  /** @returns {string} The current screen: pathname plus search, without the hash. */
  function currentScreen() {
    return `${window.location.pathname}${window.location.search}`;
  }

  /**
   * Reads the recording persisted for this tab.
   *
   * @returns {object|null} The stored state, or null when there is none or it cannot be read.
   */
  const loadState = () => {
    try {
      const stored = window.sessionStorage.getItem(STORAGE_KEY);
      return stored ? JSON.parse(stored) : null;
    } catch (storageError) {
      console.warn('interactionRecorder:loadState failed to read sessionStorage; recording only in memory', storageError);
      return null;
    }
  };

  let state = loadState();

  /** Persists the recording so it survives a full-page navigation. */
  const saveState = () => {
    try {
      window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(state));
    } catch (storageError) {
      console.warn('interactionRecorder:saveState failed to write sessionStorage; a full navigation will lose the recording', storageError);
    }
  };

  /**
   * Short, readable name of an element for the report.
   *
   * @param {Element} element Element that received the interaction.
   * @returns {string} Accessible name, visible text, name or tag.
   */
  const describeElement = (element) => {
    if (isPageBackground(element)) return PAGE_BACKGROUND_LABEL;
    const accessibleName = element.getAttribute('aria-label')
      || (element.labels && element.labels[0] && element.labels[0].textContent)
      || element.textContent
      || element.getAttribute('name')
      || element.getAttribute('placeholder')
      || element.id
      || element.tagName.toLowerCase();
    const normalized = accessibleName.replace(/\s+/g, ' ').trim();
    return normalized.length > LABEL_MAX_LENGTH ? `${normalized.slice(0, LABEL_MAX_LENGTH - 1)}…` : normalized;
  };

  /**
   * Tells whether a pointer action landed on the page itself instead of a control.
   *
   * @param {Element} element Element under the pointer.
   * @returns {boolean} True for the root and body elements.
   */
  function isPageBackground(element) {
    return element === document.documentElement || element === document.body;
  }

  /**
   * Finds what the pointer was aiming at: the closest interactive element; if there is none, the
   * outermost block with a pointer cursor (a clickable card or a `div` with a click handler); if there
   * is none either, the page background.
   *
   * @param {EventTarget|null} eventTarget Target of the `pointerdown` event.
   * @returns {Element} The aimed element, or the root element for the page background.
   */
  const findPointerTarget = (eventTarget) => {
    if (!(eventTarget instanceof Element)) return document.documentElement;
    const interactive = eventTarget.closest(INTERACTIVE_SELECTOR);
    if (interactive) return interactive;
    const hasPointerCursor = (element) => element instanceof Element && !isPageBackground(element)
      && window.getComputedStyle(element).cursor === 'pointer';
    let clickable = null;
    for (let element = eventTarget; element && !isPageBackground(element); element = element.parentElement) {
      if (hasPointerCursor(element)) {
        clickable = element;
        // The cursor is inherited: climb to the outermost element of the pointer-cursor chain.
        while (hasPointerCursor(clickable.parentElement)) clickable = clickable.parentElement;
        break;
      }
    }
    return clickable || document.documentElement;
  };

  /**
   * Tells whether an element takes typed text, so a printable key on it is typing and not a shortcut.
   *
   * @param {EventTarget|null} element Target of the keyboard event.
   * @returns {boolean} True for text fields, text areas and editable content.
   */
  const isTextEntry = (element) => {
    if (!(element instanceof Element)) return false;
    if (element instanceof HTMLTextAreaElement) return true;
    if (element instanceof HTMLInputElement) return !NON_TEXT_INPUT_TYPES.has(element.type);
    return element.isContentEditable === true;
  };

  /**
   * Adds typed characters to the typing step of a field, or opens a new one.
   *
   * @param {string} field Name of the field that received the text.
   * @param {number} characters How many characters were typed.
   */
  const addTypingStep = (field, characters) => {
    const previousStep = state.steps[state.steps.length - 1];
    if (previousStep && previousStep.kind === 'typing' && previousStep.field === field) previousStep.characters += characters;
    else state.steps.push({ kind: 'typing', field, characters });
  };

  /**
   * Tells whether an element is rendered and visible.
   *
   * @param {Element} element Candidate layer.
   * @returns {boolean} True when it takes up space on screen.
   */
  const isVisible = (element) => (typeof element.checkVisibility === 'function'
    ? element.checkVisibility()
    : element.getClientRects().length > 0);

  /** @returns {number} Dialogs, menus, listboxes and open popovers visible right now. */
  const countOpenLayers = () => {
    const layers = new Set([...document.querySelectorAll(LAYER_SELECTOR)].filter(isVisible));
    try {
      document.querySelectorAll(':popover-open').forEach((popover) => layers.add(popover));
    } catch (selectorError) {
      // Browsers without the Popover API have no open popovers to count.
    }
    return layers.size;
  };

  /** Updates the screens visited and the layers opened since the last event. */
  const observeContext = () => {
    const screen = currentScreen();
    if (state.screensVisited[state.screensVisited.length - 1] !== screen) {
      state.screensVisited.push(screen);
      state.steps.push({ kind: 'screen', screen });
    }
    const openLayers = countOpenLayers();
    if (openLayers > state.openLayers) state.layersOpened += openLayers - state.openLayers;
    state.openLayers = openLayers;
  };

  /**
   * Counts a switch between pointer and keyboard.
   *
   * @param {'pointer'|'keyboard'} inputKind Input used by the current event.
   */
  const trackHandSwitch = (inputKind) => {
    if (state.lastInputKind && state.lastInputKind !== inputKind) state.handSwitches += 1;
    state.lastInputKind = inputKind;
  };

  /**
   * Records a pointer action with its distance from the previous one and its Fitts difficulty.
   *
   * @param {PointerEvent} event The `pointerdown` event.
   */
  const handlePointerDown = (event) => {
    if (!state || !state.recording) return;
    observeContext();
    trackHandSwitch('pointer');
    const target = findPointerTarget(event.target);
    const onBackground = isPageBackground(target);
    const box = target.getBoundingClientRect();
    const targetSize = onBackground ? 0 : Math.min(box.width, box.height);
    const label = describeElement(target);
    const position = { x: event.clientX, y: event.clientY };
    const step = { kind: 'pointer', target: label, screen: currentScreen() };
    if (!onBackground) step.targetSizePx = Math.round(targetSize);
    if (state.lastPointer) {
      const distance = Math.hypot(position.x - state.lastPointer.x, position.y - state.lastPointer.y);
      state.pointerTravelPx += distance;
      step.distancePx = Math.round(distance);
      // A click on the background has no target size: it adds travel but no Fitts difficulty.
      if (targetSize > 0) {
        const indexOfDifficulty = Math.log2(distance / targetSize + 1);
        state.indexesOfDifficulty.push(indexOfDifficulty);
        step.indexOfDifficulty = Number(indexOfDifficulty.toFixed(2));
      }
    }
    if (targetSize > 0 && targetSize < MINIMUM_TARGET_SIZE_PX && !state.smallTargets.includes(label)) {
      state.smallTargets.push(label);
    }
    state.lastPointer = position;
    state.pointerActions += 1;
    state.pendingTypedKeydowns = 0;
    state.steps.push(step);
    saveState();
  };

  /**
   * Records a keystroke. A printable key in a text field is typing: counted and merged into one step
   * per field, its value never stored. Any other key, or a printable key outside a text field, is a
   * command (Enter, Escape, arrows, shortcuts).
   *
   * @param {KeyboardEvent} event The `keydown` event.
   */
  const handleKeyDown = (event) => {
    if (!state || !state.recording || event.repeat || MODIFIER_KEYS.has(event.key)) return;
    observeContext();
    trackHandSwitch('keyboard');
    state.keystrokes += 1;
    const field = event.target instanceof Element ? describeElement(event.target) : 'document';
    // A dead key (an accent before its letter) is one more keystroke of the same typing.
    if (event.key === 'Dead') {
      saveState();
      return;
    }
    const hasCommandModifier = event.ctrlKey || event.metaKey || event.altKey;
    if (event.key.length === 1 && !hasCommandModifier && isTextEntry(event.target)) {
      state.typedCharacters += 1;
      state.pendingTypedKeydowns += 1;
      addTypingStep(field, 1);
    } else {
      state.commandKeys += 1;
      const modifiers = [event.ctrlKey && 'Control', event.metaKey && 'Meta', event.altKey && 'Alt', event.shiftKey && 'Shift']
        .filter(Boolean);
      state.steps.push({ kind: 'key', key: [...modifiers, KEY_NAMES[event.key] || event.key].join('+'), field });
    }
    saveState();
  };

  /**
   * Counts text inserted without a keydown, which is how browser automation tools usually type and how
   * characters missing from the keyboard layout arrive. Text already counted by its keydown is skipped.
   *
   * @param {InputEvent} event The `input` event of a text field.
   */
  const handleInput = (event) => {
    if (!state || !state.recording || !TYPED_INPUT_TYPES.has(event.inputType) || !event.data) return;
    const insertedCharacters = [...event.data].length;
    const alreadyCounted = Math.min(state.pendingTypedKeydowns, insertedCharacters);
    state.pendingTypedKeydowns -= alreadyCounted;
    const uncountedCharacters = insertedCharacters - alreadyCounted;
    if (uncountedCharacters === 0) return;
    observeContext();
    trackHandSwitch('keyboard');
    state.keystrokes += uncountedCharacters;
    state.typedCharacters += uncountedCharacters;
    addTypingStep(event.target instanceof Element ? describeElement(event.target) : 'document', uncountedCharacters);
    saveState();
  };

  const lastScrollPositions = new WeakMap();

  /**
   * Records scrolling: gestures (bursts of scroll events) and scrolled pixels.
   *
   * @param {Event} event The `scroll` event of the document or of a scrollable element.
   */
  const handleScroll = (event) => {
    if (!state || !state.recording) return;
    const scroller = event.target === document ? document.scrollingElement || document.documentElement : event.target;
    if (!(scroller instanceof Element)) return;
    const previous = lastScrollPositions.get(scroller) || { top: 0, left: 0 };
    const current = { top: scroller.scrollTop, left: scroller.scrollLeft };
    lastScrollPositions.set(scroller, current);
    state.scrolledPx += Math.abs(current.top - previous.top) + Math.abs(current.left - previous.left);
    const now = Date.now();
    if (now - state.lastScrollAt > SCROLL_GESTURE_GAP_MS) {
      state.scrollGestures += 1;
      state.steps.push({ kind: 'scroll', screen: currentScreen() });
    }
    state.lastScrollAt = now;
    saveState();
  };

  /**
   * Remembers the scroll position of every scroller already scrolled before the recording, so the
   * first gesture counts only its own pixels.
   */
  const seedScrollPositions = () => {
    const pageScroller = document.scrollingElement || document.documentElement;
    // An init script runs before the document has a root element: there is nothing scrolled yet.
    if (!pageScroller) return;
    lastScrollPositions.set(pageScroller, { top: pageScroller.scrollTop, left: pageScroller.scrollLeft });
  };

  /**
   * Builds the report of the current recording.
   *
   * @returns {object} Metrics, screens and steps of the task.
   */
  const buildReport = () => {
    if (!state) return null;
    const { indexesOfDifficulty } = state;
    const meanIndexOfDifficulty = indexesOfDifficulty.length
      ? indexesOfDifficulty.reduce((sum, value) => sum + value, 0) / indexesOfDifficulty.length
      : 0;
    const visitCounts = state.screensVisited.reduce((counts, screen) => counts.set(screen, (counts.get(screen) || 0) + 1), new Map());
    const estimatedPhysicalSeconds = state.pointerActions * (KLM_SECONDS.point + KLM_SECONDS.buttonPress)
      + state.keystrokes * KLM_SECONDS.keystroke
      + state.handSwitches * KLM_SECONDS.homing;
    return {
      label: state.label,
      recording: state.recording,
      durationSeconds: Number((((state.stoppedAt || Date.now()) - state.startedAt) / 1000).toFixed(1)),
      pointerActions: state.pointerActions,
      pointerTravelPx: Math.round(state.pointerTravelPx),
      meanIndexOfDifficulty: Number(meanIndexOfDifficulty.toFixed(2)),
      maxIndexOfDifficulty: Number((indexesOfDifficulty.length ? Math.max(...indexesOfDifficulty) : 0).toFixed(2)),
      smallTargets: [...state.smallTargets],
      keystrokes: state.keystrokes,
      typedCharacters: state.typedCharacters,
      commandKeys: state.commandKeys,
      handSwitches: state.handSwitches,
      scrollGestures: state.scrollGestures,
      scrolledPx: Math.round(state.scrolledPx),
      layersOpened: state.layersOpened,
      screenChanges: state.screensVisited.length - 1,
      screensVisited: [...state.screensVisited],
      revisitedScreens: [...visitCounts].filter(([, count]) => count > 1).map(([screen]) => screen),
      estimatedPhysicalSeconds: Number(estimatedPhysicalSeconds.toFixed(1)),
      mentalOperatorsIncluded: false,
      steps: state.steps.map((step) => ({ ...step })),
    };
  };

  const api = {
    version: RECORDER_VERSION,
    /**
     * Resets and starts recording a task.
     *
     * @param {string} [label] Name of the task, e.g. «Cargar producto (antes)».
     * @returns {object} The empty report.
     */
    start(label = 'tarea') {
      state = createState(String(label));
      state.openLayers = countOpenLayers();
      seedScrollPositions();
      saveState();
      return buildReport();
    },
    /**
     * Stops recording and returns the final report.
     *
     * @returns {object|null} Report, or null when nothing was recorded.
     */
    stop() {
      if (!state) return null;
      if (state.recording) {
        observeContext();
        state.recording = false;
        state.stoppedAt = Date.now();
        saveState();
      }
      return buildReport();
    },
    /** @returns {object|null} Report of the recording so far, without stopping it. */
    report() {
      if (state && state.recording) {
        observeContext();
        saveState();
      }
      return buildReport();
    },
    /** @returns {boolean} True while a recording is active. */
    isRecording() {
      return Boolean(state && state.recording);
    },
    /** Discards the recording of this tab. */
    reset() {
      state = null;
      try {
        window.sessionStorage.removeItem(STORAGE_KEY);
      } catch (storageError) {
        console.warn('interactionRecorder:reset failed to clear sessionStorage', storageError);
      }
    },
    /**
     * Compares two reports metric by metric.
     *
     * @param {object} beforeReport Report of the current path.
     * @param {object} afterReport Report of the proposed or implemented path.
     * @returns {Record<string, {before: number, after: number, delta: number}>} Delta per metric (after − before).
     */
    compare(beforeReport, afterReport) {
      if (!beforeReport || !afterReport) {
        throw new TypeError('interactionRecorder:compare needs two reports returned by stop() or report()');
      }
      return Object.fromEntries(NUMERIC_METRICS.map((metric) => {
        const before = Number(beforeReport[metric]) || 0;
        const after = Number(afterReport[metric]) || 0;
        return [metric, { before, after, delta: Number((after - before).toFixed(2)) }];
      }));
    },
  };

  window.addEventListener('pointerdown', handlePointerDown, { capture: true, passive: true });
  window.addEventListener('keydown', handleKeyDown, { capture: true, passive: true });
  window.addEventListener('input', handleInput, { capture: true, passive: true });
  document.addEventListener('scroll', handleScroll, { capture: true, passive: true });
  window.addEventListener('popstate', () => {
    if (state && state.recording) {
      observeContext();
      saveState();
    }
  });
  window.interactionRecorder = api;

  /** Picks up a recording that continues after a full navigation: the new document is a screen change. */
  const resumeRecording = () => {
    if (!state || !state.recording) return;
    seedScrollPositions();
    state.openLayers = countOpenLayers();
    observeContext();
    saveState();
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', resumeRecording, { once: true });
  else resumeRecording();

  return api;
})();

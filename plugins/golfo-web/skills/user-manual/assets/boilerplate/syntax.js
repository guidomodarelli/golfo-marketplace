/** @file Offline lexical highlighting for plain snippets. Never interpret a sample as HTML. */
(function () {
  'use strict';
  const scripting = /\/\/[^\n]*|\/\*[\s\S]*?\*\/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\x60(?:\\.|[^\x60\\])*\x60|\b(?:const|let|var|return|function|if|else|for|while|import|export|from|class|new|async|await|true|false|null|undefined|type|interface|throw|try|catch|default|switch|case|break|of|in)\b|\b[\w$]+(?=\s*\()|\b\d+(?:\.\d+)?\b/g;
  const rules = new Map([
    ['js', scripting], ['javascript', scripting], ['typescript', scripting], ['ts', scripting],
    ['json', /"(?:\\.|[^"\\])*"|\b(?:true|false|null)\b|-?\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?/g],
    ['sql', /--[^\n]*|\/\*[\s\S]*?\*\/|'(?:''|[^'])*'|"[^"]*"|\b(?:select|from|as|join|inner|left|right|on|group|by|where|order|asc|desc|and|or|not|null|true|false|limit|insert|into|values|set|update|delete|distinct|having|is|in)\b|\b\w+(?=\s*\()|\b\d+(?:\.\d+)?\b/gi],
    ['html', /<!--[\s\S]*?-->|<\/?[\w:-]+|"[^"]*"|'[^']*'|[\w:-]+(?=\s*=)/g],
  ]);

  /** Classifies the matched lexeme without changing whitespace or escape sequences.
   * @param {string} token - Exact source substring.
   * @param {string} next - First non-space character after the token.
   * @returns {string} Heritage syntax class.
   */
  function style(token, next) {
    if (/^(?:\/[/*]|--|<!--)/.test(token)) return 'c-comment';
    if (/^["'\x60]/.test(token)) return next === ':' ? 'c-key' : 'c-str';
    if (token.startsWith('<')) return 'c-tag';
    if (/^-?\d/.test(token)) return 'c-num';
    return next === '(' ? 'c-fn' : 'c-key';
  }

  for (const block of document.querySelectorAll('.code-block')) {
    if (block.closest('.mockup, .app-frame, [contenteditable]')) continue;
    const pre = block.querySelector(':scope > pre');
    const source = pre?.querySelector(':scope > code:only-child') || pre;
    if (!source || source.childElementCount) continue;
    const language = block.dataset.language || source.className.match(/\blanguage-([\w-]+)/)?.[1];
    const pattern = rules.get(language?.toLowerCase());
    if (!pattern) continue;
    const text = source.textContent;
    const fragment = document.createDocumentFragment();
    let offset = 0;
    for (const match of text.matchAll(pattern)) {
      const token = match[0];
      fragment.append(text.slice(offset, match.index));
      offset = match.index + token.length;
      const span = document.createElement('span');
      span.className = style(token, text.slice(offset).trimStart()[0]);
      span.textContent = token;
      fragment.append(span);
    }
    fragment.append(text.slice(offset));
    source.replaceChildren(fragment);
  }
})();

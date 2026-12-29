/* Shared shell for the brain-visualization pages.
 *
 * Loaded in <head> by every viewer so that:
 *   - the page follows the Command Centre's Dark / Ivory choice, and
 *   - with ?embed=1 (the Command Centre's Brain Atlas workspace) the long page
 *     header is folded into one "About this view" disclosure, so the figure is
 *     visible without scrolling. Nothing is removed: the text that says what is
 *     measured and what is illustrative stays on the page.
 *
 * The same folding applies when a viewer is framed by another page (the
 * unified atlas frames four of them).
 *
 * No dependencies. Safe to omit: a viewer without it renders as before.
 */
'use strict';

(() => {
  const params = new URLSearchParams(window.location.search);
  const embedded = params.get('embed') === '1' || window.self !== window.top;

  let theme = params.get('theme');
  if (theme !== 'dark' && theme !== 'light') {
    try { theme = window.localStorage.getItem('nts.cc.theme'); } catch { theme = null; }
  }
  if (theme === 'dark' || theme === 'light') {
    document.documentElement.setAttribute('data-theme', theme);
  }

  window.addEventListener('message', (event) => {
    if (event.origin !== window.location.origin) return;
    const data = event.data;
    if (data && data.type === 'nts:theme' && (data.theme === 'dark' || data.theme === 'light')) {
      document.documentElement.setAttribute('data-theme', data.theme);
    }
  });
  if (!embedded) return;

  document.documentElement.classList.add('nt-embed');
  const style = document.createElement('style');
  style.textContent = [
    '.nt-embed, .nt-embed body { margin: 0; }',
    '.nt-embed [class$="-eyebrow"] a { display: none; }',
    '.nt-embed [class$="-eyebrow"] ~ h1 { display: none; }',
    '.nt-embed [class$="-wrap"] { padding-top: 12px; }',
    '.nt-embed .nt-about { margin: 0 0 12px; font-size: 12.5px; }',
    '.nt-embed .nt-about > summary { cursor: pointer; opacity: .75; }',
    '.nt-embed .nt-about[open] > summary { margin-bottom: 8px; }',
  ].join('\n');
  document.head.appendChild(style);

  const INTRO = '.ha-sub, .ha-disclosure, .vf-dek, .vf-caveat, .mg-sub, .fc-sub, .vv-sub, .ua-sub';

  function foldIntro() {
    const blocks = document.querySelectorAll(INTRO);
    if (!blocks.length) return;
    const about = document.createElement('details');
    about.className = 'nt-about';
    const summary = document.createElement('summary');
    summary.textContent = "About this view: what is measured and what is illustrative";
    about.appendChild(summary);
    blocks[0].parentNode.insertBefore(about, blocks[0]);
    blocks.forEach((block) => about.appendChild(block));
  }

  // Hiding the header links leaves their "·" separators behind; drop them too.
  function tidyEyebrow() {
    document.querySelectorAll('[class$="-eyebrow"]').forEach((bar) => {
      bar.querySelectorAll(':scope > span').forEach((group) => {
        if (group.querySelector('a')) group.remove();
      });
      bar.querySelectorAll(':scope > a').forEach((link) => {
        const before = link.previousSibling;
        if (before && before.nodeType === Node.TEXT_NODE) {
          before.textContent = before.textContent.replace(/\s*·\s*$/, '');
        }
        link.remove();
      });
    });
  }

  function onReady() {
    tidyEyebrow();
    foldIntro();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', onReady);
  } else {
    onReady();
  }
})();

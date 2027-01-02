// Mount the companion inside a disclosure, leaving the host in charge of navigation.
// Workspace shortcuts must also work while focus is on the view selector.
export function bindRailShortcuts(root, nav) {
  const rail = typeof root?.querySelector === 'function'
    ? root.querySelector('nav[aria-label="Visualization views"]') : null;
  if (!rail || !nav?.shouldYieldToNativeControl) return () => {};
  const onKey = event => {
    if (!rail.contains(event.target) || nav.shouldYieldToNativeControl(event)) return;
    const buttons = [...rail.querySelectorAll('button[data-view]')];
    if (!buttons.length) return;
    let next;
    if (/^[1-5]$/.test(event.key)) next = buttons[Number(event.key) - 1];
    else if (event.key === '[' || event.key === ']') {
      const current = buttons.findIndex(b => b.getAttribute('aria-pressed') === 'true');
      if (current < 0) return;
      next = buttons[(current + (event.key === ']' ? 1 : -1) + buttons.length) % buttons.length];
    }
    if (!next || next.disabled) return;
    event.preventDefault();
    next.click();
  };
  rail.addEventListener('keydown', onKey);
  return () => rail.removeEventListener('keydown', onKey);
}

export function mountAccessibleHost(doc, api) {
  const root = doc.querySelector('main.workspace');
  const target = doc.getElementById('atlas-accessibility-host');
  if (!root || !target || !api?.attachWorkstationHook) return () => {};
  const instance = api.attachWorkstationHook(root, {
    mountTarget: target, syncHostSelection: false, syncHostStatus: false,
    useHostFocusReturn: true, useHostShortcutDialog: true,
    useHostMotionControl: true, useHostViewKeyboard: true,
    onViewChange: () => {},
  });
  const unbind = bindRailShortcuts(root, doc.defaultView?.NTSSpatialKeyboardNav);
  return () => { unbind(); instance.destroy(); };
}
if (typeof document !== 'undefined') {
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded',
    () => mountAccessibleHost(document, window.NTSSpatialAtlasAdapter), {once:true});
  else mountAccessibleHost(document, window.NTSSpatialAtlasAdapter);
}

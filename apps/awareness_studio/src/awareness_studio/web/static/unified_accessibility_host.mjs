// Mount the companion inside a disclosure, leaving the host in charge of navigation.
export function mountAccessibleHost(doc, api) {
  const root = doc.querySelector('main.workspace');
  const target = doc.getElementById('atlas-accessibility-host');
  if (!root || !target || !api?.attachWorkstationHook) return () => {};
  const instance = api.attachWorkstationHook(root, {
    mountTarget: target, syncHostSelection: false, syncHostStatus: false,
    useHostFocusReturn: true, useHostShortcutDialog: true,
    useHostMotionControl: true, useHostViewKeyboard: true,
    // The existing host owns actual view changes and renderer configuration.
    onViewChange: () => {},
  });
  return () => instance.destroy();
}
if (typeof document !== 'undefined') {
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded',
    () => mountAccessibleHost(document, window.NTSSpatialAtlasAdapter), {once:true});
  else mountAccessibleHost(document, window.NTSSpatialAtlasAdapter);
}

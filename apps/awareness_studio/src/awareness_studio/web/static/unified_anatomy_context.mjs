// Reference metadata only. A matching manifest digest is not registration evidence.
export async function verifyManifest(bytes, expected, cryptoApi = globalThis.crypto) {
  if (!(bytes instanceof ArrayBuffer) || !/^[a-f0-9]{64}$/.test(expected || '') || !cryptoApi?.subtle) return false;
  try {
    const digest = await cryptoApi.subtle.digest('SHA-256', bytes);
    return Array.from(new Uint8Array(digest), x => x.toString(16).padStart(2, '0')).join('') === expected;
  } catch { return false; }
}

export function mountAnatomyContext(doc, env = globalThis) {
  const status = doc.getElementById('anatomy-context-status');
  const detail = doc.getElementById('anatomy-context-detail');
  const selection = doc.getElementById('part-select');
  if (!status || !detail || !selection) return () => {};
  const abort = new AbortController();
  let context = null;
  const show = () => {
    detail.replaceChildren();
    if (!context || !selection.value) return;
    const id = Number(selection.value);
    if (!Number.isSafeInteger(id)) return;
    const result = context.selectStructures({ids:[id]});
    if (!result.ok || result.count !== 1) return;
    const n = result.structures[0];
    const line = doc.createElement('p');
    line.textContent = `${n.label} · ${n.region} · ${n.hemisphere} · ${n.source}`;
    detail.append(line);
  };
  // The host updates the select on a validated iframe selection without firing change.
  const onMessage = e => {
    const frame = doc.getElementById('anatomy-frame');
    if (e.origin === env.location.origin && e.source === frame?.contentWindow &&
        e.data?.namespace === 'nts-atlas' && e.data.frame === 'anatomy' && e.data.type === 'selected') show();
  };
  selection.addEventListener('change', show);
  env.addEventListener('message', onMessage);
  (async () => {
    try {
      const bridge = env.NTSAnatomyRegistrationBridge;
      const provenance = env.NTSAnatomyProvenance;
      if (!bridge || !provenance) throw Error('modules');
      const response = await env.fetch('/static/anatomy/manifest.json', {signal:abort.signal, credentials:'same-origin'});
      if (!response.ok) throw Error('manifest');
      const bytes = await response.arrayBuffer();
      const expected = provenance.COMMITTED_BRAIN_GLB_METADATA.manifest_sha256;
      if (!await verifyManifest(bytes, expected, env.crypto)) throw Error('digest');
      const manifest = JSON.parse(new TextDecoder().decode(bytes));
      const next = bridge.createAtlasRegistrationContext({manifestData:manifest});
      if (!next.ok) throw Error('context');
      if (abort.signal.aborted) return;
      context = next;
      const p = next.target_asset;
      status.textContent = `Reference only · ${p.coordinate_frame} · ${p.units} · orientation ${p.orientation}. Manifest digest matched; no subject registration. ${p.license}`;
      show();
    } catch {
      if (!abort.signal.aborted) status.textContent = 'Reference provenance unavailable or unverified. No registration inferred.';
    }
  })();
  return () => { abort.abort(); context = null; selection.removeEventListener('change', show); env.removeEventListener('message', onMessage); detail.replaceChildren(); };
}

if (typeof document !== 'undefined') {
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => mountAnatomyContext(document), {once:true});
  else mountAnatomyContext(document);
}

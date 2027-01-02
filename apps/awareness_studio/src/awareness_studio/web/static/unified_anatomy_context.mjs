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
  const auditButton = doc.getElementById('anatomy-audit');
  const registrationState = doc.getElementById('anatomy-registration-state');
  if (!status || !detail || !selection) return () => {};
  const abort = new AbortController();
  let context = null, manifest = null, auditing = false, mountedAudit = null;
  const show = () => {
    detail.replaceChildren();
    if (!context || !selection.value) return;
    const id = Number(selection.value);
    if (!Number.isSafeInteger(id)) return;
    const result = context.inspectStructure(id);
    if (!result.ok) return;
    const n = result.structure;
    const line = doc.createElement('p');
    line.textContent = `${n.label} · ${n.region} · ${n.hemisphere} · ${n.source}`;
    detail.append(line);
    const license = doc.createElement('p');
    license.textContent = `Source terms: ${result.provenance_license?.license || 'See atlas attribution'} · Same-region structures: ${result.related.same_region_count}`;
    detail.append(license);
  };
  const audit = async () => {
    if(mountedAudit) {
      const plan=mountedAudit();
      status.textContent=plan?.ok
        ? `Mesh digest matched · current visible geometry: ${plan.loaded_mesh_count} meshes, ${plan.estimated_triangles} triangles (${plan.triangle_count_source}) · no subject registration.`
        : 'Mesh audit unavailable or inconsistent. No registration inferred.';
      return;
    }
    if (!context || !manifest || auditing) return;
    auditing = true;
    if (auditButton) auditButton.disabled = true;
    status.textContent = 'Checking reference mesh bytes and manifest semantics…';
    try {
      const response = await env.fetch('/static/anatomy/brain.glb', {signal:abort.signal, credentials:'same-origin'});
      if (!response.ok) throw Error('mesh');
      const bytes = await response.arrayBuffer();
      if (!await verifyManifest(bytes, env.NTSAnatomyProvenance.COMMITTED_BRAIN_GLB_METADATA.brain_glb_sha256, env.crypto)) throw Error('digest');
      const next = env.NTSAnatomyRegistrationBridge.createAtlasRegistrationContext({manifestData:manifest, glbBuffer:bytes});
      if (!next.ok) throw Error('mesh audit');
      const plan = next.planLOD({tier:'coarse'});
      if (!plan.ok) throw Error('LOD');
      if (abort.signal.aborted) return;
      context = next;
      status.textContent = `Mesh digest matched · coarse LOD plan: ${plan.loaded_mesh_count} meshes, ${plan.estimated_triangles} triangles (${plan.triangle_count_source}) · no subject registration.`;
      show();
    } catch {
      if (!abort.signal.aborted) status.textContent = 'Mesh audit unavailable or inconsistent. Reference manifest only; no registration inferred.';
    } finally {
      auditing = false;
      if (auditButton && !abort.signal.aborted) auditButton.disabled = false;
    }
  };
  const onMounted=e=>{
    if(typeof e.detail!=='function')return;
    mountedAudit=e.detail;if(auditButton)auditButton.disabled=false;
  };
  doc.addEventListener('nts:reference-audit',onMounted);
  auditButton?.addEventListener('click', audit);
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
      manifest = JSON.parse(new TextDecoder().decode(bytes));
      const preview = env.NTSAnatomyRegistrationPreview?.describeReferenceDisplayState(manifest);
      if (registrationState) registrationState.textContent = preview?.ok
        ? `Registration: ${preview.display_state} · overlays disabled; anatomical alignment not verified.`
        : 'Registration: unverified; overlays disabled.';
      const next = bridge.createAtlasRegistrationContext({manifestData:manifest});
      if (!next.ok) throw Error('context');
      if (abort.signal.aborted) return;
      context = next;
      if (auditButton) auditButton.disabled = false;
      const p = next.target_asset;
      status.textContent = `Reference only · ${p.coordinate_frame} · ${p.units} · orientation ${p.orientation}. Manifest digest matched; no subject registration. ${p.license}`;
      show();
    } catch {
      if (!abort.signal.aborted) status.textContent = 'Reference provenance unavailable or unverified. No registration inferred.';
    }
  })();
  return () => { abort.abort(); context = null; manifest = null; mountedAudit=null;doc.removeEventListener('nts:reference-audit',onMounted); auditButton?.removeEventListener('click', audit); selection.removeEventListener('change', show); env.removeEventListener('message', onMessage); detail.replaceChildren(); };
}

if (typeof document !== 'undefined') {
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => mountAnatomyContext(document), {once:true});
  else mountAnatomyContext(document);
}

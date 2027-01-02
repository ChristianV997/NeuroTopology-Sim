// Forward only workspace view/help shortcuts from the active same-origin atlas.
// Camera and native editing keys remain owned by the frame. Dispatch synchronously
// so the original key event can still be cancelled by the workspace handler.
export function bindFrameShortcuts(frame,{origin,isActive,shouldYield,handle}) {
  let doc=null, disposed=false;
  const onKey=event=>{
    if(disposed || !isActive() || shouldYield(event) || !/^[1-5\[\]?]$/.test(event.key)) return;
    handle(event);
  };
  const detach=()=>{doc?.removeEventListener('keydown',onKey);doc=null;};
  const attach=()=>{
    detach(); if(disposed) return;
    try {
      const win=frame.contentWindow;
      if(!win || win.location.origin!==origin) return;
      doc=win.document;
      doc.addEventListener('keydown',onKey);
    } catch { detach(); } // Cross-origin or inaccessible: do not forward.
  };
  frame.addEventListener('load',attach); attach();
  return ()=>{disposed=true;frame.removeEventListener('load',attach);detach();};
}


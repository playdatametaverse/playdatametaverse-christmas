(() => {
  'use strict';
  let active = null;
  function close() {
    if (!active) return;
    const { dialog, restore } = active;
    active = null;
    dialog.close();
    dialog.remove();
    restore();
    window.CampusClosing?.arcadeClosed();
    // Recheck any delayed settlement on close.
    window.dispatchEvent(new Event('campus:wallet'));
  }
  window.addEventListener('message', event => {
    if (!active || event.origin !== location.origin || event.source !== active.frame.contentWindow) return;
    if (event.data?.type === 'campus:arcade-paid') {
      window.dispatchEvent(new CustomEvent('campus:wallet',{detail:{balance:event.data.balance}}));
    }
    if (event.data === 'campus:arcade-paid') window.dispatchEvent(new Event('campus:wallet'));
    if (['campus:arcade-close','campus:market-guide'].includes(event.data)) {
      close();
      if(event.data==='campus:market-guide')window.CampusApp?.toast('직원실 옆 기프트 마켓으로 걸어가세요.');
    }
  });
  window.addEventListener('campus:freeze', close);
  window.CampusArcade = {
    get blocking() { return !!active; },
    finishAtClose(){
      if(!active)return false;
      return active.frame.contentWindow?.finishAtClose?.()===true;
    },
    open(item, restore) {
      if (active || !Number.isInteger(item.index) || item.index < 0 || item.index > 3) return;
      const dialog = document.createElement('dialog');
      dialog.classList.add('arcade-modal');
      dialog.setAttribute('aria-label', item.name);
      dialog.style.cssText = 'width:100vw;height:100vh;height:100dvh;max-width:none;max-height:none;margin:0;padding:0;border:0;background:#06172cab;overflow:hidden';
      const frame = document.createElement('iframe');
      frame.title = item.name;
      frame.style.cssText = 'display:block;border:0;width:100%;height:100%';
      frame.src = 'arcade/index.html?v=fit3#' + (item.index + 1);
      frame.onload = () => frame.focus();
      dialog.addEventListener('cancel', e => { e.preventDefault(); close(); });
      dialog.append(frame);
      active = { dialog, frame, restore };
      document.body.append(dialog);
      dialog.showModal();
    }
  };
})();

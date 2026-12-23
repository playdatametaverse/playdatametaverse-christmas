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
    // Refresh confirmed earnings only. The iframe's demo balance is local.
    window.dispatchEvent(new Event('campus:wallet'));
  }
  window.addEventListener('message', event => {
    if (active && event.origin === location.origin && event.source === active.frame.contentWindow &&
        ['campus:arcade-close','campus:market-guide'].includes(event.data)) {
      close();
      if(event.data==='campus:market-guide')window.CampusApp?.toast('직원실 옆 기프트 마켓으로 걸어가세요. 시연 조각은 실제 구매에 사용할 수 없어요.');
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
      dialog.style.cssText = 'width:100vw;height:100dvh;max-width:none;max-height:none;margin:0;padding:0;border:0;background:#06172cab;overflow:hidden';
      const frame = document.createElement('iframe');
      frame.title = item.name;
      frame.style.cssText = 'display:block;border:0;width:100%;height:100%';
      frame.src = 'arcade/index.html?v=round1#' + (item.index + 1);
      frame.onload = () => frame.focus();
      dialog.addEventListener('cancel', e => { e.preventDefault(); close(); });
      dialog.append(frame);
      active = { dialog, frame, restore };
      document.body.append(dialog);
      dialog.showModal();
    }
  };
})();

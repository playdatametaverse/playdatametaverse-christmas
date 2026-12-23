// Same-origin game frame. Its classic scripts stay isolated from the campus map.
(() => {
  'use strict';
  function load(host, hidden) {
    const frame = document.createElement('iframe');
    frame.title = '01 뒤섞인 트리 장식';
    frame.hidden = hidden;
    frame.src = 'arcade/index.html#tutorial-01';
    const ready = new Promise((resolve, reject) => {
      const timer = setTimeout(reject, 10000);
      frame.onerror = () => { clearTimeout(timer); reject(); };
      frame.onload = () => {
        clearTimeout(timer);
        const game = frame.contentWindow.CampusMatch01;
        if (game) resolve(game);
        else reject();
      };
    });
    host.append(frame);
    return {frame, ready};
  }

  async function prepare() {
    const {frame, ready} = load(document.body, true);
    try {
      const {board, first} = (await ready).prepare();
      return {board, first:Array.from(first)};
    } finally {
      frame.remove();
    }
  }

  function mount(host, hooks) {
    const {frame, ready} = load(host, false);
    let game, destroyed=false;
    const since = performance.now();
    ready.then(api => {
      if (destroyed) return;
      game = api.mount(hooks.round, hooks);
      if (hooks.remainingMs != null) game.acceptFirst(hooks.remainingMs-(performance.now()-since));
      frame.focus();
    }).catch(() => { if (!destroyed) hooks.failed(); });
    return {
      tick() {}, // The existing game runs its own tick and waits for the final cascade.
      acceptFirst(ms) { game.acceptFirst(ms); },
      syncTime(ms) { game.syncTime(ms); },
      requestExit() { game?.requestExit(); },
      finishAtClose() { return frame.contentWindow?.finishAtClose?.() === true; },
      destroy() { destroyed=true; frame.remove(); }
    };
  }
  window.CampusTutorialGame01 = {prepare, mount};
})();

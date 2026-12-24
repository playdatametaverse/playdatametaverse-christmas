(() => {
  const root = new URL('.', document.currentScript.src);
  const guest = document.currentScript.dataset.authenticated === 'false';
  let frame, modal, restore, draft = {}, session, timer, deadline = Infinity;
  let enabled = false;
  let opening;
  let blocked = !!window.CampusFreeze?.blocking;
  let snowPending;
  let availabilityVersion = 0;
  async function checkAvailability() {
    if (guest || blocked) return;
    const version = ++availabilityVersion;
    try {
      const response = await window.fetch('/api/christmas/wish-tree/availability/', {
        cache:'no-store', credentials:'same-origin', signal:AbortSignal.timeout(5000)
      });
      const available = response.ok && (await response.json()).enabled === true;
      if (version === availabilityVersion) enabled = available;
    } catch { if (version === availabilityVersion) enabled = false; }
  }
  async function refreshSnow() {
    const presence = window.CampusApp?.presence;
    if (!snowPending || snowPending.busy || blocked || !presence?.command) return;
    const lookup = snowPending;
    lookup.busy = true;
    try {
      await presence.command('snow_inventory');
      if (snowPending === lookup) snowPending = null;
    } catch {
      // 조회만 재개·재연결 시 재시도한다. 확정된 등록은 다시 요청하지 않는다.
      lookup.busy = false;
    }
  }
  function refreshAfterPause() {
    checkAvailability();
    refreshSnow();
  }
  checkAvailability();
  window.addEventListener('online', refreshAfterPause);
  window.addEventListener('campus:freeze', event => {
    const wasBlocked = blocked;
    blocked = event.detail?.blocking !== false;
    if (blocked) opening = null;
    if (wasBlocked && !blocked) refreshAfterPause();
  });
  const token = () => document.cookie.match(/(?:^|; *)campus_csrftoken=([^;]+)/)?.[1];
  const clear = () => {
    opening = null;
    snowPending = null;
    clearInterval(timer);
    deadline = Infinity;
    draft = {};
    frame?.contentWindow?.resetWishSession?.();
    if (modal?.open) close();
  };
  function close() {
    if (!modal) return;
    if (!Object.keys(draft).length) clearInterval(timer);
    modal.removeEventListener('close', onHostClose);
    modal.removeEventListener('cancel', cancel);
    modal.close();
    restore();
    modal = frame = restore = null;
  }
  function onHostClose() {
    if (!modal?.open) close();
  }
  function cancel(e) {
    e.preventDefault();
    frame.contentWindow.closeWish?.();
  }
  function unavailable(dialog) {
    return modal || blocked || window.CampusArcade?.blocking || window.CampusSession?.ending ||
      window.CampusClosing?.active || !dialog || dialog.open;
  }
  async function open(dialog) {
    if (opening || unavailable(dialog)) return;
    if (guest) {
      clear();
      window.alert('로그인 후 이용해 주세요.');
      return;
    }
    if (!enabled) {
      // 사전 참여 제한이 풀렸다면 같은 입력으로 진입한다. 대기 중 취소된 요청은 무시한다.
      const current = token();
      const request = checkAvailability();
      opening = request;
      await request;
      if (opening !== request) return;
      opening = null;
      if (current !== token() || unavailable(dialog) || document.querySelector?.('dialog[open]')) return;
      const app = window.CampusApp;
      if (app?.data && !window.CampusWishTree.near(app.data, app.player)) return;
      if (!enabled) {
        window.alert('지금은 소원트리를 이용할 수 없어요. 잠시 후 다시 시도해 주세요.');
        return;
      }
    }
    if (session !== token() || Date.now() >= deadline) clear();
    clearInterval(timer);
    session = token();
    // 맵이 이미 입력과 포커스를 관리하는 상세 팝업을 빌려 쓰고 닫을 때 그대로 돌려준다.
    modal = dialog;
    const children = [...dialog.childNodes];
    const attributes = ['style', 'aria-label', 'aria-labelledby'].map(name => [name, dialog.getAttribute(name)]);
    restore = () => {
      dialog.replaceChildren(...children);
      for (const [name, value] of attributes) {
        if (value === null) dialog.removeAttribute(name);
        else dialog.setAttribute(name, value);
      }
    };
    modal.removeAttribute('aria-labelledby');
    modal.setAttribute('aria-label', '소원 트리');
    modal.setAttribute('style', 'padding:0;border:0;border-radius:0;overflow:hidden;background:#010710;width:100vw;height:100dvh;max-width:none;max-height:none;margin:0');
    frame = document.createElement('iframe');
    frame.title = '소원 트리';
    frame.style.cssText = 'display:block;width:100%;height:100%;border:0';
    // 맵을 열어 둔 채 배포돼도 재진입 시 HTML만 새로 받고, 하위 파일은 각 버전의 캐시를 사용한다.
    frame.src = new URL('wish-tree.html?v=' + Date.now(), root);
    modal.replaceChildren(frame);
    modal.addEventListener('close', onHostClose);
    modal.addEventListener('cancel', cancel);
    modal.showModal();
    frame.focus();
    timer = setInterval(() => {
      // 마켓에 다녀오는 동안에도 세션 교체와 마감 시 초안을 폐기한다.
      if (window.CampusSession?.ending || token() !== session ||
          (!modal && Date.now() >= deadline)) clear();
    }, 500);
  }
  window.CampusWishTree = {
    open, close, clear,
    finishAtClose(){
      const id=frame?.contentWindow?.pendingNoteAtClose?.()||draft.request?.request_uuid;
      clear();
      if(!id)return null;
      return (async()=>{
        const until=Date.now()+10000;
        while(Date.now()<until){
          try{
            const response=await fetch('/api/christmas/wish-tree/requests/'+encodeURIComponent(id)+'/',{
              cache:'no-store',signal:AbortSignal.timeout(2000)
            });
            if(response.ok){
              const data=await response.json();
              if(data.status==='FAILED')return '쪽지가 등록되지 않았어요.';
              if(data.status==='DONE')return data.reward_status==='PENDING'?
                '쪽지가 등록됐어요. 보상은 확인 중이에요.':'쪽지가 등록됐어요.';
            }
          }catch{ /* Only look up the original receipt; never resend the note. */ }
          await new Promise(resolve=>setTimeout(resolve,1000));
        }
        throw Error('쪽지 처리 확인 중');
      })();
    },
    setDeadline(value) { deadline = value; },
    get draft() { return draft; },
    get blocking() { return !!modal?.open; },
    near(world, player) {
      if (world.id !== 'campus') return null;
      const t = world.objects.find(o => o.id === 'christmas-signature-tree');
      if (!t) return null;
      if (t.interactionPoint) {
        const [x,y] = t.interactionPoint;
        return Math.hypot(x-player.x,y-player.y) < t.interactionRadius ? t : null;
      }
      return Math.hypot(Math.max(t.x-player.x,0,player.x-t.x-t.w),
                        Math.max(t.y-player.y,0,player.y-t.y-t.h)) <= 50 ? t : null;
    },
    wallet(detail, rewardStatus, registered = false) {
      window.dispatchEvent(new CustomEvent('wish-tree:wallet', {detail}));
      if (registered) window.dispatchEvent(new CustomEvent('campus:inventory'));
      // 지급이 확정되면 공통 지갑에서 최신 잔액과 내역을 다시 조회한다.
      if (rewardStatus === 'DONE') {
        window.dispatchEvent(new CustomEvent('campus:wallet', {detail: {balance: detail.shard_balance}}));
        snowPending = {busy:false};
        refreshSnow();
      }
    },
    showsCompletion: true,
    writing() { window.dispatchEvent(new Event("wish-tree:write")); },
    completed(detail) { window.dispatchEvent(new CustomEvent("wish-tree:completed", {detail})); }
  };
  window.addEventListener('wish-tree:session-end', clear);
  // 맵 새로고침 시 본문은 폐기하고 같은 탭의 미확정 요청 번호만 남긴다.
  // 로그아웃·세션 만료 시에는 위의 clear가 요청 번호까지 지운다.
  window.addEventListener('pagehide', () => {
    clearInterval(timer);
    draft = {};
    if (modal?.open) close();
  });
})();

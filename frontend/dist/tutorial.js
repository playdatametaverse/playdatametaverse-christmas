// Goals, compass and dialogue adapted from 통합_맵_프로토타입 (qHUD / routeAction).
(() => {
  'use strict';
  function token() {
    if (crypto.randomUUID) return crypto.randomUUID();
    // LAN preview over HTTP may only expose getRandomValues.
    const bytes=crypto.getRandomValues(new Uint8Array(16));
    bytes[6]=(bytes[6]&15)|64;
    bytes[8]=(bytes[8]&63)|128;
    return Array.from(bytes,(v,i)=>([4,6,8,10].includes(i)?'-':'')+v.toString(16).padStart(2,'0')).join('');
  }
  const goals = {
    NOT_STARTED: ['수현 매니저님에게 말 걸기', '수현 매니저님', 'manager'],
    MANAGER_TALK: ['꾸왕이에게 말 걸기', '꾸왕이', 'guide'],
    GUIDE_TALK: ['기프트 마켓에서 쪽지 1장 구매하기', '기프트 마켓', 'market'],
    MARKET_INTRO: ['01 뒤섞인 트리 장식 플레이하기', '직원실 · 01번 게임기', 'cabinet'],
    GAME01_DONE: ['기프트 마켓에서 쪽지 1장 구매하기', '기프트 마켓', 'market'],
    NOTE_BOUGHT: ['소원트리에 쪽지 등록하기', '소원트리', 'tree'],
  };
  const talks = {
    manager: ['수현 매니저님', '빌리지에 오신 걸 환영해요! 시그니처 홀에 있는 꾸왕이가 여러분을 기다리고 있어요. 먼저 꾸왕이에게 말을 걸어 보세요.'],
    guide: ['꾸왕이', '반가워! 우리 함께 소원트리를 채워 볼까? 반짝임의 조각 100개를 줄게. 기프트 마켓에서 쪽지 한 장을 사서 소원트리에 걸어 줘!'],
  };
  const extras = [
    '직원실에서 미니게임을 해 봐! 트리 장식을 맞추거나, 선물을 분류하거나, 루돌프와 배달하고 얼어붙은 선물상자도 녹일 수 있어.',
    'Python · SQL · CS 교실에서 빈 책상에 앉아 문제를 풀어봐. 정답을 맞히면 반짝임의 조각을 받을 수 있어!',
    '5·6·7 통합 강의실은 눈싸움장이야. 자세한 방법은 ☰ 메뉴의 설명을 확인해 봐!',
  ];
  function markerPosition(p, width, height) {
    const dx = p.x - width/2, dy = p.y - height/2;
    const outside = p.x < 0 || p.x > width || p.y < 0 || p.y > height;
    const scale = outside ? Math.min(Math.max(0, width/2-96)/Math.max(.001, Math.abs(dx)),
      Math.max(0, height/2-108)/Math.max(.001, Math.abs(dy))) : 1;
    return {
      x: Math.max(94, Math.min(width-94, width/2 + dx*scale)),
      y: Math.max(outside ? (width<=840 ? 155 : 122) : (width<=700 ? 128 : 96),
        Math.min(height-(outside ? 165 : 114), height/2 + dy*scale - (outside ? 0 : 82))),
      angle: outside ? Math.atan2(dy, dx) : null,
    };
  }
  function create({viewport, canvas, presence, player, worldToScreen, toast, logoutForm, isDialogOpen,
                   treeDialog, game01, entryPoint, releaseMovement=()=>{}}) {
    let guide = 'campus-guide-kkuwang';
    const el = (tag, parent, text='', cls='') => {
      const node = document.createElement(tag);
      node.className = cls;
      node.textContent = text;
      parent.append(node);
      return node;
    };
    // campus-snb reparents the stock toolbar and wallet. Keep the mission on the map.
    const toolbar = el('div', viewport, '', 'ct-toolbar');
    const guideOpen = document.getElementById('campusGuideOpen');
    if (guideOpen) guideOpen.hidden = true;
    const objective = el('strong', toolbar, '', 'ct-goal');
    objective.setAttribute('role', 'status');
    const wallet = el('div', viewport, '', 'ct-wallet');
    const marker = el('button', viewport, '', 'ct-marker');
    const symbol = el('b', marker), destination = el('span', marker);
    symbol.setAttribute('aria-hidden','true');
    const tip = el('div', viewport, '', 'ct-hint');
    const modal = el('dialog', document.body, '', 'ct-dialog');
    modal.setAttribute('aria-labelledby', 'ct-title');
    let state, connection, pending=false, extra=false, closeAction, activeGame, serverNearby;
    let draft = {}, cutoff=Infinity, finalScore=null, deferredEnd=null;
    let noticeShown=false, sendingId=null;
    let nextCheck=0, giftWaiting=false;
    let entering=false, entrySeen=false, readyAt=null, startedAt=null;
    const gift = el('div', viewport, '', 'ct-gift');
    gift.hidden = true;
    gift.setAttribute('role','status');
    const mascot = el('img', gift);
    mascot.alt = '';
    mascot.src = 'assets/seasonal/christmas/entry/kkuwang-santa-v1.webp';
    const bubble = el('div', gift, '', 'ct-bubble');
    el('span', bubble, '꾸왕이', 'ct-speaker');
    const words = el('div', bubble, '', 'ct-words');
    el('span',words,'편지 ');
    el('strong',words,'5통');
    el('span',words,'을 보내면');
    el('br',words);
    el('strong',words,'특별한 선물');
    el('span',words,'을 받으실 수 있어요!');
    el('div',bubble,'','ct-countdown');
    const giftDuration = 5000;
    gift.style.setProperty('--ct-duration',giftDuration+'ms');
    let giftTimer;
    function showGift(){
      giftWaiting=false;
      gift.hidden=false;
      giftTimer=setTimeout(()=>{gift.hidden=true;},giftDuration);
    }
    function walkIn(){
      const now=performance.now();
      if(readyAt===null){
        releaseMovement();
        readyAt=now+550;
      }
      if(now<readyAt)return;
      if(startedAt===null){
        startedAt=now;
        const origin=connection;
        presence.command('navigate',entryPoint).catch(()=>{
          if(connection===origin)entering=false;
        });
      }
      const arrived=Math.hypot(player.x-entryPoint.x,player.y-entryPoint.y)<5 && !player.moving;
      if(arrived || now-startedAt>2500){
        entering=false;
        canvas.focus({preventScroll:true});
      }
    }
    const shownReceipts = new Set();
    const resultNames = {
      GAME_RESULT:'게임 결과 저장', GAME_REWARD:'게임 보상 지급', PURCHASE:'쪽지 구매',
      NOTE_REGISTER:'첫 소원 등록', TUTORIAL_REWARD:'등록 보상 지급',
    };
    function showNotices(op) {
      const receipts=[];
      const messages=[];
      for (const {id,kind,status} of state.notices || []) {
        if (!resultNames[kind] || !['DONE','FAILED'].includes(status)) continue;
        const key=kind+'-'+id;
        if (shownReceipts.has(key)) continue;
        shownReceipts.add(key);
        receipts.push({kind,id});
        // The action's own result panel already displays these successes.
        if (status==='DONE' && ((op==='buy' && kind==='PURCHASE') ||
            (kind==='NOTE_REGISTER' && window.CampusWishTree?.blocking) ||
            (op==='send' && kind==='NOTE_REGISTER') ||
            (['finish','quit'].includes(op) && state.step==='GAME01_DONE' && kind.startsWith('GAME_')) ||
            (op==='settle' && kind==='TUTORIAL_REWARD'))) continue;
        if (kind==='TUTORIAL_REWARD' && status==='DONE') messages.push('완료 보상 지급 · ' + rewardText());
        else messages.push(resultNames[kind]+(status==='DONE' ? ' 완료' : ' 실패'));
      }
      if (messages.length) toast(messages.join(' · '));
      if (!receipts.length) return;
      const origin=connection;
      presence.command('tutorial',{op:'notice_seen', id:token(), receipts}).catch(()=>{
        if (origin===connection) for (const r of receipts) shownReceipts.delete(r.kind+'-'+r.id);
      });
    }
    // PR #26 only signals that a registration may have finished. The socket
    // re-reads the authenticated account before unlocking or showing rewards.
    let treeRequest=null, treeStatus=false, completionWaiting=false, checkClosedTree=false;
    window.addEventListener('wish-tree:completed', event => {
      const id=event.detail?.request_uuid;
      if (!presence.connected || connection!==presence.selfId || state?.step!=='NOTE_BOUGHT' ||
          typeof id!=='string' || !/^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/i.test(id)) return;
      treeRequest=id.toLowerCase();
      if (!pending) refreshTree();
    });
    window.addEventListener('wish-tree:write', () => {
      if (presence.connected && connection===presence.selfId && !pending &&
          state?.step==='NOTE_BOUGHT' && ['tree','write'].includes(state.panel)) request('write');
    });
    function refreshTree() {
      treeStatus=true;
      sendingId=treeRequest;
      treeRequest=null;
      request('status');
    }
    const near = id => {
      if (state.step==='MARKET_INTRO' && id===state.target) return serverNearby===id;
      const [x,y,r] = state.sites[id];
      return Math.hypot(player.x-x,player.y-y) < r;
    };
    const locked = () => state?.step !== 'COMPLETED';
    function resetPanel() {
      modal.dataset.completion = '';
      modal.dataset.recovery = '';
      modal.onclick = null;
      activeGame?.destroy();
      activeGame=null;
      deferredEnd=null;
      modal.className='ct-dialog';
      modal.replaceChildren();
    }
    function hide() {
      modal.close();
      resetPanel();
      canvas.focus({preventScroll:true});
    }
    function panel(title, message, close=hide) {
      window.dispatchEvent(new Event('campus:guide-open'));
      resetPanel();
      closeAction = close;
      el('small', modal, 'CHRISTMAS VILLAGE');
      el('h2', modal, title).id = 'ct-title';
      if (message) el('p', modal, message);
      if (close) button('닫기', close, 'ct-close');
      if (!modal.open) modal.showModal();
    }
    function button(text, fn, cls='ct-primary', parent=modal) {
      const b = el('button', parent, text, cls);
      b.type = 'button';
      b.onclick = () => { if (!pending) fn(); };
      return b;
    }
    modal.oncancel = e => {
      e.preventDefault();
      if (!pending) closeAction?.();
    };
    function sync(snapshot) {
      state = snapshot;
      if (!entrySeen && entryPoint && state.step==='NOT_STARTED' && (!state.closesAt || state.now<state.closesAt)) {
        entrySeen=true;
        entering=true;
      }
      if(state.step!=='NOT_STARTED')entering=false;
      nextCheck = performance.now() + 5000;
      guide = state.guideId || 'campus-guide-kkuwang';
      viewport.dataset.tutorialActive=String(locked());
      cutoff = state.closesAt ? performance.now() + (state.closesAt-state.now)*1000 : Infinity;
      window.CampusStock?.market({balance:state.shards,products:[{product_code:'NOTE',held:state.notes}],
        snow:{small:state.snowballs,big:state.bigSnowballs}});
      wallet.textContent = state.rewardPending ? '보상 지급 대기' : '';
      objective.textContent = goals[state.step]?.[0] || '';
    }
    // The same token is used for both automatic and manual recovery.
    async function request(op, fields={}, requestId=token()) {
      if (pending) return;
      const origin = connection;
      pending = true;
      modal.setAttribute('aria-busy', 'true');
      const data = {...fields, op, id:requestId};
      if (op==='buy') window.CampusTutorial.orderId=requestId;
      if (op==='send') sendingId=requestId;
      if (op === 'finish') panel('저장 대기', '100조각 지급 대기', null);
      let result;
      for (let attempt=0; attempt<2; attempt++) {
        try {
          result = await presence.command('tutorial', data);
          break;
        } catch (err) {
          if (connection !== origin) return;
          if (!attempt) continue;
          pending = false;
          modal.removeAttribute('aria-busy');
          if (op === 'reshuffle') {
            toast('남은 게임 시간을 확인하고 있어요.');
            request('status');
          } else if (op === 'finish' || op === 'status' || op === 'quit' || op === 'return') {
            panel(op === 'finish' ? '저장 대기 · 100조각 지급 대기' : '진행 상태 확인 중', err.message, null);
            modal.dataset.recovery='yes';
            button('재시도', () => request(op, fields, requestId));
            button('로그아웃', () => {
              panel('로그아웃할까요?', '다시 접속하면 진행 상태를 확인해요.', null);
              modal.dataset.recovery='yes';
              button('로그아웃', () => logoutForm.requestSubmit());
              button('돌아가기', () => request(op, fields, requestId), 'ct-secondary');
            }, 'ct-secondary');
          } else {
            // A lost debit/registration reply is resolved by querying account state.
            hide();
            if (op!=='send') toast(err.message);
            request('status');
          }
          return;
        }
      }
      if (connection !== origin) return;
      pending = false;
      modal.removeAttribute('aria-busy');
      sync(result);
      if (op==='buy' || op==='status') window.CampusTutorial.orderId=null;
      // A cascade can finish while the server is confirming a reshuffle.
      if (deferredEnd && state.round?.id===deferredEnd.fields.roundId) {
        const {action,fields}=deferredEnd;
        deferredEnd=null;
        return request(action,fields);
      }
      showResult(op);
      showNotices(op);
    }
    function showResult(op) {
      if (state.waiting?.length && locked()) {
        panel('처리 결과 확인 중', state.waiting.map(k=>resultNames[k]).join(' · ')+
          ' 처리 중이에요. 기존 요청을 다시 확인합니다.', null);
        modal.dataset.recovery='yes';
        button('다시 확인', () => request('status'));
        button('로그아웃', () => logoutForm.requestSubmit(), 'ct-secondary');
        return;
      }
      if (state.closesAt && state.now >= state.closesAt && !state.round && locked()) {
        draft = {};
        panel('운영이 마감되었어요.', state.step === 'GAME01_DONE' ? '게임 보상 100조각이 반영되었어요.' : '진행 상황을 저장했어요.', null);
        button('로그아웃', () => logoutForm.requestSubmit());
        return;
      }
      if (op === 'status') {
        if (modal.dataset.recovery==='yes') hide();
        // Only a send from this session can trigger a recovered completion dialog.
        const receipt=state.registrationRequestId || state.registrationId;
        const fromTree=treeStatus;
        treeStatus=false;
        const recovered=sendingId && (!receipt || receipt===sendingId);
        sendingId=null;
        if (state.step === 'COMPLETED') {
          draft = {};
          treeRequest=null;
          if (recovered) {
            extra=true;
            if (fromTree && window.CampusWishTree?.showsCompletion) {
              // The shared wish tree owns the free-play button and may still cover the map.
              giftWaiting=true;
            } else {
              if (window.CampusWishTree?.blocking) completionWaiting=true;
              else completion();
            }
          }
          if (state.rewardPending) settleReward();
        } else if (fromTree) {
          toast('등록 결과를 확인 중이에요. 소원트리에서 다시 확인해 주세요.');
        } else if (recovered) {
          toast('소원이 등록되지 않았어요. 작성한 내용을 확인하고 다시 보내 주세요.');
          if (state.panel==='write') write();
        }
        if (state.round) {
          if (activeGame?.syncTime && state.round.until!=null) {
            activeGame.syncTime((state.round.until-state.now)*1000);
            return;
          }
          return play();
        }
        if (state.panel === 'result') return result();
        return;
      }
      if (talks[op]) {
        panel(...talks[op]);
        button('확인', hide);
      } else if (op === 'cabinet') {
        panel('01 뒤섞인 트리 장식', '같은 장식 세 개를 한 줄로 모으세요. 첫 교환 후 30초를 완주하면 100조각을 받아요.');
        const start = button('게임 시작', async () => {
          const origin=connection;
          start.disabled=true;
          try {
            const fields=state.serverBoard ? {} : await game01.prepare();
            if (origin===connection && modal.open && modal.contains(start)) request('start',fields);
          } catch {
            if (origin===connection) toast('게임을 불러오지 못했어요. 다시 시도해 주세요.');
            start.disabled=false;
          }
        });
      } else if (op === 'start') {
        finalScore=null;
        play();
      } else if (op === 'swap') {
        activeGame?.acceptFirst((state.round.until-state.now)*1000);
      } else if (op === 'reshuffle') {
        activeGame?.syncTime?.((state.round.until-state.now)*1000);
      } else if (op === 'quit' || op === 'finish') {
        if (state.step === 'GAME01_DONE') result();
        else hide();
      } else if (op === 'return') hide();
      else if (op === 'market') {
        panel('기프트 마켓', '보유 중인 반짝임의 조각 ' + state.shards + '개');
        const row = el('div', modal, '쪽지 1장 · 100조각', 'ct-product');
        button('구매', () => request('buy'), 'ct-primary', row);
        button('큰 눈덩이 1개 · 12조각', null, 'ct-secondary').disabled = true;
        button('큰 눈덩이 5개 · 50조각', null, 'ct-secondary').disabled = true;
      } else if (op === 'buy') {
        hide();
        window.dispatchEvent(new Event('campus:inventory'));
        toast('쪽지 1장 구매 완료');
      } else if (op === 'tree') {
        if (window.CampusWishTree?.open) {
          window.dispatchEvent(new Event('campus:guide-open'));
          window.CampusWishTree.open(treeDialog);
          return;
        }
        panel('소원트리', '산타에게 빌고 싶은 소원은?');
        const topics = el('div', modal, '', 'ct-tabs');
        for (const topic of ['소원','새해','감사1','감사2','응원']) {
          button(topic, () => {}, 'ct-secondary', topics).disabled = topic !== '소원';
        }
        button('쪽지 작성하기', () => request('write'));
      } else if (op === 'write' && !window.CampusWishTree?.open) write();
      else if (op === 'send') {
        sendingId=null;
        draft = {};
        extra = true;
        completion();
        if (state.rewardPending) settleReward();
      }
    }
    function rewardText() {
      const count = state.rewardSnowballs;
      if (state.rewardPending) return '보상 지급 대기';
      if (!Number.isInteger(count) || count < 0 || count > 50) return '보상 지급 수량 확인 중';
      return '100조각 · 작은 눈덩이 ' + count + '개';
    }
    async function settleReward() {
      const origin = connection;
      try {
        const snapshot = await presence.command('tutorial', {op:'settle',id:token()});
        if (origin !== connection) return;
        sync(snapshot);
        if (modal.open && modal.dataset.completion === 'yes') completion();
        else if (!completionWaiting) toast('완료 보상 지급 · ' + rewardText());
        showNotices('settle');
      } catch {
        if (origin === connection) toast('보상 지급 대기 · 다음 접속 시 다시 확인합니다.');
      }
    }
    function completion() {
      panel('튜토리얼 완료!', rewardText(), null);
      modal.dataset.completion = 'yes';
      button('자유 플레이 시작', () => {modal.dataset.completion = ''; hide(); showGift();});
    }
    function result() {
      panel('30초 완주!', '튜토리얼 보상 +100조각', null);
      if (finalScore!=null) el('p',modal,'이번 판 점수  '+finalScore.toLocaleString('ko-KR')+'점');
      button('기프트 마켓으로 돌아가기', () => request('return'));
    }
    function play() {
      const round=state.round;
      const roundId=round.id;
      const end=(action,fields)=>{
        if (pending) deferredEnd={action,fields};
        else request(action,fields);
      };
      panel('01 뒤섞인 트리 장식', '', () => activeGame?.requestExit());
      modal.className='ct-dialog ct01-dialog';
      activeGame=game01.mount(modal, {
        round, remainingMs:round.until==null?null:(round.until-state.now)*1000,
        firstSwap:cells=>request('swap',{roundId,cells}),
        reshuffle:()=>request('reshuffle',{roundId}),
        quit:()=>end('quit',{roundId}),
        failed:()=>{
          panel('게임 연결 실패','같은 판으로 다시 연결해 주세요.',null);
          button('재시도',()=>request('status'));
          button('중도포기',()=>request('quit',{roundId}),'ct-secondary');
        },
        checkResult:()=>request('status'),
        rejected:message=>{
          hide();
          toast(message);
          request('status');
        },
        finish:score=>{
          finalScore=score;
          end('finish',{roundId,score});
        },
      });
    }
    function write() {
      panel('크리스마스 소원', '');
      const input = (label, key, placeholder) => {
        const field = el(key==='body'?'textarea':'input', el('label', modal, label));
        field.placeholder = placeholder;
        field.autocomplete = 'off';
        field.value = draft[key] || '';
        field.oninput = () => {draft[key] = field.value; validate();};
        return field;
      };
      const body = input('소원', 'body', '자유롭게 하고싶은 말을 적어보세요');
      body.rows=3;
      body.oninput = e => {
        if (e?.isComposing) return;
        const value=[...body.value.replace(/[\r\n]+/g,' ').normalize()].slice(0,50).join('');
        if (value!==body.value) body.value=value;
        draft.body=value;
        validate();
      };
      body.oncompositionend=body.oninput;
      body.onkeydown=e=>{if (e.key==='Enter' && !e.isComposing) e.preventDefault();};
      modal.onclick = e => {
        if (e.target!==modal || pending) return;
        const r=modal.getBoundingClientRect();
        if (e.clientX<r.left || e.clientX>r.right || e.clientY<r.top || e.clientY>r.bottom) hide();
      };
      const nick = input('닉네임 (선택)', 'nickname', '닉네임을 입력하세요');
      const segments = new Intl.Segmenter('ko', {granularity:'grapheme'});
      nick.oninput = e => {
        if (e.isComposing) return;
        let units = 0;
        for (const {segment,index} of segments.segment(nick.value)) {
          units += segment.codePointAt(0)<128 && segment.length===1 ? 1 : 2;
          if (units>12) {
            nick.value = nick.value.slice(0,index);
            count.textContent = '닉네임은 12칸까지 입력할 수 있어요.';
            draft.nickname = nick.value;
            return;
          }
        }
        draft.nickname = nick.value;
        validate();
      };
      nick.oncompositionend = nick.oninput;
      const count = el('small', modal);
      const send = button('보내기', () => request('send', {...draft, topic:'wish'}));
      function validate() {
        const n = [...body.value.normalize()].length;
        count.textContent = '본문 ' + n + '/50자';
        send.disabled = !body.value.trim() || n>50;
      }
      validate();
      body.focus();
    }
    function tour(i=0) {
      panel('꾸왕이', extras[i]);
      button(i === 2 ? '확인' : '다음', i === 2 ? hide : () => tour(i+1));
    }
    function interact(item) {
      if (entering) return true;
      if (item.type === 'sliding-door') return false;
      if (!locked() && !(extra && item.id === guide)) return false;
      if (!state || isDialogOpen()) return true;
      if (item.id === guide && (extra || state.step === 'NOTE_BOUGHT') && near(guide)) {
        if (extra) tour();
        else {
          panel('꾸왕이', '트리에 쪽지를 걸어 소원을 적어줘!');
          button('확인', hide);
        }
      } else if (state.target === item.id) {
        if (near(item.id)) request(goals[state.step][2]);
        else toast('목표에 조금 더 가까이 가세요.');
      } else toast('튜토리얼 완료 후 이용 가능');
      return true;
    }
    marker.onclick = () => interact({id:state.target || guide});
    const guideButton = viewport.querySelector('.world-kkuwang');
    guideButton?.addEventListener('click', e => {
      if (interact({id:guide})) e.stopImmediatePropagation();
    }, true);
    function update(nearby, floor, width, height, blocked) {
      if (presence.connected && connection !== presence.selfId) {
        connection = presence.selfId;
        state = null;
        extra = pending = entering = giftWaiting = false;
        gift.hidden=true;
        if (giftTimer) clearTimeout(giftTimer);
        treeStatus = noticeShown = completionWaiting = false;
        checkClosedTree=false;
        shownReceipts.clear();
        treeRequest=null;
        sendingId=null;
        draft = {};
        if (modal.open) hide();
        request('status');
      }
      if (state && presence.connected && !pending && locked()) {
        if (state.waiting?.length && performance.now() >= nextCheck) {
          nextCheck = performance.now() + 5000;
          request('status');
        } else if (state.now < state.closesAt && performance.now() >= cutoff && !state.round?.until) {
          if (state.round) request('quit', {roundId:state.round.id});
          else request('status');
        }
      }
      serverNearby=nearby?.id;
      if (treeRequest && !pending && presence.connected) refreshTree();
      if (checkClosedTree && !pending && presence.connected) {
        checkClosedTree=false;
        if (state?.step==='NOTE_BOUGHT') request('status');
      }
      if (completionWaiting && !blocked && !pending && presence.connected && !window.CampusWishTree?.blocking) {
        completionWaiting=false;
        completion();
        blocked=true;
      }
      if (state?.rewardNotice && !noticeShown && !blocked && !pending && presence.connected) {
        noticeShown=true;
        toast('지난 접속의 완료 보상이 지급됐어요. ' + rewardText());
        request('notice_seen');
      }
      if (!pending && presence.connected) activeGame?.tick();
      const hidden = !state || !presence.connected || floor !== 'campus' || blocked || pending;
      if (giftWaiting && !hidden && !window.CampusWishTree?.blocking) showGift();
      if(entering && !hidden && !document.hidden)walkIn();
      if(entering){
        toolbar.hidden=marker.hidden=true;
        tip.hidden=hidden;
        tip.textContent=startedAt===null?'크리스마스 마을에 오신 걸 환영해요!':'마을에 들어가는 중…';
        return null;
      }
      toolbar.hidden = hidden || !locked();
      marker.hidden = hidden || (!locked() && !extra);
      tip.hidden = true;
      if (hidden) return locked() ? null : nearby;
      if (!locked() && !extra) return nearby;
      const id = state.target || guide;
      const [x,y] = state.sites[id];
      const goal = goals[state.step];
      const {x:left,y:top,angle} = markerPosition(worldToScreen(x,y),width,height);
      marker.style.left = left+'px';
      const inReach = near(id);
      const markerY=inReach ? Math.min(top,Math.max(width<=700 ? 128 : 100,height/2-138)) : top;
      marker.style.setProperty('--marker-y',markerY+'px');
      const label = window.CampusKeyboard.label('interact');
      const action = ['manager','guide'].includes(goal?.[2]) || !goal ? '말 걸기' : '이용하기';
      marker.dataset.offscreen=String(angle!=null);
      symbol.textContent = angle == null ? (goal ? '!' : '★') : '';
      symbol.style.transform = angle==null ? '' : 'rotate('+(angle+Math.PI/2)+'rad)';
      destination.textContent = goal ? goal[1] + (inReach ? '  ['+label+'] '+action : '') : '다른 놀거리 알아보기';
      if (!goal && angle != null) marker.hidden = true;
      if (inReach) return {id, name:destination.textContent, tutorialHint:true};
      if ((extra || state.step === 'NOTE_BOUGHT') && near(guide)) return {id:guide, name:'꾸왕이 ['+label+'] 말 걸기'};
      if (!locked()) return nearby;
      let text = '';
      const door=nearby?.type==='sliding-door';
      if (state.step === 'NOT_STARTED' || state.step === 'MANAGER_TALK') {
        const keys = ['up','left','down','right'].map(k=>window.CampusKeyboard.label(k)).join('');
        text = state.step === 'NOT_STARTED' ? keys+'로 가까이 가세요' :
          keys+'로 이동 · '+window.CampusKeyboard.label('run')+'를 누른 채 이동하면 달리기';
      } else if (nearby && !door && nearby.id!==id) text = '튜토리얼 완료 후 이용 가능';
      tip.hidden = !text;
      tip.textContent = text;
      return door ? {...nearby,tutorialHint:!!text} : null;
    }
    window.CampusTutorial.finishAtClose=()=>activeGame?.finishAtClose?.() || false;
    return {update, interact, treeClosed(){checkClosedTree=true;},
      get entering(){return entering;},
      get blocking(){return modal.open || (pending && locked());}};
  }
  window.CampusTutorial = {create};
})();

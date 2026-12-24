'use strict';
const $ = id => document.getElementById(id);
const host = window !== parent && parent.CampusWishTree?.blocking ? parent.CampusWishTree : null;
const draft = host?.draft || {};
const writer = $('writer'), modal = $('modal'), field = $('text'), nick = $('nickname');
const segment = new Intl.Segmenter('ko', {granularity:'grapheme'});
const size = value => [...segment.segment(value)].length;
const seen = new Map();
const deleteDialog = $('deleteDialog');
const reportComplete = $('reportComplete');
const recovery = $('recovery');
let localRequest, syncCounts=false, reconnect=false;
let selected, inFlightSince, snapshot;
const csrf = () => document.cookie.match(/(?:^|; *)campus_csrftoken=([^;]+)/)?.[1] || '';
const originalToken = csrf();
let busy = false, topic = 'WISH', page, state, detail, timer, recoveryKey, pending;
let deadline = Infinity, closed = false;
const settlement = $('settlement');
const graceMs = 10000;
let resultUntil = 0, nextCheck = 0;
function alertUser(message) {
  if (recovery.open) { $('recoveryInfo').textContent=message; return; }
  if (writer.open || modal.open) {
    $(writer.open ? 'notice' : 'reply').textContent = message;
    return;
  }
  clearTimeout(timer);
  $('status').textContent = message;
  $('status').hidden = false;
  timer = setTimeout(() => $('status').hidden = true, 4500);
}
function store(id) {
  pending = id;
  if (!recoveryKey) return;
  try {
    if (id) sessionStorage.setItem(recoveryKey, id);
    else sessionStorage.removeItem(recoveryKey);
  } catch {}
}
function forget() {
  for (const k of Object.keys(draft)) delete draft[k];
  $('preview').textContent='';
  field.value = nick.value = $('reason').value = '';
}
window.pendingNoteAtClose = () => {
  const id=pending;
  closed=true;
  forget();
  return id;
};
window.resetWishSession = () => { closed = true; forget(); store(null); };
function leave() {
  if (host) host.close();
  else location.replace('/');
}
window.closeWish = function() {
  if (Date.now() >= deadline) return exitAtDeadline();
  if (busy) return;
  if (deleteDialog.open) deleteDialog.close();
  else if ($('desk').open) window.WishDesk.close();
  else if (reportComplete.open) {
    reportComplete.close();
    $('dismiss').focus({preventScroll:true});
  }
  else if (recovery.open) recovery.close();
  else if (writer.open) writer.close();
  else if (modal.open) run(closeNote);
  else if ($('locked').open) $('locked').close();
  else leave();
};
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && !event.isComposing) {
    event.preventDefault();
    window.closeWish();
  }
});
for (const d of [writer,modal,deleteDialog,reportComplete,recovery,$('locked'),$('complete'),settlement]) {
  d.oncancel = e => e.preventDefault();
  d.onclick = e => { if (e.target === d) window.closeWish(); };
}
$('reset').onclick = $('closeWriter').onclick = $('dismiss').onclick = window.closeWish;
$('firstWrite').onclick = () => { $('locked').close(); $('write').click(); };
$('lockClose').onclick = () => $('locked').close();
$('startFree').onclick = leave;
$('exitTree').onclick = exitAtDeadline;
async function api(path='', method='GET', data) {
  if (closed || originalToken !== csrf()) {
    window.resetWishSession(); leave(); throw Error('다시 로그인해 주세요.');
  }
  const r = await fetch('/api/christmas/wish-tree/'+path, {
    method, credentials:'same-origin', cache:'no-store', signal:AbortSignal.timeout(8500),
    keepalive:method==='POST'&&path==='notes/',
    headers:{'Content-Type':'application/json','X-CSRFToken':csrf()},
    body:data === undefined ? undefined : JSON.stringify(data)
  });
  if (r.status === 204) return;
  const json = await r.json().catch(()=>null);
  if (closed) throw Error('소원트리를 닫았습니다.');
  if (originalToken !== csrf() || r.status === 401 || (r.status === 403 && !json)) {
    window.resetWishSession();
    if (host) { host.clear(); parent.alert('로그인 후 이용해 주세요.'); } else leave();
    throw Error('다시 로그인해 주세요.');
  }
  if (!r.ok || !json) {
    throw Object.assign(Error(json?.message || json?.error || '세션과 연결 상태를 확인해 주세요.'),
                        {code:json?.code, status:r.status, id:json?.request_uuid});
  }
  return json;
}
async function run(fn, checkingResult=false) {
  if (busy || closed) return;
  if (Date.now() >= deadline && !checkingResult) return checkDeadline();
  busy = true;
  try { await fn(); }
  catch(e) {
    if (closed) return;
    if (e.code === 'NOTE_NOT_FOUND') {
      modal.close();
      if (selected) selected.button.style.visibility='';
      selected=null;
      reportBox(false);
      await load().catch(()=>{});
    }
    alertUser(e.code ? e.message : '연결을 확인하고 다시 시도해 주세요.');
  } finally {
    busy = false;
    $('write').disabled=false;
    $('write').classList.toggle('alt', !!pending || !page || !state?.tutorial_completed);
    $('write').textContent = pending ? '등록 결과 확인' : !state || !page ? '다시 연결' :
      state.tutorial_completed ? '쪽지 쓰기' : '쪽지 작성하기';
    if (reconnect && !modal.open) {
      reconnect=false;
      return run(reconnectTree);
    }
  }
}
function pageFull() {
  return page.items.length >= page.page_capacity;
}
function explainFullPage() {
  writer.close();
  $('next').focus({preventScroll:true});
  alertUser('이 페이지가 가득 찼어요. 초안은 그대로예요. 다음 페이지에서 다시 보내 주세요.');
}
function updateQuestProgress(count) {
  // 이전 HTML이 캐시되어 있어도 진행 표시만 생략하고 트리 로딩은 계속한다.
  const badge = $('questProgress');
  if (!badge) return;
  const ratio = $('questRatio');
  if (!ratio) {
    badge.hidden = true;
    return;
  }
  const visible = Number.isInteger(count) && count >= 0 && count < 5;
  ratio.textContent = visible ? `(${count}/5)` : '';
  badge.hidden = !visible;
}
function render() {
  updateQuestProgress(state.my_note_count);
  $('subject').classList.toggle('santa',topic==='WISH');
  $('tabs').replaceChildren();
  for (const t of state.topics) {
    const button = document.createElement('button');
    const total=document.createElement('span');
    total.textContent='('+snapshot.get(t.topic_code)+')';
    button.append(t.label+' ',total);
    button.disabled = !t.enabled;
    button.title = t.enabled ? t.title : '첫 소원을 등록하면 열려요.';
    button.setAttribute('aria-pressed', String(t.topic_code===topic));
    button.onclick = () => run(()=>load(t.topic_code, seen.get(t.topic_code)));
    $('tabs').append(button);
    if (t.topic_code===topic) $('subject').textContent = t.title;
  }
  $('notes').replaceChildren();
  page.items.forEach(n => {
    const b = document.createElement('button');
    b.className = 'note';
    b.dataset.label = '쪽지 '+n.slot_no;
    b.dataset.id = n.note_uuid;
    decorate(b,point(n.slot_no),n.slot_no);
    showCount(b,n.heart_count);
    b.onclick = () => run(()=>read(n,b));
    $('notes').append(b);
  });
  $('pages').hidden = page.page_no===1 && !page.has_next;
  $('pageNo').textContent = page.page_no+' / '+Math.max(page.page_no,page.latest_page);
  $('prev').disabled = page.page_no===1;
  $('next').disabled = !page.has_next;
  $('count').textContent = '현재 페이지  '+page.items.length+' / 30장';
  $('next').classList.toggle('available',pageFull() && page.has_next);
  $('hint').textContent = pageFull() && page.has_next
    ? '이 페이지는 30장이 찼어요. 다음 페이지(›)에서 작성해 주세요.'
    : !state.can_read ? '첫 쪽지는 크리스마스 소원이에요. 등록하면 모든 주제가 열려요.' :
    page.items.length ? '' : '이 페이지에 첫 쪽지를 걸어 보세요.';
}
async function load(next=topic, number=seen.get(next), refreshTotal=false) {
  updateQuestProgress(null);
  if (!layout) await loadArt();
  const tree = await api();
  deadline = Date.now()+Date.parse(tree.closes_at)-Date.parse(tree.server_time);
  host?.setDeadline?.(deadline);
  if (!tree.can_read) next = 'WISH';
  let list;
  try { list = await api('notes/?topic_code='+next+(number?'&page_no='+number:'')); }
  catch(e) {
    if (e.code !== 'INVALID_PAGE') throw e;
    list = await api('notes/?topic_code='+next);
  }
  if (!snapshot || syncCounts) snapshot=new Map(tree.topics.map(t=>[t.topic_code,t.public_count]));
  else if (refreshTotal) snapshot.set(next, tree.topics.find(t=>t.topic_code===next).public_count);
  syncCounts=false;
  listRetry(false);
  state=tree; topic=next; page=list;
  window.WishDesk?.enable(tree.can_moderate, api, () => {
    syncCounts=true;
    run(() => load());
  });
  seen.set(topic,page.page_no);
  host?.wallet(state.wallet);
  render();
}
$('prev').onclick = () => run(()=>load(topic,page.page_no-1));
$('next').onclick = () => run(async()=>{
  const resume=pageFull() && !pending && draft.body?.trim();
  await load(topic,page.page_no+1);
  if (resume && !pageFull()) {
    $('write').focus({preventScroll:true});
    alertUser('작성 버튼을 누르면 앞서 쓴 쪽지를 이어 쓸 수 있어요.');
  } else $('status').hidden=true;
});
function measure() {
  let width=0;
  for (const {segment:c,index} of segment.segment(nick.value)) {
    width += /[\p{Script=Hangul}\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Han}\p{Extended_Pictographic}\p{Regional_Indicator}\u20e3\u30fc\uff70\uff01-\uff60]/u.test(c) ? 2 : 1;
    if (width>12) {
      nick.value=nick.value.slice(0,index);
      $('notice').textContent='닉네임은 12칸까지 입력할 수 있어요.';
      break;
    }
  }
  const count=size(field.value.trim());
  $('len').textContent=count+' / 50';
  $('send').disabled=!count || count>50 || [...field.value.trim()].length>1000 || [...nick.value].length>200;
  fitBody();
  draft.body=field.value; draft.nickname=nick.value;
}
function fitBody() {
  if (!writer.open) return;
  field.style.height='auto';
  field.style.height=field.scrollHeight+'px';
}
window.addEventListener('resize',fitBody);
document.fonts.ready.then(fitBody);
for (const input of [field,nick]) {
  input.oninput=e=>{
    // 본문은 조합 중에도 세고, 닉네임은 조합이 끝난 뒤에만 길이를 제한한다.
    if (input===nick && e.isComposing) return;
    $('notice').textContent='';
    measure();
  };
  input.addEventListener('compositionend',measure);
}
$('compose').onsubmit=e=>e.preventDefault();
$('compose').addEventListener('click',e=>{
  if (e.target.matches('.sheet')) field.focus();
  if (e.target.matches('.sign')) nick.focus();
});
$('compose').onkeydown=e=>{if(e.key==='Enter'&&e.target===nick)e.preventDefault();};
function write() {
  $('letterTitle').textContent=$('subject').textContent;
  $('status').hidden=true;
  field.value=draft.body||''; nick.value=draft.nickname||'';
  $('notice').textContent=''; writer.showModal(); measure(); field.focus();
}
function market() {
  alertUser('쪽지가 없어요. 18층 기프트 마켓에서 쪽지를 구매해 주세요. 시그니처 홀로 돌아오면 작성하던 내용을 이어 쓸 수 있어요.');
}
async function rejected(code, message, entry) {
  localRequest=null;
  if (code==='NO_PAPER') {
    if (!writer.open && draft.body && entry) write();
    return market();
  }
  if (code==='PAGE_FULL' || code==='INVALID_PAGE') {
    writer.close();
    // 재조회가 늦어져 다른 탭으로 옮겼다면 현재 탭의 초안을 전송하지 않는다.
    if (entry && entry.topic_code===topic && entry.page_no===page.page_no) {
      await load();
      if (code==='PAGE_FULL' && pageFull() && page.has_next) return explainFullPage();
    }
    return alertUser(code==='PAGE_FULL' ? '등록할 페이지가 가득 찼어요. 다음 페이지를 선택해 주세요.' :
      '페이지가 바뀌었어요. 현재 페이지를 확인하고 다시 보내 주세요.');
  }
  alertUser(message || '등록되지 않았어요. 초안과 보유량을 확인해 주세요.');
}
function listRetry(visible) {
  for (const button of document.querySelectorAll('.reloadList')) button.hidden=!visible;
}
for (const button of document.querySelectorAll('.reloadList')) {
  button.onclick=()=>run(()=>load());
}
function acknowledge(id) {
  // 안내 확인 실패는 다음 접속에서 다시 안내한다. 등록을 재전송하지 않는다.
  if (!id || closed) return;
  return api('requests/'+id+'/ack/','POST',{}).catch(()=>{});
}
function rewardAmount(result) {
  const count = result.reward_snowballs;
  return result.reward_status==='DONE' && Number.isInteger(count) && count>=0 && count<=50
    ? '100조각 · 작은 눈덩이 '+count+'개' : '';
}
async function reconnectTree() {
  if (pending) return recover();
  await load();
  if (writer.open || $('complete').open || $('locked').open || Date.now() >= deadline) return;
  const results = await api('requests/');
  if (!results.items.length) {
    recovery.close();
    return;
  }
  const {wallet,items} = results;
  const first = items.find(item=>item.first_registration);
  host?.wallet(wallet, first?.reward_status, items.some(item => item.status === 'DONE'));
  if (first && results.tutorial_completed && first.reward_status!=='NONE') {
    host?.completed({request_uuid:first.request_uuid,reward_status:first.reward_status});
  }
  const waiting = items.find(item=>item.status==='PENDING');
  if (waiting) store(waiting.request_uuid);
  $('recoveryInfo').textContent = '';
  const preview = $('preview');
  preview.hidden = false;
  preview.replaceChildren();
  for (const item of items) {
    const line = document.createElement('p');
    line.textContent = item.status==='PENDING' ? '등록 처리 중이에요. 잠시 후 다시 확인해 주세요.' :
      item.status==='FAILED' ? '등록 실패 · '+item.message :
      item.reward_status==='PENDING' ? '등록 완료 · 보상 지급 대기 중' :
      item.reward_status==='FAILED' ? '등록 완료 · 보상 확인 필요' :
      item.reward_status==='DONE' ? '첫 등록 완료 · '+(rewardAmount(item) || '보상을 받았어요.') : '소원트리에 쪽지를 걸었어요.';
    preview.append(line);
  }
  $('retryPost').hidden = $('newNote').hidden = true;
  $('recheck').textContent = waiting ? '다시 확인' : '다음 결과';
  $('recheck').hidden = !waiting && !results.has_more;
  if (!recovery.open) recovery.showModal();
  const confirmations = items.filter(item=>item.status==='DONE' || item.status==='FAILED')
    .map(item=>acknowledge(item.request_uuid));
  if (results.has_more) await Promise.all(confirmations);
}
async function finish(result, entry) {
  recovery.close();
  writer.close();
  if (result.status==='PENDING') return alertUser('등록 확인 중이에요. 잠시 후 결과를 확인해 주세요.');
  store(null);
  delete draft.request;
  if (Date.now() >= deadline) {
    if (result.wallet) host?.wallet(result.wallet, result.reward_status, result.status === 'DONE');
    if (result.first_registration && result.tutorial_completed && result.reward_status!=='NONE') {
      host?.completed({request_uuid:result.request_uuid,reward_status:result.reward_status});
    }
    showResultAtDeadline(result.status==='FAILED' ? '쪽지가 등록되지 않았어요.' :
      result.reward_status==='PENDING' ? '쪽지를 등록했어요. 보상 지급 대기 중이에요.' :
      result.reward_status==='FAILED' ? '쪽지를 등록했어요. 보상 확인이 필요해요.' :
      rewardAmount(result) || '쪽지를 등록했어요.');
    acknowledge(result.request_uuid);
    return;
  }
  if (result.status==='FAILED') {
    state.wallet=result.wallet;
    host?.wallet(result.wallet);
    await rejected(result.result_code,result.message,entry);
    acknowledge(result.request_uuid);
    return;
  }

  // 재진입 때는 개요에 이미 반영된 글일 수 있다. 현재 팝업에서 시작한 요청만 더한다.
  const local=entry && entry.request_uuid===localRequest;
  if (local) snapshot.set(entry.topic_code,snapshot.get(entry.topic_code)+1);
  else syncCounts=true;
  localRequest=null;
  if (entry) forget();
  const {can_read,tutorial_completed,wallet,my_note_count}=result;
  Object.assign(state,{can_read,tutorial_completed,wallet,my_note_count});
  for (const t of state.topics) t.enabled=can_read || t.topic_code==='WISH';
  host?.wallet(wallet, result.reward_status, true);
  const onPage=local && entry.topic_code===topic && entry.page_no===page.page_no;
  // 등록 응답에 확정된 가지를 먼저 그려 목록 재조회 중에도 리본을 유지한다.
  if (onPage) {
    page.items=page.items.filter(item=>item.slot_no!==result.slot_no);
    page.items.push({note_uuid:result.note_uuid,slot_no:result.slot_no,heart_count:0});
    page.items.sort((a,b)=>a.slot_no-b.slot_no);
    if (pageFull()) page.has_next=true;
  }
  render();
  if (onPage) {
    const button=[...$('notes').children].find(b=>b.dataset.id===result.note_uuid);
    // 시각 효과의 실패가 서버가 확정한 등록 결과를 바꾸지 않는다.
    await tie(result.slot_no,entry,button).catch(error=>console.warn('소원트리 등록 연출',error));
    if (closed) return;
  }
  if (result.first_registration && tutorial_completed && result.reward_status!=='NONE') {
    host?.completed({request_uuid:result.request_uuid,reward_status:result.reward_status});
    $('rewardAmount').textContent=rewardAmount(result);
    $('rewardAmount').hidden=!$('rewardAmount').textContent;
    $('reward').textContent=result.reward_status==='PENDING'?'보상 지급 대기 중이에요.':
      result.reward_status==='FAILED'?'지급 상태를 확인해 주세요.':'보상을 받았어요.';
    $('complete').showModal();
  } else {
    alertUser(result.reward_status==='PENDING' ? '등록 완료 · 보상 지급 대기 중' :
      result.reward_status==='FAILED' ? '등록 완료 · 보상 확인 필요' : '소원트리에 쪽지를 걸었어요.');
  }
  acknowledge(result.request_uuid);
  // 등록은 이미 확정됐다. 목록만 실패하면 조회 동작만 다시 제공한다.
  try { await load(); }
  catch {
    $('status').hidden=true;
    listRetry(true);
    return;
  }
}
async function send(entry) {
  if (Date.now() >= deadline) return checkDeadline();
  inFlightSince=Date.now();
  draft.request=entry;
  store(entry.request_uuid);
  let result;
  try { result=await api('notes/','POST',entry); }
  catch(e) {
    if (e.code && e.status<500 && e.code!=='REQUEST_MISMATCH') {
      store(null); delete draft.request;
      if (Date.now() >= deadline) showResultAtDeadline(e.message);
      else await rejected(e.code,e.message,entry);
      if (e.id===entry.request_uuid) acknowledge(e.id);
      return;
    }
    writer.close();
    return alertUser('전송 결과가 불확실해요. 등록 결과 확인을 눌러 주세요.');
  }
  await finish(result,entry);
}
async function recover(action='check') {
  if (!pending) return;
  if (!page) await load();
  const entry=draft.request?.request_uuid===pending ? draft.request : null;
  let result;
  try { result=await api('requests/'+pending+'/'); }
  catch(e) {
    if (e.code!=='REQUEST_NOT_FOUND') throw e;
    if (Date.now() >= deadline) return;
    // 미발견은 처리 중일 수도 있다. 명시적으로 선택한 경우에만 재전송한다.
    if (action==='retry' && entry) {
      recovery.close();
      return send(entry);
    }
    if (action==='new' && !entry) {
      recovery.close();
      store(null);
      forget();
      return write();
    }
    $('status').hidden=true;
    $('recoveryInfo').textContent=entry
      ? '아직 등록 결과가 없어요. 잠시 후 다시 확인하거나 같은 내용으로 다시 보낼 수 있어요.'
      : '이전 쪽지가 아직 처리 중일 수 있어요. 새 쪽지를 쓰면 이전 요청 확인이 종료되며, 같은 내용을 보내면 중복 등록될 수 있어요.';
    $('preview').hidden=!entry;
    $('preview').textContent=entry ? entry.body+'\n– '+(entry.nickname||'익명')+' –' : '';
    $('recheck').textContent='다시 확인';
    $('recheck').hidden=false;
    $('retryPost').hidden=!entry;
    $('newNote').hidden=!!entry;
    if (!recovery.open) recovery.showModal();
    return;
  }
  await finish(result,entry);
}
$('recheck').onclick=()=>run(reconnectTree);
$('retryPost').onclick=()=>run(()=>recover('retry'));
$('newNote').onclick=()=>run(()=>recover('new'));
$('closeRecovery').onclick=window.closeWish;
$('send').onclick = () => run(async()=>{
  measure();
  if ($('send').disabled || pending) return;
  if (!state.wallet.note_count) return market();
  const entry={request_uuid:crypto.randomUUID(), topic_code:topic, page_no:page.page_no,
    body:field.value.trim(),nickname:nick.value.trim()?nick.value:null};
  localRequest=entry.request_uuid;
  field.readOnly=nick.readOnly=true;
  try {
    // 화면에 30장이 보이면 새 빈자리가 생겼는지 확인하고, 다른 페이지로 자동 발송하지 않는다.
    if (pageFull()) {
      await load(topic,page.page_no);
      if (page.page_no!==entry.page_no) return alertUser('페이지가 바뀌었어요. 확인 후 다시 보내 주세요.');
      if (pageFull() && page.has_next) return explainFullPage();
    }
    await send(entry);
  } finally { field.readOnly=nick.readOnly=false; }
});
$('write').onclick = () => run(()=>{
  if (pending) return recover();
  if (!page) return reconnectTree();
  if (!state?.tutorial_completed) host?.writing?.();
  return write();
});
function tools() {
  $('deleteNote').hidden=detail.can_delete!==true;
  $('total').textContent=detail.heart_count;
  $('heart').setAttribute('aria-pressed',String(detail.is_on));
  $('siren').setAttribute('aria-label',detail.reported_by_me?'신고 완료':'신고하기');
  $('siren').disabled=detail.reported_by_me;
  $('siren').title=detail.reported_by_me?'신고 접수 완료':'신고';
}
function reportBox(open) {
  $('reply').textContent='';
  $('reportBox').hidden=!open;
  $('siren').setAttribute('aria-expanded',String(open));
  $('reason').value=''; $('reason').oninput();
  if (open) {
    $('reason').focus({preventScroll:true});
    $('reportBox').scrollIntoView({block:'nearest'});
  }
}
function syncHeart(card,button) {
  card.heart_count=detail.heart_count;
  showCount(button,card.heart_count);
}
async function read(card,b) {
  if (!state.can_read) return $('locked').showModal();
  $('readTitle').textContent=$('subject').textContent;
  detail=await api('notes/'+card.note_uuid+'/');
  syncHeart(card,b);
  $('heading').textContent=detail.is_mine?'내 쪽지':'';
  $('msg').textContent=detail.body;
  $('signature').textContent='-'+(detail.nickname||'익명')+'-';
  $('reply').textContent='';
  $('card').style.setProperty('--tone',tones[point(card.slot_no).c]);
  modal.classList.add('reading');
  tools(); reportBox(false);
  selected={button:b,slot:card.slot_no};
  b.style.visibility='hidden';
  await untie(card.slot_no).catch(error=>console.warn('소원트리 매듭 풀기',error));
  if (closed) return;
  modal.showModal();
  $('card').scrollTop=0;
  await unfold(b);
}
async function closeNote() {
  const {button,slot}=selected;
  try {
    if (button.isConnected) {
      reportBox(false);
      $('card').scrollTop=0;
      await unfold(button,true);
      modal.close();
      await untie(slot,true);
    }
  } finally {
    modal.close();
    button.style.visibility='';
    selected=null;
    button.focus({preventScroll:true});
  }
}
$('deleteNote').onclick = () => {
  if (!busy && modal.open && detail.can_delete===true) deleteDialog.showModal();
};
$('cancelDelete').onclick = window.closeWish;
$('confirmDelete').onclick = () => run(async()=>{
  if ($('desk').open && deleteDialog.open) {
    deleteDialog.close();
    return window.WishDesk.confirmDelete();
  }
  if (!deleteDialog.open || !modal.open || detail.can_delete!==true) return;
  const {note_uuid,version}=detail;
  $('confirmDelete').disabled=$('cancelDelete').disabled=true;
  let error;
  try {
    await api('ops/notes/'+note_uuid+'/actions/','POST',{action:'DELETE',expected_version:version});
  } catch (e) {
    // 응답 유실·동시 변경 시 삭제를 반복하지 않고 최신 공개 상태를 조회한다.
    error=e;
  } finally {
    deleteDialog.close();
    $('confirmDelete').disabled=$('cancelDelete').disabled=false;
  }
  if (closed) return;
  modal.close();
  reportBox(false);
  selected.button.style.visibility='';
  selected=detail=null;
  if (!error) {
    window.WishDesk?.notify();
    page.items=page.items.filter(n=>n.note_uuid!==note_uuid);
    if (page.page_no===page.latest_page) page.has_next=false;
    snapshot.set(topic,Math.max(0,snapshot.get(topic)-1));
    render();
  }
  try { await load(topic, page.page_no, true); }
  catch {
    if (closed) return;
    return alertUser(error ? '처리 결과를 확인할 수 없어요. 트리를 다시 열어 주세요.' :
      '쪽지가 삭제되었습니다. 최신 목록은 트리를 다시 열어 확인해 주세요.');
  }
  $('tabs').querySelector('[aria-pressed="true"]')?.focus({preventScroll:true});
  alertUser(!error ? '쪽지가 삭제되었습니다.' :
    error.code ? error.message : '삭제 응답을 받지 못했어요. 최신 목록을 확인해 주세요.');
});
$('heart').onclick = () => run(async()=>{
  const h=await api('notes/'+detail.note_uuid+'/heart/','PUT',{is_on:!detail.is_on,action_seq:detail.action_seq+1});
  if (h.action_seq<detail.action_seq) return;
  Object.assign(detail,h); tools();
  syncHeart(page.items.find(n=>n.note_uuid===detail.note_uuid),selected.button);
});
$('siren').onclick=()=>{if(!busy) reportBox($('reportBox').hidden);};
$('back').onclick=()=>{
  if (busy) return;
  reportBox(false);
  $('siren').focus();
};
$('reportOK').onclick=window.closeWish;
$('reason').oninput=()=>{
  const s=$('reason').value.trim(), count=size(s);
  $('limit').textContent=count+' / 100';
  const tooLong=count>100||[...s].length>400;
  $('reason').setAttribute('aria-invalid',String(tooLong));
  $('sendReport').disabled=!count||tooLong;
};
$('reportBox').onsubmit=e=>{
  e.preventDefault();
  if (busy || $('sendReport').disabled || detail.reported_by_me) return;
  run(async()=>{
    $('reason').readOnly=true;
    $('sendReport').disabled=true;
    try {
      await api('notes/'+detail.note_uuid+'/reports/','POST',{reason_text:$('reason').value.trim()});
      if (closed || !modal.open) return;
      window.WishDesk?.notify();
      detail.reported_by_me=true;
      tools();
      reportBox(false);
      reportComplete.showModal();
    } finally {
      $('reason').readOnly=false;
      $('reason').oninput();
    }
  });
};
window.addEventListener('online',()=>{
  if (busy || modal.open) { reconnect=true; return; }
  run(reconnectTree);
});
function exitAtDeadline() {
  if (closed) return;
  closed=true;
  // 확정되지 않은 요청 번호만 같은 탭에 남겨 다음 접속에서 조회한다.
  forget();
  leave();
}
function showResultAtDeadline(message) {
  resultUntil = Date.now() + graceMs;
  $('settlementText').textContent=message;
  checkDeadline();
}
function checkDeadline() {
  if (closed) return;
  const left=deadline-Date.now();
  if (left<=0) {
    const now=Date.now();
    if (!resultUntil && !pending) return exitAtDeadline();
    const until=resultUntil || (inFlightSince || deadline)+graceMs;
    if (now>=until) return exitAtDeadline();
    if (!settlement.open) {
      $('closing')?.remove();
      forget();
      settlement.showModal();
    }
    if (!resultUntil) {
      $('settlementText').textContent='접수한 쪽지의 등록 결과를 확인하고 있어요.';
      if (!busy && now>=nextCheck) {
        nextCheck=now+1000;
        run(()=>recover(),true);
      }
    }
    return;
  }
  if (left<=60000 && !parent.CampusClosing) {
    let banner=$('closing');
    if (!banner) { banner=document.createElement('div'); banner.id='closing'; }
    const layer=document.querySelector('dialog[open]') || document.body;
    if (banner.parentElement!==layer) layer.append(banner);
    banner.textContent='마감 '+Math.ceil(left/1000)+'초 전 · 자동 퇴장 시 보내지 않은 쪽지 초안이 삭제됩니다';
  }
}
setInterval(checkDeadline, 500);
run(async()=>{
  if (originalToken && crypto.subtle) {
    const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(originalToken));
    recoveryKey='wish:2026:'+Array.from(new Uint8Array(digest).slice(0,12)).join('.');
    try { pending=sessionStorage.getItem(recoveryKey); } catch {}
  }
  pending ||= draft.request?.request_uuid;
  await reconnectTree();
});

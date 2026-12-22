'use strict';
const $ = id => document.getElementById(id);
const names = {PUBLIC:'공개', HIDDEN:'숨김', DELETED:'삭제됨',
               HIDE:'숨기기', REPUBLISH:'재공개', DELETE:'삭제'};
const clock = new Intl.DateTimeFormat('ko-KR', {
  timeZone:'Asia/Seoul', year:'numeric', month:'2-digit', day:'2-digit',
  hour:'2-digit', minute:'2-digit', second:'2-digit', hourCycle:'h23'
});
const narrow = window.matchMedia('(max-width: 760px)');
const csrf = () => document.cookie.match(/(?:^|; *)campus_csrftoken=([^;]+)/)?.[1] || '';
const token = csrf();
const batchSize = 5;
let busy = false, cursor, selected, expired = false;
let listTop = 0, windowTop = 0;
let toastTimer;
function message(text, error=false, temporary=false) {
  clearTimeout(toastTimer);
  $('status').classList.toggle('error',error);
  $('status').textContent = text;
  if (temporary) toastTimer = setTimeout(()=>message(''),3500);
}
function reset() {
  selected = cursor = null;
  $('more').hidden = true;
  $('list').replaceChildren();
  placeholder();
}
function placeholder() {
  document.body.classList.remove('reviewing');
  $('review').replaceChildren($('emptyReview').content.cloneNode(true));
}
function expire() {
  expired = true;
  reset();
  $('refresh').disabled = true;
  message('세션 또는 권한이 변경되었습니다. 로그인 상태를 확인하고 새로고침해 주세요.',true);
}
async function run(fn) {
  if (busy || expired) return;
  busy = true;
  message('조회 및 처리 중…');
  $('refresh').disabled = true;
  $('back').disabled = true;
  try {
    const result = await fn();
    if (!expired) message(result || '',false,Boolean(result));
  } catch (e) {
    if (expired || e.status===401 || e.status===403) expire();
    else {
      if (e.status===423) reset();
      message(e.status ? e.message : '연결이 끊겼습니다. 새로고침 후 처리 결과를 확인해 주세요.',true);
    }
  } finally {
    busy = false;
    $('refresh').disabled = expired;
    $('back').disabled = false;
  }
}
async function api(path, data) {
  if (expired || token!==csrf()) { expire(); throw Error(); }
  const r = await fetch('/api/christmas/wish-tree/ops/'+path,{
    method:data?'POST':'GET', cache:'no-store', signal:AbortSignal.timeout(8500),
    headers:{'Content-Type':'application/json','X-CSRFToken':token},
    body:data ? JSON.stringify(data) : undefined
  });
  const v = await r.json().catch(()=>null);
  if (expired || token!==csrf()) { expire(); throw Error(); }
  if (!r.ok || !v) {
    throw Object.assign(Error(v?.message || v?.error || '세션과 연결 상태를 확인해 주세요.'),{status:r.status});
  }
  return v;
}
function add(parent, tag, text, callback) {
  const el = document.createElement(tag);
  el.textContent = text;
  if (callback) el.onclick = () => run(callback);
  parent.append(el);
  return el;
}
function badge(parent, visibility) {
  const el = add(parent,'span',names[visibility]);
  el.className = 'badge';
  el.dataset.state = visibility;
}
function timestamp(parent, value) {
  add(parent,'time',clock.format(new Date(value))).dateTime = value;
}
function markSelected() {
  for (const button of $('list').children) {
    if (button.dataset.id) button.setAttribute('aria-current',String(button.dataset.id===selected));
  }
}
function updateRow(button, visibility, count, lastReport) {
  button.replaceChildren();
  badge(button,visibility);
  add(button,'strong','신고 '+count+'건');
  if (lastReport) timestamp(button,lastReport);
}
async function list(next=false) {
  const data = await api('reports/'+(next?'?cursor='+encodeURIComponent(cursor):''));
  const container = $('list');
  if (!next) container.replaceChildren();
  if (!data.items.length && !next) add(container,'p','접수된 신고가 없습니다.');
  const rows = new Map(Array.from(container.children,b=>[b.dataset.id,b]));
  for (const item of data.items) {
    const button = rows.get(item.note_uuid) || add(container,'button','',() => {
      listTop = container.scrollTop;
      windowTop = window.scrollY;
      return review(item.note_uuid);
    });
    button.dataset.id = item.note_uuid;
    updateRow(button,item.visibility,item.report_count,item.last_report_at);
  }
  cursor = data.next_cursor;
  $('more').hidden = !cursor;
  markSelected();
}
function clearBody() {
  $('original')?.remove();
  if ($('showBody')) $('showBody').textContent = '원문 열람';
}
function bodyControl(parent,url) {
  const button = add(parent,'button','원문 열람',async()=>{
    if ($('original')) return clearBody();
    const result = await api(url+'body/');
    if (document.hidden) return;
    const body = add(parent,'p',result.body);
    body.id = 'original';
    button.before(body);
    button.textContent = '원문 닫기';
  });
  button.id = 'showBody';
}
async function change(id,action,version) {
  if (action==='DELETE' && !confirm('쪽지를 삭제하시겠습니까?\n\n삭제한 쪽지는 복구할 수 없습니다.')) return;
  // 응답이 유실돼도 같은 변경을 자동 전송하지 않는다. 서버 상태와 이력을 다시 읽는다.
  $('review').textContent = '처리 결과를 확인하고 있습니다.';
  let failure;
  try {
    await api('notes/'+id+'/actions/',{action,expected_version:version});
  } catch (e) {
    if ([401,403,423].includes(e.status) || expired) throw e;
    failure = e;
  }
  // 공개 상태만 바뀌므로 목록을 다시 받아 기존 커서와 선택 위치를 잃지 않는다.
  await review(id);
  if (failure) throw failure;
  return action==='DELETE' ? '쪽지가 삭제되었습니다.' : names[action]+' 처리가 완료되었습니다.';
}
function group(parent, key, title, count) {
  const box = add(parent,'div','');
  box.className = 'group '+key;
  const heading = add(box,'h3','');
  const toggle = add(heading,'button',title);
  add(toggle,'span',count+'건');
  const items = add(box,'div','');
  items.className = 'entries';
  items.tabIndex = 0;
  items.id = key+'Items';
  items.setAttribute('aria-label',title);
  items.setAttribute('role','region');
  toggle.setAttribute('aria-controls',items.id);
  toggle.setAttribute('aria-expanded','true');
  toggle.onclick = () => {
    items.hidden = !items.hidden;
    toggle.setAttribute('aria-expanded',String(!items.hidden));
  };
  return {heading,items};
}
function renderReports(parent, reports) {
  const {heading,items} = group(parent,'reports','신고 내용',reports.length);
  const pages = Math.ceil(reports.length/batchSize);
  let current = 0;
  function render() {
    items.replaceChildren();
    const start = current*batchSize;
    for (const r of reports.slice(start,start+batchSize)) {
      const item = add(items,'article','');
      item.className = 'reason';
      timestamp(item,r.created_at);
      add(item,'p',r.reason_text);
    }
    if (!reports.length) add(items,'small','접수된 신고가 없습니다.');
    items.scrollTop = 0;
  }
  render();
  if (pages<=1) return;
  const nav = add(heading,'span','');
  nav.className = 'pager';
  const prev = add(nav,'button','‹');
  const position = add(nav,'span','');
  const next = add(nav,'button','›');
  prev.setAttribute('aria-label','신고 내용 이전 페이지');
  next.setAttribute('aria-label','신고 내용 다음 페이지');
  position.setAttribute('aria-live','polite');
  function update() {
    position.textContent = (current+1)+' / '+pages;
    prev.disabled = current===0;
    next.disabled = current===pages-1;
  }
  function move(delta) {
    current += delta;
    render();
    update();
    if (prev.disabled) next.focus({preventScroll:true});
    if (next.disabled) prev.focus({preventScroll:true});
  }
  prev.onclick = () => move(-1);
  next.onclick = () => move(1);
  update();
}
function renderHistory(parent, history) {
  const {heading,items} = group(parent,'history','처리 이력',history.length);
  if (!history.length) return add(items,'small','처리 이력이 없습니다.');
  // API의 시간순 배열을 뒤에서부터 다섯 건씩 읽는다.
  let remaining = history.length;
  const more = add(heading,'button','');
  more.id = 'moreHistory';
  more.setAttribute('aria-controls',items.id);
  function append() {
    const firstNew = items.childElementCount;
    const end = Math.max(0,remaining-batchSize);
    while (remaining>end) {
      const h = history[--remaining];
      const item = add(items,'article','');
      item.className = 'transition';
      timestamp(item,h.acted_at);
      add(item,'p',names[h.from_visibility]+' → '+names[h.to_visibility]);
    }
    more.textContent = remaining ? Math.min(batchSize,remaining)+'건 더보기' : '';
    more.hidden = !remaining;
    if (firstNew) {
      items.scrollTop = items.children[firstNew].offsetTop;
      if (!remaining) items.focus({preventScroll:true});
    }
  }
  more.onclick = append;
  append();
}
async function review(id) {
  const url = 'notes/'+id+'/';
  const panel = $('review');
  panel.textContent = '신고 내용을 불러오고 있습니다.';
  const data = await api(url);
  selected = id;
  markSelected();
  const row = $('list').querySelector('[aria-current="true"]');
  if (row) updateRow(row,data.visibility,data.reports.length,data.reports.at(-1)?.created_at);
  panel.replaceChildren();
  const heading = add(panel,'h2','신고 상세');
  badge(heading,data.visibility);
  add(panel,'small','쪽지 ID  '+data.note_uuid).className = 'identifier';
  const contents = add(panel,'div','');
  contents.className = 'reviewContents';
  renderReports(contents,data.reports);
  if (data.can_read_reported_body===true) bodyControl(contents,url);
  renderHistory(contents,data.history);
  document.body.classList.add('reviewing');
  if (narrow.matches) {
    window.scrollTo(0,0);
    panel.focus({preventScroll:true});
  }
  if (data.visibility==='DELETED') return;
  const actions = add(panel,'div','');
  actions.className = 'actions';
  for (const action of [data.visibility==='PUBLIC'?'HIDE':'REPUBLISH','DELETE']) {
    const button = add(actions,'button',names[action],()=>change(id,action,data.version));
    button.dataset.action = action;
    if (action==='DELETE') button.className = 'danger';
  }
}
$('back').onclick = () => {
  if (busy) return;
  const current = $('list').querySelector('[aria-current="true"]');
  placeholder();
  $('list').scrollTop = listTop;
  window.scrollTo(0,windowTop);
  (current || $('refresh')).focus({preventScroll:true});
};
$('refresh').onclick = () => run(async()=>{reset(); await list();});
$('more').onclick = () => run(()=>list(true));
window.addEventListener('pagehide',expire);
window.addEventListener('pageshow',e=>{if(e.persisted) location.reload();});
document.addEventListener('visibilitychange',()=>{
  if (document.hidden) clearBody();
  if (token!==csrf()) expire();
});
window.addEventListener('wish-tree:session-end',expire);
placeholder();
run(()=>list());

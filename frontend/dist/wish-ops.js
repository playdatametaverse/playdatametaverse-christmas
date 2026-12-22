'use strict';
const $ = id => document.getElementById(id);
const names = {PUBLIC:'공개', HIDDEN:'숨김', DELETED:'삭제됨',
               HIDE:'숨기기', REPUBLISH:'재공개', DELETE:'삭제'};
const date = t => new Date(t).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'});
const csrf = () => document.cookie.match(/(?:^|; *)campus_csrftoken=([^;]+)/)?.[1] || '';
const token = csrf();
let busy = false, cursor, selected, expired = false;
function message(text, error=false) {
  $('status').classList.toggle('error',error);
  $('status').textContent = text;
}
function reset() {
  selected = cursor = null;
  $('more').hidden = true;
  $('list').replaceChildren();
  $('review').textContent = '검토할 신고를 선택해 주세요.';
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
  try {
    const result = await fn();
    if (!expired) message(result || '');
  } catch (e) {
    if (expired || e.status===401 || e.status===403) expire();
    else {
      if (e.status===423) reset();
      message(e.status ? e.message : '연결이 끊겼습니다. 최신 목록에서 처리 결과를 확인해 주세요.',true);
    }
  } finally {
    busy = false;
    $('refresh').disabled = expired;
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
function markSelected() {
  for (const button of $('list').children) {
    if (button.dataset.id) button.setAttribute('aria-current',String(button.dataset.id===selected));
  }
}
async function list(next=false) {
  const data = await api('reports/'+(next?'?cursor='+encodeURIComponent(cursor):''));
  const container = $('list');
  if (!next) container.replaceChildren();
  if (!data.items.length && !next) add(container,'p','접수된 신고가 없습니다.');
  for (const item of data.items) {
    const button = add(container,'button',names[item.visibility]+' · 신고 '+item.report_count+'건',
                       () => review(item.note_uuid));
    button.dataset.id = item.note_uuid;
    add(button,'time',date(item.last_report_at)).dateTime = item.last_report_at;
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
  if (action==='DELETE' && !confirm('삭제된 쪽지는 복구되지 않습니다. 삭제할까요?')) return;
  // 응답이 유실돼도 같은 변경을 자동 전송하지 않는다. 서버 상태와 이력을 다시 읽는다.
  $('review').textContent = '처리 결과를 확인하고 있습니다.';
  let failure;
  try {
    await api('notes/'+id+'/actions/',{action,expected_version:version});
  } catch (e) {
    if ([401,403,423].includes(e.status) || expired) throw e;
    failure = e;
  }
  await review(id);
  await list();
  if (failure) throw failure;
  return names[action]+' 처리가 완료되었습니다.';
}
async function review(id) {
  const url = 'notes/'+id+'/';
  const panel = $('review');
  selected = null;
  markSelected();
  panel.textContent = '검토할 신고를 선택해 주세요.';
  const data = await api(url);
  selected = id;
  markSelected();
  panel.replaceChildren();
  add(panel,'h2',names[data.visibility]+' · 신고 '+data.reports.length+'건');
  add(panel,'small','쪽지 '+data.note_uuid);
  add(panel,'h3','신고 내용');
  for (const r of data.reports) {
    const item = add(panel,'article','');
    add(item,'time',date(r.created_at)).dateTime = r.created_at;
    add(item,'p',r.reason_text);
  }
  if (data.can_read_reported_body===true) bodyControl(panel,url);
  add(panel,'h3','처리 이력');
  if (!data.history.length) add(panel,'small','처리 이력이 없습니다.');
  for (const h of data.history) {
    const item = add(panel,'article','');
    add(item,'time',date(h.acted_at)).dateTime = h.acted_at;
    add(item,'p',names[h.from_visibility]+' → '+names[h.to_visibility]);
  }
  if (data.visibility==='DELETED') return;
  const actions = add(panel,'div','');
  actions.className = 'actions';
  for (const action of [data.visibility==='PUBLIC'?'HIDE':'REPUBLISH','DELETE']) {
    const button = add(actions,'button',names[action],()=>change(id,action,data.version));
    if (action==='DELETE') button.className = 'danger';
  }
}
$('refresh').onclick = () => run(async()=>{reset(); await list();});
$('more').onclick = () => run(()=>list(true));
window.addEventListener('pagehide',expire);
window.addEventListener('pageshow',e=>{if(e.persisted) location.reload();});
document.addEventListener('visibilitychange',()=>{
  if (document.hidden) clearBody();
  if (token!==csrf()) expire();
});
window.addEventListener('wish-tree:session-end',expire);
run(()=>list());

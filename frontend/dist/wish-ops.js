/* 운영자 전용. 신고자·작성자 정보는 저장하지 않고 매번 서버의 처리 상태를 읽는다. */
window.WishDesk = (() => {
  'use strict';
  const get = id => document.getElementById(id);
  const desk = get('desk'), entry = get('deskEntry'), badge = get('deskBadge');
  const tabs = [...desk.querySelectorAll('[data-queue]')];
  const list = get('deskList'), detail = get('deskDetail'), actions = get('deskActions');
  const empty = get('deskEmpty'), status = get('deskStatus'), confirm = get('deleteDialog');
  const blank = {pending:'처리할 신고가 없습니다.', hidden:'숨긴 쪽지가 없습니다.', history:'처리 이력이 없습니다.'};
  const label = {PUBLIC:'공개', HIDDEN:'숨김', DELETED:'삭제됨',
    KEEP:'유지', HIDE:'숨김', DELETE:'삭제', REPUBLISH:'재공개'};
  const topics = {WISH:'소원', THANKS_1:'감사1', THANKS_2:'감사2', CHEER:'응원', NEW_YEAR:'새해'};
  const changed = '다른 운영자가 처리하여 목록을 갱신했습니다.';
  const newReport = '새 신고가 접수됐어요. 내용을 확인하고 다시 결정해 주세요.';
  const place = item => topics[item.topic_code]+' · '+item.page_no+'페이지 '+item.slot_no+'번';
  const pending = item => item.reports.filter(r=>!r.resolved_note_action_id).map(r=>r.report_uuid);
  const deleted = '삭제된 쪽지입니다.';
  const retrying = '연결을 확인해 주세요. 신고 내역을 다시 불러옵니다.';
  const clock = new Intl.DateTimeFormat('ko-KR', {timeZone:'Asia/Seoul',month:'2-digit',
    day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
  const stamp = date => clock.format(new Date(date));
  let api, reload, revision, timer, tab, current, queuedDelete, generation=0;
  let watching=false, polling=false, saving=false, needsReview=false, refreshTree=false;

  function add(parent, tag, text, name) {
    const el=document.createElement(tag);
    if (name) el.className=name;
    if (text !== undefined) el.textContent=text;
    parent.append(el);
    return el;
  }
  function notice(text='') {
    status.textContent=text;
    status.hidden=!text;
  }
  function placeholder(text) {
    empty.textContent=text;
    empty.hidden=!text;
    empty.classList.toggle('isEmpty',text===blank[tab]);
    get('deskContent').hidden=!!text;
  }
  function resetDetail() {
    detail.scrollTop=0;
    current=queuedDelete=null;
    needsReview=false;
    detail.replaceChildren();
    actions.replaceChildren();
    if (desk.open && confirm.open) confirm.close();
  }
  function close() {
    if (!desk.open || saving) return;
    generation++;
    resetDetail();
    list.replaceChildren();
    desk.close();
    if (refreshTree) reload();
    refreshTree=false;
  }
  function failed(error) {
    revision=null;
    if (error.status===403 || error.status===401) {
      close();
      entry.hidden=true;
      clearTimeout(timer);
    } else if (desk.open) {
      notice(error.message && error.code ? error.message : retrying);
    }
  }
  function renderDetail(item) {
    const y=detail.scrollTop;
    detail.replaceChildren();
    const head=add(detail,'div',place(item),'deskLine');
    add(head,'strong',label[item.visibility],'deskState');
    add(detail,'div',item.visibility==='DELETED' ? deleted : item.body,'deskLetter');
    const title=add(detail,'h3','신고 메시지 ');
    add(title,'b',item.reports.length);
    for (const report of item.reports) {
      const row=add(detail,'div',undefined,'deskMessage');
      if (!report.resolved_note_action_id) add(row,'b','미처리');
      add(row,'span',report.reason_text);
      add(row,'time',stamp(report.created_at));
    }
    if (item.history.length) add(detail,'h3','처리 이력');
    for (const h of item.history) {
      const row=add(detail,'div',undefined,'deskMessage');
      const outcome=h.action==='DELETE' && h.report_count ? '쪽지 삭제로 종결' : label[h.action];
      const moved=h.to_page_no ? ' · '+h.from_page_no+'페이지 '+h.from_slot_no+'번 → '+
        h.to_page_no+'페이지 '+h.to_slot_no+'번' : '';
      add(row,'span',h.operator+' · '+outcome+' · 신고 '+h.report_count+'건'+moved);
      add(row,'time',stamp(h.acted_at));
    }
    detail.scrollTop=needsReview ? 0 : y;
    actions.replaceChildren();
    if (tab==='history') return;
    if (needsReview) {
      add(actions,'button','새 신고 확인','positive').onclick=()=>{
        needsReview=false;
        notice();
        renderDetail(item);
      };
      return;
    }
    for (const action of tab==='pending'?['KEEP','HIDE']:['DELETE','REPUBLISH']) {
      const btn=add(actions,'button',label[action],action);
      btn.onclick=()=>{
        if (saving) return;
        if (action==='DELETE') {
          queuedDelete=item;
          confirm.showModal();
        } else decide(item, action);
      };
    }
  }

  async function select(id, previous=null) {
    if (current?.note_uuid===id && !previous) return;
    const key=++generation;
    if (!previous) { resetDetail(); notice(); }
    for (const row of list.querySelectorAll('[data-note]'))
      row.setAttribute('aria-pressed', String(row.dataset.note===id));
    const item=await api('ops/notes/'+id+'/');
    if (key!==generation || !desk.open) return;
    if ((tab==='pending' && (item.visibility!=='PUBLIC' || !pending(item).length)) ||
        (tab==='hidden' && item.visibility!=='HIDDEN')) {
      resetDetail();
      notice(changed);
      revision=null;
      return;
    }
    if (previous && tab==='pending') {
      const before=new Set(pending(previous));
      if (item.version!==previous.version) {
        needsReview=true;
        refreshTree=true;
      }
      if (pending(item).some(pk=>!before.has(pk))) needsReview=true;
      if (needsReview) notice(newReport);
    }
    if (queuedDelete && confirm.open && queuedDelete.note_uuid===id) {
      if (item.version!==queuedDelete.version) {
        confirm.close();
        queuedDelete=null;
        notice(changed);
      } else queuedDelete=item;
    }
    current=item;
    renderDetail(item);
  }

  async function loadQueue(keep=false, cursor='') {
    const key=++generation, previous=keep ? current : null;
    const query='ops/reports/?tab='+tab+'&limit=30&cursor=';
    const records=await api(query+encodeURIComponent(cursor));
    // 자동 갱신 시 더 보기로 열었던 페이지의 선택과 스크롤 위치를 보존한다.
    const loaded=list.querySelectorAll('[data-note]').length;
    while (!cursor && keep && records.items.length<loaded && records.next_cursor) {
      if (key!==generation || !desk.open) return;
      const next=await api(query+encodeURIComponent(records.next_cursor));
      records.items.push(...next.items);
      records.next_cursor=next.next_cursor;
    }
    if (!desk.open || key!==generation) return;
    const x=list.scrollLeft, y=list.scrollTop;
    const target=previous?.note_uuid;
    if (!cursor) list.replaceChildren();
    list.querySelector('.deskMore')?.remove();
    for (const item of records.items) {
      const row=add(list,'button',undefined,'deskRow');
      row.dataset.note=item.note_uuid;
      const top=add(row,'span',place(item),'deskLine');
      if (tab==='pending') add(top,'b',item.pending_count+'건');
      else if (tab==='history') add(top,'b',label[item.last_action]);
      add(row,'strong',item.visibility==='DELETED'?deleted:item.preview);
      add(row,'time',stamp(item.latest));
      row.onclick=()=>{ if (!saving) select(item.note_uuid).catch(failed); };
    }
    if (records.next_cursor) {
      const more=add(list,'button','더 보기','deskMore');
      more.onclick=()=>{ if (!saving) loadQueue(true,records.next_cursor).catch(failed); };
    }
    list.scrollLeft=x;
    list.scrollTop=y;
    if (cursor) return;
    const found=target && [...list.children].some(row=>row.dataset.note===target);
    if (previous && !found) {
      resetDetail();
      notice(changed);
      refreshTree=true;
    }
    placeholder(records.items.length ? '' : blank[tab]);
    if (!records.items.length) return;
    if (found) await select(target,previous);
    else {
      const message=status.textContent;
      await select(records.items[0].note_uuid);
      if (key+1===generation) notice(message);
    }
  }

  // 집계가 바뀌었을 때만 목록과 상세를 다시 읽는다.
  async function sync() {
    if (polling || entry.hidden || saving || document.hidden) return;
    polling=true;
    try {
      const result=await api('ops/reports/?tab=summary');
      if (entry.hidden || saving) return;
      if (status.textContent===retrying) notice();
      const count=result.counts.pending;
      badge.textContent=count;
      badge.hidden=!count;
      for (const button of tabs) button.firstElementChild.textContent=result.counts[button.dataset.queue];
      const next=result.revision.join('/');
      if (revision!==next) {
        if (revision && revision.split('/')[1]!==String(result.revision[1])) refreshTree=true;
        revision=next;
        if (desk.open) await loadQueue(true);
      }
    } catch (error) { failed(error); }
    finally { polling=false; }
  }
  // 대기 요청은 화면당 하나만 유지한다. 수신·만료 후에는 권한과 최신 집계를 다시 확인한다.
  async function watch() {
    if (watching || entry.hidden || document.hidden) return;
    watching=true;
    clearTimeout(timer);
    let delay=0;
    try {
      await sync();
      if (entry.hidden || document.hidden) return;
      if (saving || polling) { delay=250; return; }
      if (!revision) { delay=2000; return; }
      await api('ops/changes/?since='+revision.replace('/',','));
    } catch (error) {
      // 구독 불가 시에도 집계 조회로 복구한다.
      if (error.status===403 || error.status===401) failed(error);
      delay=2000;
    } finally {
      watching=false;
      if (!entry.hidden && !document.hidden) timer=setTimeout(watch,delay);
    }
  }
  async function decide(item, action) {
    if (saving || current!==item || needsReview) return;
    saving=true;
    generation++;
    const body={action,expected_version:item.version};
    if (action==='HIDE' || action==='KEEP') body.report_ids=pending(item);
    for (const btn of desk.querySelectorAll('button')) btn.disabled=true;
    try {
      const result=await api('ops/notes/'+item.note_uuid+'/actions/','POST',body);
      channel?.postMessage('changed');
      resetDetail();
      refreshTree=true;
      notice(action==='REPUBLISH' ? place(result)+'에 재공개했습니다.' :
        action==='KEEP'?'공개 상태를 유지했습니다.':action==='HIDE'?'쪽지를 숨겼습니다.':'쪽지를 삭제했습니다.');
    } catch (error) {
      if (error.code==='REPORTS_CHANGED') {
        needsReview=true;
        notice(newReport);
        actions.replaceChildren();
      } else if (error.status===409 || error.status===404) {
        resetDetail();
        notice(changed);
        refreshTree=true;
      } else {
        saving=false;
        failed(error);
      }
    } finally {
      saving=false;
      for (const btn of desk.querySelectorAll('button')) btn.disabled=false;
      revision=null;
      await sync();
    }
  }
  function showTab(queue) {
    if (saving) return;
    generation++;
    tab=queue;
    for (const button of tabs) button.setAttribute('aria-pressed',String(button.dataset.queue===tab));
    resetDetail();
    notice();
    list.replaceChildren();
    placeholder('목록을 불러오는 중입니다.');
    loadQueue().catch(failed);
  }
  for (const button of tabs) button.onclick=()=>showTab(button.dataset.queue);
  get('deskClose').onclick=close;
  desk.oncancel=e=>{ e.preventDefault(); close(); };
  entry.onclick=()=>{
    desk.showModal();
    showTab('pending');
    sync();
  };
  const channel=typeof BroadcastChannel==='function' ? new BroadcastChannel('wish-moderation') : null;
  if (channel) channel.onmessage=sync;
  function notify() {
    // 탭 간에는 변경 신호만 전달한다. 원문과 권한은 API에서 다시 확인한다.
    channel?.postMessage('changed');
    sync();
  }
  function resume() {
    if (watching) sync();
    else watch();
  }
  window.addEventListener('online',resume);
  document.addEventListener('visibilitychange',resume);
  return {
    close, notify,
    confirmDelete() { if (queuedDelete) return decide(queuedDelete,'DELETE'); },
    enable(allowed, request, refresh) {
      api=request;
      reload=refresh;
      if (!allowed) { entry.hidden=true; clearTimeout(timer); close(); return; }
      if (!entry.hidden) return;
      entry.hidden=false;
      watch();
      if (location.hash==='#reports') entry.click();
    }
  };
})();

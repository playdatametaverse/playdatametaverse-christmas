(() => {
  'use strict';
  const config=JSON.parse(document.getElementById('campusViewConfig')?.textContent||'{}');
  const schedule=config.operatingWindow;
  if(!schedule?.open)return;
  const end=Date.parse(schedule.ends);
  const start=Date.parse(config.serverTime);
  if(!Number.isFinite(end)||!Number.isFinite(start))return;
  const origin=performance.getEntriesByType('navigation')[0]?.responseStart||performance.now();
  const remaining=()=>end-start-(performance.now()-origin);
  let closing=false,exited=false,waitTimer,resultTimer;
  const banner=document.createElement('aside');
  banner.id='eventCountdown';
  banner.setAttribute('popover','manual');
  banner.setAttribute('role','timer');
  document.body.append(banner);
  const dialog=document.createElement('dialog');
  dialog.id='eventSettlement';
  dialog.innerHTML='<h2>운영 시간이 끝났어요</h2><p role="status"></p><button type="button">닫고 퇴장하기</button>';
  document.body.append(dialog);
  const copy=dialog.querySelector('p');
  const leaveButton=dialog.querySelector('button');
  function leave(pending=false){
    if(exited)return;
    exited=true;
    window.dispatchEvent(new Event('wish-tree:session-end'));
    location.replace('/accounts/event-exit/'+(pending?'?pending=1':''));
  }
  leaveButton.onclick=()=>leave();
  dialog.oncancel=e=>{e.preventDefault();if(!leaveButton.hidden)leave();};
  function result(message){
    if(exited||resultTimer)return;
    clearTimeout(waitTimer);
    copy.textContent=message;
    leaveButton.hidden=false;
    if(!dialog.open)dialog.showModal();
    resultTimer=setTimeout(()=>leave(),10000);
  }
  function closeEvent(){
    if(closing)return;
    closing=true;
    clearInterval(clock);clearTimeout(cutoff);
    banner.remove();
    window.CampusApp?.presence.close();
    const playing=window.CampusTutorial?.finishAtClose?.() || window.CampusArcade?.finishAtClose?.();
    const study=window.CampusLearning?.finishAtClose();
    const order=window.CampusMarket?.finishAtClose();
    const note=window.CampusWishTree?.finishAtClose();
    const jobs=[study,order,note].filter(Boolean);
    if(playing){
      // A market request from before this round can still be in flight.
      for(const job of jobs)job.catch(()=>{});
      return;
    }
    if(!jobs.length)return leave();
    leaveButton.hidden=true;
    copy.textContent='마감 전에 접수된 결과를 확인하고 있어요.';
    dialog.showModal();
    waitTimer=setTimeout(()=>leave(true),10000);
    Promise.all(jobs).then(messages=>result(messages.join(' '))).catch(()=>{
      copy.textContent='처리 확인 중 · 확인되지 않은 결과는 다음 접속 시 확인해 주세요.';
    });
  }
  function tick(){
    const left=remaining();
    if(left<=0)return closeEvent();
    if(left>60000)return;
    if(banner.dataset.second===String(Math.ceil(left/1000)))return;
    banner.dataset.second=String(Math.ceil(left/1000));
    banner.textContent='마감까지 '+Math.ceil(left/1000)+'초 · 자동 퇴장 시 보내지 않은 쪽지 초안이 삭제됩니다';
    if(banner.showPopover&&!banner.matches(':popover-open'))banner.showPopover();
  }
  window.CampusClosing={get active(){return closing;},remaining,closeEvent,
    arcadeFinished(){if(closing&&!resultTimer)resultTimer=setTimeout(()=>leave(),10000);},
    arcadeClosed(){if(closing)leave();}};
  const clock=setInterval(tick,250);
  const cutoff=setTimeout(closeEvent,Math.max(0,remaining()));
  document.addEventListener('visibilitychange',()=>{if(!closing)tick();});
  window.addEventListener('pageshow',e=>{if(e.persisted)location.reload();});
  new MutationObserver(()=>{
    if(!closing&&banner.showPopover&&banner.matches(':popover-open')){banner.hidePopover();banner.showPopover();}
  }).observe(document.body,{attributes:true,attributeFilter:['open'],subtree:true});
  tick();

  async function recover(){
    const url='/api/christmas/results/';
    const response=await fetch(url,{cache:'no-store'});
    if(!response.ok)return;
    const {results}=await response.json();
    if(closing||!results?.length)return;
    const labels={PURCHASE:'구매',NOTE_REGISTER:'쪽지 등록',GAME_RESULT:'게임 기록',GAME_REWARD:'게임 보상',LEARNING_SETTLE:'학습 정산',TUTORIAL_REWARD:'튜토리얼 보상'};
    const rows=results.filter(r=>Date.parse(r.wait_started_at)<Date.parse(schedule.starts));
    if(!rows.length)return;
    const summary=document.createElement('dialog');
    summary.className='event-receipts';
    const title=document.createElement('h2');
    title.textContent='지난 운영 시간의 처리 결과';
    summary.append(title);
    for(const row of rows){
      const p=document.createElement('p');
      const outcome=row.status==='PENDING'?'처리 확인 중':row.status==='FAILED'||(row.request_kind==='NOTE_REGISTER'&&row.result_code!=='REGISTERED')?'처리되지 않았어요':'처리 완료';
      p.textContent=(labels[row.request_kind]||'이벤트')+' · '+outcome;
      summary.append(p);
    }
    const ack=document.createElement('button');
    ack.textContent='확인';
    ack.onclick=async()=>{
      ack.disabled=true;
      const token=document.querySelector('#campusLogoutForm input[name=csrfmiddlewaretoken]').value;
      try{
        for(const row of rows.filter(r=>r.status!=='PENDING')){
          const response=await fetch(url+row.pending_uuid+'/ack/',{method:'POST',headers:{'X-CSRFToken':token}});
          if(!response.ok)throw Error();
        }
      }catch{
        // Unacknowledged receipts remain available on the next visit.
      }finally{summary.close();}
    };
    summary.append(ack);document.body.append(summary);summary.showModal();
  }
  window.addEventListener('campus:ready',()=>recover().catch(()=>{}),{once:true});
})();
(() => {
  'use strict';
  const dialog=document.createElement('dialog');dialog.className='christmas-hideout';
  dialog.setAttribute('aria-label','성탄 광장의 숨은 손님');
  const bar=document.createElement('header'),title=document.createElement('strong'),close=document.createElement('button');
  title.textContent='성탄 광장의 숨은 손님';close.type='button';close.textContent='캠퍼스로 돌아가기 ×';
  const frame=document.createElement('iframe');frame.title='크리스마스 숨바꼭질 대기실';
  const error=document.createElement('p');error.hidden=true;error.className='hideout-connection-error';bar.append(title,close);dialog.append(bar,error,frame);document.body.append(dialog);
  let onClose,generation=0;
  function leave(){if(!dialog.open)return;dialog.close();}
  close.addEventListener('click',leave);
  dialog.addEventListener('close',()=>{generation++;frame.src='about:blank';onClose?.();onClose=null;});
  window.CampusHideout={get blocking(){return dialog.open;},open(callback){
    if(dialog.open)return;
    onClose=callback;
    const url=new URL(location.origin);url.port=String(JSON.parse(document.getElementById('campusPresenceConfig')?.textContent||'{}').hideoutPort||14046);url.pathname='/';
    const current=++generation;error.hidden=true;frame.src='about:blank';dialog.showModal();close.focus({preventScroll:true});
    fetch('/api/campus/hideout-ticket/',{credentials:'same-origin',cache:'no-store'}).then(async response=>{
      const data=await response.json();if(!response.ok)throw Error(data.message||'로그인을 확인해 주세요.');
      if(dialog.open&&current===generation){url.hash=new URLSearchParams({ticket:data.ticket}).toString();frame.src=url.href;}
    }).catch(failure=>{if(dialog.open&&current===generation){error.textContent=failure.message;error.hidden=false;}});
  },close:leave};
})();

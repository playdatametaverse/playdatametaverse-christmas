(() => {
  'use strict';
  const coarse=window.matchMedia('(pointer: coarse)');
  const android=/Android/i.test(navigator.userAgent);
  // iPadOS may report MacIntel. A Mac trackpad alone must never enable mobile controls.
  const ipadDesktop=navigator.platform==='MacIntel'&&typeof navigator.standalone==='boolean';
  const mobile=android||/iPhone|iPad|iPod/i.test(navigator.userAgent)||ipadDesktop;
  const enabled=()=>mobile && navigator.maxTouchPoints>0 && coarse.matches;
  const detect=()=>document.documentElement.classList.toggle('touch-campus',enabled());
  detect();
  coarse.addEventListener('change',detect);

  const fullscreen=document.getElementById('touchFullscreen');
  if(android && fullscreen && document.fullscreenEnabled && document.documentElement.requestFullscreen){
    const hint=document.getElementById('touchScreenHint');
    function syncFullscreen(){
      fullscreen.hidden=false;
      hint.hidden=true;
      fullscreen.textContent=document.fullscreenElement?'전체 화면 끄기':'전체 화면 켜기';
    }
    syncFullscreen();
    document.addEventListener('fullscreenchange',syncFullscreen);
    fullscreen.addEventListener('click',async()=>{
      try{
        if(document.fullscreenElement)await document.exitFullscreen();
        else await document.documentElement.requestFullscreen();
        document.getElementById('settingsDialog').close();
      }catch{
        hint.textContent='전체 화면을 전환할 수 없어요. 브라우저 설정을 확인해 주세요.';
        hint.hidden=false;
      }
    });
  }

  function create({root,snow,jump,social,interact,blocked,send}){
    const stick=root.querySelector('.touch-stick'),knob=stick.querySelector('i');
    const use=root.querySelector('.touch-use'),label=use.querySelector('span');
    const big=root.querySelector('[data-pad="f"]'),chat=root.querySelector('[data-pad="chat"]');
    const fingers=new Map(),keys=new Set();
    const directions=['d','ds','s','sa','a','aw','w','wd'];
    function move(e){
      const box=stick.getBoundingClientRect(),x=e.clientX-box.left-box.width/2,y=e.clientY-box.top-box.height/2;
      const distance=Math.hypot(x,y),limit=box.width*.30;
      const scale=distance>limit?limit/distance:1;
      knob.style.transform='translate('+x*scale+'px,'+y*scale+'px)';
      for(const k of 'wasd')keys.delete(k);
      keys.delete('shift');
      if(distance>limit*.15){
        const direction=directions[(Math.round(Math.atan2(y,x)*4/Math.PI)+8)%8];
        for(const k of direction)keys.add(k);
        if(distance>=limit*.75)keys.add('shift');
      }
      send();
    }
    function release(id){
      const button=fingers.get(id);
      if(!button)return;
      fingers.delete(id);
      button.classList.remove('pressed');
      const action=button.dataset.pad;
      if(action==='stick'){
        knob.style.transform='';
        for(const k of ['w','a','s','d','shift'])keys.delete(k);
        send();
      }else if(action==='guard'){
        keys.delete('control');send();
      }else if(action==='z'||action==='f')snow.release(action);
    }
    function reset(){
      if(!fingers.size)return;
      for(const button of fingers.values())button.classList.remove('pressed');
      fingers.clear();
      keys.clear();
      knob.style.transform='';
      snow.stop();
      send();
    }
    root.addEventListener('pointerdown',e=>{
      const b=e.target.closest('button');
      if(!b||b.disabled||b.hidden||e.button!==0||root.hidden||blocked())return;
      e.preventDefault();
      if([...fingers.values()].includes(b))return;
      b.setPointerCapture(e.pointerId);
      fingers.set(e.pointerId,b);b.classList.add('pressed');
      switch(b.dataset.pad){
        case 'stick': move(e);break;
        case 'guard': keys.add('control');send();break;
        case 'z':case 'f': snow.press(b.dataset.pad);break;
        case 'jump': jump.trigger();break;
        case 'use': interact();break;
        case 'chat': social.focusChat();break;
        case 'settings': social.openSettings();break;
      }
    });
    root.addEventListener('pointermove',e=>{
      if(fingers.get(e.pointerId)===stick&&!blocked())move(e);
    });
    for(const name of ['pointerup','pointercancel','lostpointercapture'])
      root.addEventListener(name,e=>release(e.pointerId));
    root.addEventListener('contextmenu',e=>e.preventDefault());
    for(const name of ['blur','orientationchange','pagehide'])window.addEventListener(name,reset);
    document.addEventListener('visibilitychange',reset);
    coarse.addEventListener('change',reset);

    function sync(paused,item,zone){
      const hide=!enabled()||paused;
      if(root.hidden!==hide)root.hidden=hide;
      if(hide){reset();return;}
      const pile=snow.nearPile;
      const text=pile?(snow.packing?'제작 취소':'눈 뭉치기'):
        !item?'':item.action==='manager_greet'||item.action==='guide'?'대화하기':
        item.action==='gift_market'?'마켓 열기':item.type==='winter-arcade'?'게임하기':
        item.id==='christmas-signature-tree'?'소원 빌기':item.toFloor?'이동하기':'상호작용';
      if(label.textContent!==text)label.textContent=text;
      if(use.hidden!==!text)use.hidden=!text;
      const outside=zone==='outside';
      if(big.hidden!==outside)big.hidden=outside;
      for(const [id,button] of fingers){
        if(button.hidden||zone==='warm'&&button.dataset.pad==='z')release(id);
      }
      const disabled=document.getElementById('chatOpen').disabled;
      if(chat.disabled!==disabled)chat.disabled=disabled;
    }
    return {keys,reset,sync};
  }
  window.CampusTouch={create,enabled};
})();

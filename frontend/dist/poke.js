/* A server-accepted, transient hand overlay; character and wallet positions stay untouched. */
(() => {
  'use strict';
  const diagonal=Math.SQRT1_2;
  const vectors={up:[0,-1],down:[0,1],left:[-1,0],right:[1,0],
    'up-left':[-diagonal,-diagonal],'up-right':[diagonal,-diagonal],
    'down-left':[-diagonal,diagonal],'down-right':[diagonal,diagonal]};
  const reducedMotion=window.matchMedia('(prefers-reduced-motion: reduce)');
  const duration=220,reactionDuration=240,interval=250;
  function directionVector(P,dir){
    const [x,y]=vectors[dir],floor=P.inverseVector(x,y),scale=1/Math.hypot(floor.x,floor.y);
    return {x:x*scale,y:y*scale};
  }
  function effect(actor,key,t,limit){
    const value=actor[key];
    if(!value)return null;
    if(t-value.started>=limit){delete actor[key];return null;}
    return value;
  }
  function targets(floor){
    const world=window.CampusWorlds?.[floor];
    return [...(world?.npcs||[]).filter(actor=>actor.managerNpc),...(world?.objects||[]).filter(o=>o.action==='guard_sandbag'||o.type==='guide-npc'||o.type==='winter-manager').map(o=>o._guardTarget||(o._guardTarget={id:o.id,x:o.x+o.w/2,y:o.y+o.h/2,guarding:o.action==='guard_sandbag'}))];
  }
  function action(actor,t){
    const loop=actor._campusPokeLoop;
    if(loop){
      if(Number.isFinite(loop.lastHit)&&t-loop.lastHit>350)loop.reach=72;
      if(Number.isFinite(loop.updatedAt)&&t-loop.updatedAt>1600){loop.paused=true;return null;}
      else{loop.paused=false;const phase=Math.max(0,t-loop.started)%interval;return {...loop,started:t-phase,stroke:Math.floor(Math.max(0,t-loop.started)/interval),loop:true};}
    }
    return effect(actor,'_campusPoke',t,duration);
  }
  function pose(actor,t){
    const current=action(actor,t);
    if(!current)return actor;
    const parts=current.dir.split('-'),dir=parts.includes(actor.dir)?actor.dir:parts.at(-1);
    return {...actor,dir,moving:current.loop?actor.moving:false};
  }
  function react(ctx,actor,t,P){
    const deflect=effect(actor,'_campusPokeDeflect',t,260);
    if(deflect&&!reducedMotion.matches){const p=(t-deflect.started)/260,v=directionVector(P,deflect.dir);ctx.translate(-v.x*Math.sin(p*Math.PI)*7,Math.sin(p*Math.PI*4)*2);ctx.rotate(Math.sin(p*Math.PI)*-.12);}
    const hit=effect(actor,'_campusPokeReaction',t,reactionDuration);
    if(!hit||reducedMotion.matches)return;
    const p=(t-hit.started)/reactionDuration,fade=Math.max(0,1-p);
    const v=directionVector(P,hit.dir);
    ctx.translate(v.x*Math.sin(p*Math.PI)*3,Math.sin(p*Math.PI*5)*1.2*fade);
    ctx.rotate(Math.sin(p*Math.PI*3)*.11*fade);
  }
  function guard(ctx,actor,t){
    if(!actor.guarding&&!actor._campusGuardPulse)return;
    const pulse=actor._campusGuardPulse?Math.max(0,1-(t-actor._campusGuardPulse.started)/420):0;
    if(actor._campusGuardPulse&&pulse<=0)delete actor._campusGuardPulse;
    const moving=!reducedMotion.matches,phase=moving?t/520:0,breath=moving?Math.sin(phase)*.65:0;
    ctx.save();
    // The low, open ring and side crescents leave the face and torso readable.
    ctx.fillStyle='#6b39442c';ctx.beginPath();ctx.ellipse(0,1,27+pulse*3,5.5+pulse,0,0,Math.PI*2);ctx.fill();
    ctx.strokeStyle='#6d3a42';ctx.lineWidth=3.2;ctx.globalAlpha=.85;
    ctx.beginPath();ctx.ellipse(0,1,28+pulse*4,6+pulse,0,0,Math.PI*2);ctx.stroke();
    ctx.strokeStyle='#f4cd84';ctx.lineWidth=1.5;ctx.globalAlpha=.96;
    ctx.beginPath();ctx.ellipse(0,0,26+pulse*4,5+pulse,0,.12*Math.PI,.88*Math.PI);ctx.stroke();
    ctx.beginPath();ctx.ellipse(0,0,26+pulse*4,5+pulse,0,1.12*Math.PI,1.88*Math.PI);ctx.stroke();
    for(const side of [-1,1]){
      const x=side*(23+pulse*2),top=-32+breath;
      ctx.save();
      ctx.fillStyle='#f6dcae38';ctx.globalAlpha=.7;
      ctx.beginPath();ctx.moveTo(side*21,-7);ctx.bezierCurveTo(side*29,-13,side*31,top+12,side*18,top);ctx.lineTo(side*22,top+7);ctx.bezierCurveTo(side*29,top+14,side*27,-13,side*21,-7);ctx.fill();
      ctx.globalAlpha=.96;ctx.lineCap='round';
      ctx.strokeStyle='#6a3941';ctx.lineWidth=5.5;
      ctx.beginPath();ctx.moveTo(side*22,-7);ctx.bezierCurveTo(side*30,-16,side*30,top+9,side*18,top);ctx.stroke();
      ctx.strokeStyle='#f4c982';ctx.lineWidth=2.5;
      ctx.beginPath();ctx.moveTo(side*22,-7);ctx.bezierCurveTo(side*30,-16,side*30,top+9,side*18,top);ctx.stroke();
      ctx.strokeStyle='#fff2cf';ctx.lineWidth=.75;
      ctx.beginPath();ctx.moveTo(side*23,-10);ctx.bezierCurveTo(side*28,-17,side*28,top+9,side*19,top+2);ctx.stroke();
      // A small winter star crest anchors each edge.
      ctx.translate(x,-19+breath);ctx.rotate(side*.23);
      ctx.strokeStyle='#f2d9a5';ctx.lineWidth=5;ctx.beginPath();ctx.moveTo(0,11);ctx.lineTo(0,-9);ctx.stroke();
      ctx.strokeStyle='#543038';ctx.lineWidth=6;ctx.beginPath();ctx.moveTo(0,5);ctx.lineTo(0,-11);ctx.stroke();
      ctx.strokeStyle='#f1a6b4';ctx.lineWidth=1.5;
      for(const y of [-7,-1]){ctx.beginPath();ctx.moveTo(-2.5,y);ctx.lineTo(2.5,y-1.5);ctx.stroke();}
      ctx.fillStyle='#fff3d5';ctx.beginPath();ctx.moveTo(0,-15);ctx.lineTo(3.5,-11);ctx.lineTo(0,-7);ctx.lineTo(-3.5,-11);ctx.closePath();ctx.fill();
      ctx.restore();
    }
    if(actor.guarding){
      for(let i=0;i<4;i++){
        const a=i*Math.PI/2+phase*.22,r=29;
        ctx.fillStyle=i%2?'#f3b8c4':'#ffe8b2';ctx.globalAlpha=.65;
        ctx.beginPath();ctx.arc(Math.cos(a)*r,Math.sin(a)*7-4,1.2,0,Math.PI*2);ctx.fill();
      }
    }
    if(pulse>0){
      const spread=1-pulse;ctx.globalAlpha=pulse;
      ctx.strokeStyle='#fff1cc';ctx.lineWidth=2;
      for(const side of [-1,1]){
        ctx.beginPath();ctx.ellipse(0,-24,30+spread*19,24+spread*10,0,side<0?.65*Math.PI:-.35*Math.PI,side<0?1.35*Math.PI:.35*Math.PI);ctx.stroke();
      }
      for(let i=0;i<6;i++){
        const a=i*Math.PI/3+Math.PI/6,r=31+spread*(moving?17:5),x=Math.cos(a)*r,y=Math.sin(a)*r*.64-22;
        ctx.save();ctx.translate(x,y);ctx.rotate(Math.PI/4);ctx.fillStyle=i%2?'#f5b3bf':'#ffe5ab';ctx.fillRect(-2,-2,4,4);ctx.restore();
      }
    }
    ctx.restore();
  }

  function draw(ctx,actor,t,P,behind){
    const active=action(actor,t);if(!active||behind)return;
    const progress=Math.max(0,Math.min(1,(t-active.started)/duration)),v=directionVector(P,active.dir),reach=10+Math.sin(progress*Math.PI)*15;
    ctx.save();ctx.strokeStyle='#e8c39d';ctx.lineWidth=4;ctx.lineCap='round';ctx.beginPath();ctx.moveTo(v.x*5,-18+v.y*5);ctx.lineTo(v.x*reach,-18+v.y*reach);ctx.stroke();ctx.fillStyle='#f2d3af';ctx.beginPath();ctx.arc(v.x*reach,-18+v.y*reach,3,0,Math.PI*2);ctx.fill();ctx.restore();
  }
  function debris(ctx,age,count,radius){
    const motion=reducedMotion.matches?0:age;
    for(let i=0;i<count;i++){
      const a=i*2.39996,r=radius*(.2+motion)*(.55+(i%4)*.15);
      ctx.save();ctx.translate(Math.cos(a)*r,Math.sin(a)*r*.65+motion*motion*22);ctx.rotate(a+motion*4);
      ctx.fillStyle=['#603329','#e0b477','#8c4b32','#ffd0d9'][i%4];ctx.fillRect(-1.3,-1,2.6+(i%2),2.2);ctx.restore();
    }
  }
  function impact(){ }
  function contact(ctx,actor,t,P){
    impact(ctx,actor,t);
    const hit=effect(actor,'_campusPokeReaction',t,reactionDuration);
    if(!hit)return;
    const age=Math.max(0,(t-hit.started)/reactionDuration),v=directionVector(P,hit.dir);
    ctx.save();ctx.translate(-v.x*9,-13-v.y*6);ctx.globalAlpha*=1-age;
    ctx.strokeStyle='#d9a64e';ctx.lineWidth=1.4;ctx.lineCap='round';
    for(let i=0;i<5;i++){const a=i*Math.PI*2/5;ctx.beginPath();ctx.moveTo(Math.cos(a)*3,Math.sin(a)*3);ctx.lineTo(Math.cos(a)*6.5,Math.sin(a)*6.5);ctx.stroke();}
    ctx.restore();
  }
  function create({getPlayer,getPresence,getClassroom,getInput=()=>[],isBlocked,notify=()=>{}}){
    const button=document.getElementById('campusPokeButton'),held=new Set(),seen=new Set();
    let lastContext='',readyAt=0,pulseTimer=null,suppressClick=false;
    function context(){const classroom=getClassroom();return classroom.blocking?{context:'classroom',subject:classroom.subject}:{context:'world',floor:getPlayer().floor};}
    function selfActor(){return getClassroom().blocking?getClassroom().actor:getPlayer();}
    function actors(){return [getPlayer(),...getPresence().peers.values(),getClassroom().actor,...(getClassroom().residents||[])].filter(Boolean);}
    function finish(actor){
      const loop=actor?._campusPokeLoop;if(!loop)return;
      const now=performance.now(),phase=Math.max(0,now-loop.started)%interval;
      if(phase<duration&&(!Number.isFinite(actor.receivedAt)||now-actor.receivedAt<=750))actor._campusPoke={...loop,started:now-phase};
      delete actor._campusPokeLoop;
    }
    function facing(actor,t){
      const keys=new Set(getInput()),dx=Number(keys.has('d')||keys.has('arrowright'))-Number(keys.has('a')||keys.has('arrowleft')),
        dy=Number(keys.has('s')||keys.has('arrowdown'))-Number(keys.has('w')||keys.has('arrowup'));
      let direction=dx&&dy?(dy<0?'up':'down')+'-'+(dx<0?'left':'right'):dx?(dx<0?'left':'right'):dy?(dy<0?'up':'down'):null;
      if(dx&&dy)actor._campusPokeDiagonalAt=t;
      else if(direction&&actor._campusPokeFacing?.includes('-')&&t-(actor._campusPokeDiagonalAt||0)<80)direction=actor._campusPokeFacing;
      if(direction)actor._campusPokeFacing=direction;
      return actor._campusPokeFacing||actor.dir;
    }
    function predict(t){
      const actor=selfActor();
      if(!actor||actor._campusPokeLoop||t<readyAt)return;
      actor._campusPokeLoop={id:'local',started:t,updatedAt:t,dir:facing(actor,t),reach:72};
      delete actor._campusPoke;readyAt=t+interval;
    }
    function setHeld(active,source='keyboard'){
      if(active){
        if(held.has(source)||isBlocked()||document.hidden||getInput().includes('control'))return;
        if(!getPresence().connected){notify('연결된 뒤 찌르기를 이용해 주세요.');return;}
        held.add(source);
        getPresence().setPoking(true,context(),getInput());predict(performance.now());
      }else{
        held.delete(source);
        if(!held.size){getPresence().setPoking(false,null,getInput());finish(selfActor());}
      }
    }
    function stop(clearMovement=false){
      held.clear();clearTimeout(pulseTimer);pulseTimer=null;
      getPresence().setPoking(false,null,clearMovement||isBlocked()||document.hidden?[]:getInput());finish(selfActor());
    }
    function trigger(){
      if(performance.now()<readyAt)return;
      setHeld(true,'pulse');clearTimeout(pulseTimer);
      pulseTimer=setTimeout(()=>setHeld(false,'pulse'),90);
    }
    function receive(packet){


      if(!packet||typeof packet.id!=='string' ||typeof packet.actorId!=='string'||!Object.hasOwn(vectors,packet.dir))return;
      const view=context(),presence=getPresence(),own=packet.actorId===presence.selfId;
      if(packet.context!==view.context||(view.context==='classroom'?packet.subject!==view.subject||!own:packet.floor!==view.floor))return;
      const classroom=getClassroom(),source=view.context==='classroom'?classroom.actor:own?getPlayer():presence.peers.get(packet.actorId);
      if(!source)return;

      const now=performance.now();
      if(packet.type==='poke_state'){
        if(typeof packet.active!=='boolean')return;
        if(!packet.active){if(source._campusPokeLoop?.id===packet.id)finish(source);return;}
        if(own&&!held.size)return;
        const phase=Number.isFinite(packet.phaseMs)?Math.max(0,Math.min(interval-1,packet.phaseMs)):0;
        const old=source._campusPokeLoop;
        const same=old?.id===packet.id;
        source._campusPokeLoop={id:packet.id,dir:packet.dir,started:same?old.started:now-phase-(packet.stroke===1?interval:0),updatedAt:now,reach:same?old.reach:72,lastHit:same?old.lastHit:undefined};
        delete source._campusPoke;
        if(own){source._campusPokeFacing=packet.dir;readyAt=Math.max(readyAt,now+interval-phase);}
        return;
      }
      if(!['poke_hit','poke'].includes(packet.type)||(packet.targetId!==null&&typeof packet.targetId!=='string')||seen.has(packet.id))return;
      seen.add(packet.id);if(seen.size>128)seen.delete(seen.values().next().value);
      const target=view.context==='classroom'?classroom.residents.find(actor=>actor.id===packet.targetId):packet.targetId===presence.selfId?getPlayer():(presence.peers.get(packet.targetId)||targets(view.floor).find(a=>a.id===packet.targetId));
      const distance=target?Math.hypot(target.x-source.x,target.y-source.y):72,reach=Number.isFinite(distance)?Math.min(72,distance):72;
      if(source._campusPokeLoop){source._campusPokeLoop.reach=reach;source._campusPokeLoop.lastHit=now;}
      if(packet.type==='poke')source._campusPoke={started:now,dir:packet.dir,reach};
      if(packet.blocked&&target){target._campusGuardPulse={started:now};source._campusPokeDeflect={started:now,dir:packet.dir};}
      else if(target)target._campusPokeReaction={started:now,dir:packet.dir};
    }
    function tick(t){
      const current=JSON.stringify(context());
      if(current!==lastContext){stop();for(const actor of actors()){delete actor._campusPokeLoop;delete actor._campusPoke;delete actor._campusPokeReaction;delete actor._campusPokeFacing;delete actor._campusPokeDiagonalAt;}lastContext=current;}
      if(isBlocked()||!getPresence().connected||document.hidden||getInput().includes('control'))stop();
      const actor=selfActor();if(actor){facing(actor,t);if(held.size){predict(t);if(actor._campusPokeLoop){actor._campusPokeLoop.dir=actor._campusPokeFacing||actor.dir;actor._campusPokeLoop.updatedAt=t;}}}
      if(button){const disabled=!getPresence().connected||isBlocked();if(button.disabled!==disabled)button.disabled=disabled;button.setAttribute('aria-pressed',String(held.size>0));}
    }
    lastContext=JSON.stringify(context());
    document.addEventListener('keyup',event=>{
      const key=window.CampusKeyboard.key(event);
      if(key==='z')setHeld(false,'keyboard');
      if(key==='enter')setHeld(false,'button-key');
    });
    window.addEventListener('blur',()=>stop(true));window.addEventListener('pagehide',()=>stop(true));
    document.addEventListener('visibilitychange',()=>{if(document.hidden)stop();});
    document.addEventListener('focusin',event=>{if(event.target!==button&&event.target.closest?.('input,textarea,select,button,a,[contenteditable="true"]'))stop();});
    button?.addEventListener('pointerdown',event=>{if(event.button!==0)return;event.preventDefault();suppressClick=true;button.focus({preventScroll:true});button.setPointerCapture(event.pointerId);setHeld(true,'pointer');});
    for(const type of ['pointerup','pointercancel','lostpointercapture'])button?.addEventListener(type,()=>setHeld(false,'pointer'));
    button?.addEventListener('click',()=>{if(suppressClick){suppressClick=false;return;}trigger();});
    button?.addEventListener('keydown',event=>{
      if((event.isComposing&&!window.CampusKeyboard.isGameKey(event))||(event.ctrlKey&&!event.code.startsWith('Control'))||event.altKey||event.metaKey)return;
      const key=window.CampusKeyboard.key(event);
      if(key==='z'||key==='enter'){event.preventDefault();event.stopImmediatePropagation();if(!event.repeat)setHeld(true,key==='z'?'keyboard':'button-key');}
    });
    return {receive,trigger,setHeld,stop,tick,get held(){return held.size>0;}};
  }
  window.CampusPoke={create,pose,react,draw,contact,guard,action,targets};
})();

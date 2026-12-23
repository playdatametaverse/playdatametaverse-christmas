(() => {
  'use strict';
  const reducedMotion=window.matchMedia('(prefers-reduced-motion: reduce)');
  const $=id=>document.getElementById(id);
  const circle=(ctx,x,y,r,color)=>{
    ctx.fillStyle=color;ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);ctx.fill();
  };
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

  const snowman=window.Image&&new window.Image();
  if(snowman)snowman.src='assets/seasonal/christmas/painted/snowfight-snowman-v2.webp';

  // Four full poses plus a half-length puddle share the 5-second freeze.
  const poseMs=5000/4.5;
  const centers=[277,256,250,281,256];
  function drawFrozen(ctx,actor,t){
    if(!snowman?.complete||!snowman.naturalWidth)return false;
    const elapsed=5000-(actor.combat.frozenUntil-Date.now());
    const frame=Math.min(4,Math.floor(Math.max(0,elapsed)/poseMs));
    const right=actor.dir==='right';
    if(frame>0&&frame<4){
      ctx.save();
      if(frame===1){
        // Align the unscaled face with the enlarged hood opening.
        const x=right?2.8:-2.8;
        ctx.beginPath();
        ctx.ellipse(x,-28,9,8,0,0,Math.PI*2);
        ctx.clip();
        ctx.translate(actor.dir==='down'||actor.dir==='up'?x:0,-5);
      }
      const drawn=window.CampusAvatars?.draw(ctx,actor,t);
      ctx.restore();
      if(!drawn)return false;
    }
    ctx.save();
    if(right)ctx.scale(-1,1);
    ctx.imageSmoothingEnabled=true;
    ctx.imageSmoothingQuality='high';
    const size=frame===4 ? 54 : 65;
    const height=frame===2 ? 58 : frame===3 ? 54 : size;
    const y=frame===4 ? -41 : -height*409/512;
    ctx.drawImage(snowman,frame%3*512,Math.floor(frame/3)*512,512,512,
      -centers[frame]*size/512,y,size,height);
    ctx.restore();
    return frame!==4; // Draw the avatar over the puddle only.
  }

  // Composite the pose and outline together so the gold never shows through the avatar.
  let mask,protectedPose;
  function drawProtection(ctx,actor,t){
    const left=actor.combat.protectedUntil-Date.now();
    if(actor.combat.frozen||left<=0||!window.CampusAvatars)return false;
    const size=window.CampusAvatars.size+8,x=-size/2,y=8-size;
    if(!mask){
      const canvas=document.createElement('canvas');
      canvas.width=canvas.height=size*3;
      mask=canvas.getContext('2d');
      protectedPose=canvas.cloneNode().getContext('2d');
      for(const layer of [mask,protectedPose])layer.setTransform(3,0,0,3,-x*3,-y*3);
    }
    mask.clearRect(x,y,size,size);
    if(!window.CampusAvatars.draw(mask,actor,t))return false;
    protectedPose.clearRect(x,y,size,size);
    mask.globalCompositeOperation='source-in';
    for(const [radius,color] of [[1.3,'#ffb600'],[.7,'#fff6ad']]){
      mask.fillStyle=color;
      mask.fillRect(x,y,size,size);
      for(let i=0;i<8;i++){
        const angle=i*Math.PI/4;
        protectedPose.drawImage(mask.canvas,x+Math.cos(angle)*radius,y+Math.sin(angle)*radius,size,size);
      }
    }
    mask.globalCompositeOperation='source-over';
    window.CampusAvatars.draw(protectedPose,actor,t);
    ctx.save();
    if(!reducedMotion.matches)ctx.globalAlpha*=.7+.3*Math.cos(2*Math.PI*left/500);
    ctx.drawImage(protectedPose.canvas,x,y,size,size);
    ctx.restore();
    return true;
  }

  function headSnow(ctx,y){
    for(let i=-2;i<=2;i++)circle(ctx,i*4,y+Math.abs(i),3.3,'#f6ffff');
  }
  function actor(ctx,actor,t){
    const c=actor.combat;
    if(!c){
      if(t<actor._campusSnowUntil){
        ctx.save();
        headSnow(ctx,actor.guideNpc?-39:-34);
        ctx.restore();
      }
      return;
    }
    if(c.frozen&&snowman?.complete&&snowman.naturalWidth)return;
    ctx.save();
    if(c.frozen){
      ctx.lineJoin='round';ctx.strokeStyle='#ecffff';ctx.lineWidth=1.6;
      ctx.fillStyle='#6cceff99';ctx.beginPath();
      for(const [x,y] of [[-19,0],[-22,-32],[-11,-42],[14,-40],[22,-31],[18,0],[0,5]])ctx.lineTo(x,y);
      ctx.closePath();ctx.fill();ctx.stroke();
      ctx.beginPath();ctx.moveTo(-22,-32);ctx.lineTo(1,-28);ctx.lineTo(22,-31);
      ctx.moveTo(1,-28);ctx.lineTo(0,5);ctx.stroke();
      const cracks=[[[-10,-41],[-4,-32],[-10,-24]],[[19,-7],[8,-11],[13,-17],[1,-20]],[[-19,-10],[-6,-17],[-4,-9],[2,-6]]];
      cracks.forEach((path,i)=>{
        if(c.frozenUntil-Date.now()>4000-i*1450)return;
        ctx.beginPath();for(const [x,y] of path)ctx.lineTo(x,y);ctx.stroke();
      });
    }else if(c.damage){
      if(Date.now()-c.lastHit<3000)headSnow(ctx,-34);
      if(c.warming&&!reducedMotion.matches){
        for(let i=0;i<3;i++){
          const p=(t/950+i/3)%1;ctx.globalAlpha=1-p;
          circle(ctx,Math.sin(6*p+i)*5+10*(i-1),-27-p*20,3+p*3,'#fff8dd');
        }
        ctx.globalAlpha=1;
      }
      ctx.font='900 13px system-ui';ctx.textAlign='center';ctx.lineWidth=2.5;ctx.strokeStyle='#273449';
      ctx.strokeText(c.damage,0,-60);ctx.fillStyle=c.damage>=7?'#ff5659':'white';ctx.fillText(c.damage,0,-60);
    }
    ctx.restore();
  }

  function create({presence,player,notify,blocked,send,focus}){
    const hud=$('snowHud'),packButton=$('snowPack'),buttons=[...document.querySelectorAll('[data-throw]')];
    const held=new Set(),shots=new Map(),bursts=[];
    let zone='outside',counts=null,packing=false,starting=false;
    function stock(value){
      hud.hidden=!value||zone==='outside';
      if(!value){counts=null;stop();return;}
      if(!counts||counts.small!==value.small||counts.big!==value.big){
        window.CampusStock?.snow(value);
        window.dispatchEvent(new CustomEvent('campus:snow-stock',{detail:value}));
      }
      counts=value;
      buttons[1].title=zone==='outside'?'큰 눈덩이는 눈싸움장에서만 던질 수 있습니다.':'큰 눈덩이 '+value.big+' / 25';
      buttons[0].title='작은 눈덩이 '+value.small+' / 1,000';
    }
    function sync(state){
      zone=state.arena?.zone||'outside';
      const combat=state.main.combat||{};
      stock(state.snow?.inventory);
      hud.hidden=hud.hidden||!!state.interior;
      const damage=combat.damage||0;
      const status=combat.unavailable?'연결 확인 중':combat.frozen?'결빙 중':combat.protectedUntil?'보호 중':
        zone==='warm'?'몸 녹이는 방':zone==='packing'?'눈 뭉치는 방':'눈싸움장';
      const label=combat.frozen?status:status+'  ·  피해 '+damage+' / 10';
      if($('snowStatus').textContent!==label)$('snowStatus').textContent=label;
      $('snowMeter').style.setProperty('--damage',damage*10+'%');
      hud.classList.toggle('frozen',!!combat.frozen);
      packButton.hidden=!state.snow?.nearPile;
      packButton.disabled=!!(combat.frozen||combat.unavailable);
      if(packing!==!!state.snow?.packing){
        packing=!!state.snow?.packing;
        packButton.classList.toggle('packing',packing);
        packButton.querySelector('span').textContent=packing?'눈 뭉치는 중 · 취소':'눈 뭉치기';
      }
      for(const b of buttons)b.disabled=!!(combat.frozen||combat.unavailable||zone==='warm'||(zone==='outside'&&b.dataset.throw==='f'));
    }
    function press(k){
      if(blocked()||held.has(k)||!presence.connected)return;
      if(zone==='warm')return notify('몸 녹이는 방에서는 던질 수 없어요.');
      if(zone==='outside'&&k==='f')return notify('큰 눈덩이는 눈싸움장에서만 던질 수 있습니다.');
      if(!counts)return notify('눈덩이 재고를 확인할 수 없어요.');
      held.add(k);send(held);
    }
    function release(k){if(held.delete(k))send(held);}
    function stop(){if(held.size){held.clear();send(held);}}
    async function pack(cancel=false){
      if(blocked()||!presence.connected||packButton.disabled||packButton.hidden||hud.hidden)return;
      if(!cancel&&(packing||starting))return;
      try{
        if(cancel)await presence.command('snow_pack_cancel');
        else{
          starting=true;
          const actionId=Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('');
          await presence.command('snow_pack_start',{actionId});
        }
      }catch(error){notify(error.message);}
      finally{if(!cancel)starting=false;focus();}
    }
    packButton.onclick=()=>pack(packing);
    for(const b of buttons){
      const k=b.dataset.throw;
      b.onpointerdown=e=>{if(e.button===0){e.preventDefault();b.setPointerCapture(e.pointerId);press(k);}};
      b.onlostpointercapture=b.onpointercancel=b.onpointerup=()=>release(k);
      b.onclick=e=>{if(e.detail===0){press(k);release(k);}focus();};
    }
    const guide=window.CampusWorlds?.campus?.npcs?.find(n=>n.guideNpc);
    const actorFor=id=>id==='campus-guide-kkuwang'?guide:id===presence.selfId?player:presence.peers.get(id);
    function burst(event,t){
      const target=actorFor(event.targetId);
      bursts.push({...event,start:t,lift:window.CampusJump.height(target,t)});
    }
    function receive(event){
      if(event.inventory){
        stock(event.inventory);
        if(event.type==='snow_pack_done'&&event.changed)notify('작은 눈덩이를 만들었어요.');
        return;
      }
      if(window.CampusFreeze?.blocking||event.reason==='paused'
          ||(event.freezeRevision!=null&&window.CampusFreeze&&event.freezeRevision!==window.CampusFreeze.revision))return;
      const now=performance.now();
      if(event.type==='snow_fire'){
        // Snapshot the rendered hand once. The server still owns the ground path.
        const from=actorFor(event.actorId);
        const lift=window.CampusJump.height(from,now);
        shots.set(event.id,{...event,start:now,crossed:new Set(),lift,
          offsetX:(from?.x??event.x)-event.x,offsetY:(from?.y??event.y)-event.y});
      }else if(event.type==='snow_end'){
        if(event.floor!==player.floor)return;
        const shot=shots.get(event.id);
        if(shot){
          shot.end=event;
          shot.distance=Math.hypot(event.x-shot.x,event.y-shot.y);
        }else burst(event,now);
        const target=actorFor(event.targetId);
        if(event.reason==='hit'&&(event.arena??shot?.arena)===false
            &&target&&!target.combat&&(target===guide||target.floor===event.floor)){
          target._campusSnowUntil=now+3000;
        }
        if(event.reason==='guard'&&target)target._campusGuardPulse={started:now};
      }
    }
    function draw(ctx,t,project,zoom,floor){
      if(!shots.size&&!bursts.length)return;
      ctx.save();
      const visible=[];
      for(const [id,s] of shots){
        const d=Math.max(0,(t-s.start)/1000*s.speed);
        if(s.floor!==floor||d>4000||d>(s.range||Infinity)+100){shots.delete(id);continue;}
        if(s.end&&d>=s.distance){
          burst(s.end,t);shots.delete(id);continue;
        }
        const distance=Math.min(d,s.range||Infinity);
        const x=s.x+s.dx*distance,y=s.y+s.dy*distance;
        const progress=Math.min(1,d/Math.min(s.distance??Infinity,s.speed*.4));
        const blend=progress*progress*(3-2*progress);
        const lift=s.lift*(1-blend)+window.CampusJump.height(actorFor(s.end?.targetId),t)*blend;
        const p=project(x+s.offsetX*(1-blend),y+s.offsetY*(1-blend)),r=(s.big?13:5)*zoom;
        // Cosmetic only. Intersections never change either shot's path.
        for(const other of visible){
          if(s.crossed.has(other.s.id))continue;
          // Closest approach during this frame, including fast head-on passes.
          const ax=s.prevX??s.x,ay=s.prevY??s.y,bx=other.s.prevX??other.s.x,by=other.s.prevY??other.s.y;
          const vx=x-ax-other.x+bx,vy=y-ay-other.y+by;
          const u=Math.max(0,Math.min(1,((bx-ax)*vx+(by-ay)*vy)/(vx*vx+vy*vy||1)));
          if(Math.hypot(ax-bx+vx*u,ay-by+vy*u)>s.radius+other.s.radius)continue;
          s.crossed.add(other.s.id);bursts.push({x:ax+(x-ax)*u,y:ay+(y-ay)*u,floor,start:t,lift});
        }
        visible.push({s,x,y});
        ctx.save();ctx.translate(p.x,p.y);
        ctx.fillStyle='#21475b45';ctx.beginPath();ctx.ellipse(0,0,r,r*.36,0,0,Math.PI*2);ctx.fill();
        ctx.translate(0,-(15+lift)*zoom);
        if(s.big&&!reducedMotion.matches)ctx.rotate(Math.sign(s.dx||s.dy)*d/13);
        circle(ctx,0,0,r+1,'#528faf');circle(ctx,0,0,r,'#aecfe6');circle(ctx,-r*.12,-r*.16,r*.84,'#fff');
        circle(ctx,r*.32,r*.22,r*.13,'#d4efff');ctx.restore();
      }
      for(const {s,x,y} of visible){s.prevX=x;s.prevY=y;}
      for(let i=bursts.length-1;i>=0;i--){
        const b=bursts[i],age=(t-b.start)/380;
        if(age>=1||b.floor!==floor){bursts.splice(i,1);continue;}
        const p=project(b.x,b.y);ctx.globalAlpha=1-Math.max(0,age);
        for(let j=0;j<12;j++){
          const a=j*2.4,r=(reducedMotion.matches?6:age*(14+j*1.8))*zoom;
          circle(ctx,p.x+Math.cos(a)*r,p.y-(15+b.lift)*zoom+Math.sin(a)*r+age*age*16,zoom*(1+j%3),j%2?'#fff':'#b6e5ff');
        }
      }
      ctx.restore();
    }
    function pause(){
      stop();shots.clear();bursts.length=0;
      for(const actor of [player,guide,...(presence.peers?.values()||[])])delete actor?._campusSnowUntil;
    }
    function reset(){pause();stock(null);}
    return {press,release,stop,held,receive,sync,draw,pause,reset,pack,
      get hasStock(){return !!counts;},
      get nearPile(){return !hud.hidden&&!packButton.hidden;},get packing(){return packing||starting;}};
  }
  function setGuides(guides){
    const panel=$('songheeGuides');
    panel.hidden=true;
    if(!guides)return;
    for(const node of panel.querySelectorAll('[data-guide]')){
      const text=guides[node.dataset.guide];
      if(typeof text!=='string'||!text.trim())throw new Error('안내를 불러오지 못했어요. 다시 말을 걸어 주세요.');
      node.textContent=text.replace('기프트샵','기프트 마켓').replace('동안 얼어요.','동안 결빙돼요.');
    }
    for(const card of panel.querySelectorAll('details'))card.open=false;
    panel.hidden=false;
  }
  window.CampusSnow={create,actor,guard,setGuides,drawFrozen,drawProtection};
})();

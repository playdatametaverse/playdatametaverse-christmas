(() => {
  'use strict';
  const reducedMotion=window.matchMedia('(prefers-reduced-motion: reduce)');
  const $=id=>document.getElementById(id);
  const circle=(ctx,x,y,r,color)=>{
    ctx.fillStyle=color;ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);ctx.fill();
  };
  // Keep both canes in screen space. Facing only affects the server's block check.
  const TAU=Math.PI*2,red='#ed1335',white='#fff';
  let guardArt;
  function guardPaths(){
    return guardArt??={
      cane:new Path2D('M19.55 -8.68 C21.8 -12.1 25.2 -20.6 24.3 -24.6 C23.8 -28.1 20.23 -28.3 20.23 -25.7 A2.33 2.33 0 0 1 15.57 -25.7 C15.57 -34.7 27.46 -35.3 28.9 -25.4 C30 -19.4 26.3 -10.3 23.45 -6.12 A2.33 2.33 0 0 1 19.55 -8.68Z'),
      stripes:new Path2D('M14 -25 Q18 -26 21 -28 L21 -24 L15 -21Z M16 -33 L20 -26 L23 -26 L22 -34Z M27 -33 Q26 -29 22 -27 L24 -24 Q28 -26 31 -28Z M22 -22 Q26 -21 31 -24 L31 -20 Q27 -17 22 -18.5Z M20 -15.5 Q25 -14 30 -17 L29 -13 Q24 -10 19 -12Z M17 -9 Q22 -7.5 27 -10 L25 -4 L17 -4Z'),
      shine:new Path2D('M20.55 -8.4 C23 -12 26.8 -21 25.35 -25.5 Q24.6 -28 22.5 -28.4'),
      leaf:new Path2D('M0 0 Q1 -1.3 1.2 -4.2 Q3 -3.2 5 -5 Q5 -3.4 7.8 -3.3 Q6 -2 6.5 -.2 Q4.4 -.8 3.9 .9 Q2 -.2 0 0Z'),
      bell:new Path2D('M-4.8 6.6 C-2.6 4.9 -4.5 .5 0 .5 C4.5 .5 2.6 4.9 4.8 6.6 Q5.6 8.1 0 8.1 Q-5.6 8.1 -4.8 6.6Z'),
      drift:new Path2D('M-10 1 Q-10 -2 -6.8 -2 Q-5.8 -5.5 -2.4 -4.4 Q.8 -8.1 4 -3.3 Q7 -3.9 7.5 -1 Q10.6 -1 10.4 1.2 Q8 3.7 0 2.7 Q-7 3.4 -10 1Z'),
      snowCap:new Path2D('M-9 0 Q-9 -1.8 -6 -1.54 Q-5.8 -5 -2 -3.9 Q.6 -7.6 3.7 -2.9 Q6.7 -3.6 7 -.6 Q5.4 -1.1 3.6 .3 Q1.2 -.8 .5 .6 Q-5 -.9 -9 0Z'),
      star:new Path2D('M0 -1 L.2 -.2 L.8 0 L.2 .2 L0 1 L-.2 .2 L-.8 0 L-.2 -.2Z')
    };
  }
  function sparkle(ctx,x,y,r){
    ctx.save();ctx.translate(x,y);ctx.scale(r,r);
    ctx.fillStyle=white;ctx.fill(guardPaths().star);ctx.restore();
  }
  function holidayCane(ctx,swing,phase){
    const art=guardPaths();
    ctx.save();
    ctx.strokeStyle='#76263c';ctx.lineWidth=1.54;ctx.stroke(art.cane);
    ctx.fillStyle=white;ctx.fill(art.cane);ctx.clip(art.cane);
    ctx.fillStyle=red;ctx.fill(art.stripes);
    ctx.strokeStyle='#ffffff69';ctx.lineWidth=.63;ctx.stroke(art.shine);
    ctx.restore();
    sparkle(ctx,20,-30,1.8+.38*Math.sin(phase*3));

    ctx.translate(23.6,-16.9);
    for(const side of [-1,1]){
      ctx.save();ctx.scale(side,1);
      ctx.fillStyle=side>0?'#0d9a58':'#14b86c';ctx.fill(art.leaf);
      ctx.strokeStyle='#084b39';ctx.lineWidth=.8;ctx.stroke(art.leaf);
      ctx.strokeStyle='#a5ee80';ctx.lineWidth=.58;
      ctx.beginPath();ctx.moveTo(1,-.25);ctx.lineTo(5.2,-2.45);ctx.stroke();
      ctx.restore();
    }
    // The bell swings from the sprig only on a confirmed block.
    ctx.save();ctx.rotate(.16+swing);
    circle(ctx,0,8,1.65,'#71361f');circle(ctx,0,8,1.04,'#ffbf27');
    ctx.fillStyle='#ffb20d';ctx.fill(art.bell);
    ctx.lineWidth=1.03;ctx.strokeStyle='#77351a';ctx.stroke(art.bell);
    ctx.strokeStyle='#fff599';ctx.lineWidth=1.35;
    ctx.beginPath();ctx.moveTo(-3.85,6.6);ctx.quadraticCurveTo(0,5.95,3.85,6.6);ctx.stroke();
    ctx.beginPath();ctx.moveTo(-1.7,4.5);ctx.quadraticCurveTo(-1.6,2.6,-.62,2.4);ctx.stroke();
    ctx.restore();
    for(const x of [-1.15,1.15]){
      circle(ctx,x,0,1.62,'#761633');circle(ctx,x,0,1.09,red);circle(ctx,x-.32,-.4,.37,white);
    }
  }
  function snowDrift(ctx,phase,k,shade){
    const art=guardPaths();
    // Anchor the snow to the floor while the candy cane bobs above it.
    ctx.save();ctx.translate(21.4,0);
    ctx.fillStyle='#516e894d';ctx.beginPath();ctx.ellipse(0,2.3,10.5,1.92,0,0,TAU);ctx.fill();
    ctx.fillStyle=shade;ctx.fill(art.drift);
    ctx.strokeStyle='#548ca9';ctx.lineWidth=.7;ctx.stroke(art.drift);
    ctx.fillStyle=white;ctx.fill(art.snowCap);
    circle(ctx,-11.3,.6,.98,white);ctx.strokeStyle='#77acbf';ctx.lineWidth=.4;ctx.stroke();
    circle(ctx,8.5,-3.5,.88,white);
    sparkle(ctx,-5,-4,1.55+.55*Math.sin(phase*3));
    const alpha=ctx.globalAlpha;
    for(let j=0;j<3;j++){
      const a=(phase*.75+j/3)%1;
      ctx.globalAlpha=alpha*Math.sin(a*Math.PI);
      circle(ctx,(j-1)*6+Math.sin(a*5),-3-a*4,.85,white);
    }
    ctx.globalAlpha=alpha;
    if(k>0)for(let j=0;j<5;j++){
      circle(ctx,(j-2)*(6-3*k),-2-(1-k)*((j%2)*4+4),1.35*k,white);
    }
    ctx.restore();
  }
  function guardBurst(ctx,pulse,moving){
    const p=1-pulse,spread=moving?p:0;
    ctx.globalAlpha*=pulse;
    ctx.strokeStyle='#ffacb1';ctx.lineWidth=1.05;
    ctx.beginPath();ctx.ellipse(0,-18,28+spread*13,20+spread*9,0,-1.1,1.1);ctx.stroke();
    sparkle(ctx,24,-18,9*pulse);
    if(!moving)return;
    for(let i=0;i<9;i++){
      const angle=-1.97+i*.51,r=2+Math.sqrt(p)*(12+7*Math.sin(i*7)**2);
      const x=24+Math.cos(angle)*r,y=-18+Math.sin(angle)*r*1.45+10*p*p;
      if(i%4===1){sparkle(ctx,x,y,2.75);continue;}
      ctx.save();ctx.translate(x,y);ctx.rotate(i+p*(i%2?3:-3));
      circle(ctx,0,0,1.65,i%2?red:white);
      ctx.strokeStyle=i%2?white:red;ctx.lineWidth=.9;
      ctx.beginPath();ctx.moveTo(-1.2,-.9);ctx.lineTo(1.2,.9);ctx.stroke();ctx.restore();
    }
  }
  function guard(ctx,actor,t){
    if(!actor.guarding&&!actor._campusGuardPulse)return;
    const pulse=actor._campusGuardPulse?Math.max(0,Math.min(1,1-(t-actor._campusGuardPulse.started)/420)):0;
    if(actor._campusGuardPulse&&!pulse)delete actor._campusGuardPulse;
    if(!actor.guarding&&!pulse)return;
    const moving=!reducedMotion.matches,phase=moving?t/1000:0,k=moving?pulse*pulse:0;
    const swing=moving ? .65*pulse*Math.sin((1-pulse)*TAU*1.5) : 0;
    ctx.save();ctx.lineJoin='round';ctx.lineCap='round';
    const shade=ctx.createLinearGradient(0,-3,0,3);
    shade.addColorStop(0,white);shade.addColorStop(.5,'#f2ffff');shade.addColorStop(1,'#aadff4');
    for(const side of [-1,1]){
      ctx.save();ctx.scale(side,1);
      ctx.save();ctx.translate(2*k,Math.sin(phase*1.95)*.55);
      holidayCane(ctx,swing,phase);ctx.restore();
      snowDrift(ctx,phase,k,shade);
      if(pulse)guardBurst(ctx,pulse,moving);
      ctx.restore();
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

  // Shared by all players. Only the frame index changes during play.
  const streakArt=new Map();
  function makeStreakArt(tier){
    const strip=document.createElement('canvas');
    strip.width=8*96;strip.height=120;
    const g=strip.getContext('2d');
    for(let frame=0;frame<8;frame++){
      g.setTransform(2,0,0,2,frame*96+48,104);
      const phase=frame/8;
      if(tier===10){
        g.save();g.scale(1,.3);g.rotate(phase*TAU/4);
        g.strokeStyle='#ffdc64';g.lineWidth=1.6;
        g.beginPath();g.arc(0,0,16,0,TAU);g.stroke();
        g.fillStyle='#fff5ad';
        for(let i=0;i<4;i++){
          g.rotate(TAU/4);g.fillRect(13,-2,6,4);
        }
        g.restore();
        g.translate(0,-46+Math.sin(phase*TAU)*.8);
        const crown=['100010001','110111011','111121111','011111110','033333330','011111110'];
        for(let y=0;y<crown.length;y++)for(let x=0;x<9;x++){
          const pixel=crown[y][x];
          if(pixel==='0')continue;
          g.fillStyle=['','#ffda46','#ef4942','#b96413'][pixel];
          g.fillRect(x*1.5-6.75,y*1.5,1.5,1.5);
        }
      }else{
        for(let i=0;i<4;i++){
          const f=(phase+i*.25)%1,side=i%2?1:-1;
          const x=side*(11+3*Math.sin(f*Math.PI+i)),y=-4-28*f;
          g.globalAlpha=Math.sin(f*Math.PI);
          if(tier===3){
            g.fillStyle='#bffaff';g.fillRect(x-2.5,y-.6,5,1.2);g.fillRect(x-.6,y-2.5,1.2,5);
          }else{
            g.fillStyle='#ff5723';g.fillRect(x-2,y,4,4);g.fillRect(x-1,y-2,2,7);
            g.fillStyle='#ffe389';g.fillRect(x-1,y+1,2,3);
          }
        }
      }
    }
    return strip;
  }

  function streakEffect(ctx,actor,t){
    const count=actor.combat?.streak;
    if(!(count>=3)||actor.combat.frozen)return;
    const tier=count>=10?10:count>=5?5:3;
    if(!streakArt.has(tier))streakArt.set(tier,makeStreakArt(tier));
    const frame=reducedMotion.matches?0:Math.floor(t/(tier===5?80:130))%8;
    const trail=tier===5&&actor.moving&&!reducedMotion.matches;
    const dx=trail?(actor.dir==='left'?4:actor.dir==='right'?-4:0):0;
    const dy=trail?(actor.dir==='up'?3:actor.dir==='down'?-3:0):0;
    ctx.drawImage(streakArt.get(tier),frame*96,0,96,120,dx-24,dy-52,48,60);
    return tier===10?'#ffc226':tier===5?'#ff5723':'#62eaff';
  }

  function create({presence,player,notify,blocked,send,focus}){
    const hud=$('snowHud'),packButton=$('snowPack'),buttons=[...document.querySelectorAll('[data-throw]')];
    const board=$('snowRank');
    let rank=null;
    function updateBoard(snapshot,score){
      if(!board)return;
      if(zone==='outside'){
        rank=null;board.hidden=true;
        return;
      }
      if(snapshot){
        if(board.hidden)board.open=!window.matchMedia('(max-width: 900px), (pointer: coarse)').matches;
        rank=snapshot.rank;
        const list=$('snowLeaders');
        list.replaceChildren();
        for(const [place,name,kills] of snapshot.top){
          const row=document.createElement('li');
          for(const value of [place+'위',name,kills+'킬']){
            const item=document.createElement('span');
            item.textContent=value;row.append(item);
          }
          list.append(row);
        }
        board.hidden=false;
      }
      if(!board.hidden){
        const mine=$('snowMine'),label=(score&&rank?rank+'위 · ':'')+score+'킬';
        if(mine.textContent!==label)mine.textContent=label;
      }
    }
    const held=new Set(),shots=new Map(),bursts=[];
    let zone='outside',counts=null,packing=false,starting=false;
    function stock(value){
      hud.hidden=!value||zone==='outside';
      if(!value){counts=null;stop();return;}
      if(!counts||counts.small!==value.small||counts.big!==value.big||counts.unlimited!==value.unlimited){
        window.CampusStock?.snow(value);
        window.dispatchEvent(new CustomEvent('campus:snow-stock',{detail:value}));
      }
      counts=value;
      buttons[1].title=zone==='outside'?'큰 눈덩이는 눈싸움장에서만 던질 수 있습니다.':value.unlimited?'큰 눈덩이 무제한':'큰 눈덩이 '+value.big+' / 100';
      buttons[0].title=value.unlimited?'작은 눈덩이 무제한':'작은 눈덩이 '+value.small+' / 1,000';
    }
    function sync(state){
      zone=state.arena?.zone||'outside';
      const combat=state.main.combat||{};
      stock(state.snow?.inventory);
      hud.hidden=hud.hidden||!!state.interior;
      updateBoard(state.snowRank,combat.streak||0);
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
        const p=project(x+s.offsetX*(1-blend),y+s.offsetY*(1-blend));
        const radius=s.big?19.5:10,r=radius*zoom;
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
        ctx.translate(0,-(Math.max(15,radius+2)+lift)*zoom);
        if(s.big&&!reducedMotion.matches)ctx.rotate(Math.sign(s.dx||s.dy)*d/radius);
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
    function reset(){pause();zone='outside';updateBoard();stock(null);}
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
  window.CampusSnow={create,actor,streakEffect,guard,setGuides,drawFrozen,drawProtection};
})();

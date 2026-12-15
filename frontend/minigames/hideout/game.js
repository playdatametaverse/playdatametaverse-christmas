(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const canvas = $('map'), ctx = canvas.getContext('2d');
  const scope=$('scope');
  const lensCtx=$('scope-image').getContext('2d');
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
  const size = 40, cols = 23, rows = 18, seconds = 90;
  const movementSpeed = 75;
  const avatars = window.CampusAvatars;
  const props = [
    [4,2,'stall-painted-v1.webp',170,1,0], [10,2,'workbench-painted-v1.webp',162,1,0],
    [16,2,'cafe-painted-v1.webp',176,1,0], [20,3,'gifts-1.svg',75,0,0],
    [11,8,'hero-1.svg',199,1,1], [8,8,'gifts-1.svg',68,0,0],
    [14,9,'gifts-1.svg',65,0,0], [4,10,'snowman-1.svg',75,0,0],
    [5,14,'reindeer-painted-v1.webp',158,1,0], [16,13,'flowerbox-1.svg',96,1,0],
    [19,12,'snowman-1.svg',74,0,0], [21,11,'gifts-1.svg',69,0,0],
    ...[[1,3],[1,9],[1,15],[6,5],[16,5],[21,6],[21,15],[10,15],[16,16]].map(([x,y]) => [x,y,'lantern-1.svg',50,0,0]),
  ].map(([x,y,file,width,rx,ry]) => {
    const image = new Image();
    image.src = 'assets/winter/' + file;
    return { cx:x, cy:y, x:(x+.5)*size, y:(y+.5)*size, width, rx, ry, image };
  });
  const blocked = (x,y) => x<0 || y<0 || x>=cols || y>=rows ||
    props.some(p => Math.abs(x-p.cx)<=p.rx && Math.abs(y-p.cy)<=p.ry);
  const tile = actor => [Math.floor(actor.x/size), Math.floor(actor.y/size)];
  const project = (x,y) => [145+x*1.25, 120+y*.72];
  const distance = (a,b) => Math.hypot(a.x-b.x,a.y-b.y);
  const sleigh=new Image();
  sleigh.src='assets/winter/sleigh-1.svg';
  const muzzle={x:720,y:725};
  const barrelLength=67;
  const aimAngle=point=>point ? Math.atan2(point.y-muzzle.y,point.x-muzzle.x) : -Math.PI/2;
  const colors=['#ff657e','#8ef3c5','#fff0a8','#a7d4ff'];
  const shuffle = values => {
    for (let i=values.length-1; i>0; i--) {
      const j = Math.floor(Math.random()*(i+1));
      [values[i],values[j]] = [values[j],values[i]];
    }
    return values;
  };
  const destinations = [[2,5],[4,6],[8,5],[13,5],[18,5],[20,8],[3,11],[7,11],[10,12],[14,12],[18,10],[18,15],[13,16],[7,16],[3,16],[9,9],[15,7],[2,8],[21,13]];
  const keys = new Set(), heldDirections=new Set();
  const headStartMs=3000;
  let huntStartsAt=0;
  const lan=window.HideoutLan;
  const remoteKeys=new Map();
  let room=null, snapshotAt=0, remoteAim=null, aimSentAt=0, synchronized=false, publicOrder=[];
  const positionFrames=[];
  let matchClockOffset=Infinity, lastLocalInputAt=-Infinity;
  const seats=[
    {name:'루돌프',avatar:'male-2',role:'seek'},
    {name:'눈송이',avatar:'male-1',role:'hide'},
    {name:'별사탕',avatar:'female-1',role:'hide'},
    {name:'겨울양말',avatar:'female-2',role:'hide'},
    {name:'솔방울',avatar:'male-2',role:'hide'},
  ];
  let selectedSeat=0, ready=false;
  let role = 'seek', phase, seeker, player, crowd, found, strikes, startedAt, deadline, noticeUntil, nextScan;
  let aim, shot, bursts, piles, botFocus, botFocusUntil, nextShot, outcome;
  const directions = {ArrowUp:[0,-1],KeyW:[0,-1],ArrowDown:[0,1],KeyS:[0,1],ArrowLeft:[-1,0],KeyA:[-1,0],ArrowRight:[1,0],KeyD:[1,0]};

  function makeActor(x,y,avatar,hiddenGuest=false) {
    return {x:(x+.5)*size,y:(y+.5)*size,avatar,hiddenGuest,dir:'down',moving:false,walkTime:0,path:[],pause:0,tagged:false,exposure:0};
  }

  function reset() {
    phase='ready';
    huntStartsAt=0;$('seeker-countdown').hidden=true;$('headstart-hint').hidden=true;
    $('my-score').textContent='0점';$('round-scores').replaceChildren();
    found=0;
    strikes=3;
    startedAt=deadline=0;
    nextScan=0;
    noticeUntil=0;
    $('toast').textContent='';
    keys.clear();
    remoteKeys.clear();
    remoteAim=null;
    synchronized=false;
    snapshotAt=0;
    positionFrames.length=0;
    matchClockOffset=Infinity;
    lastLocalInputAt=-Infinity;
    aim=shot=outcome=null;
    scope.hidden=true;
    botFocus={x:720,y:410};
    botFocusUntil=nextShot=0;
    bursts=[];
    piles=[];
    seeker=makeActor(11,21,seats[0].avatar);
    seeker.dir='up';
    const disguise = shuffle(destinations.slice()).slice(0,4);
    const disguises = seats.slice(1).map(seat=>seat.avatar);
    crowd=disguise.map(([x,y],i) => makeActor(x,y,disguises[i],true));
    const residents = shuffle(destinations.filter(p => !disguise.includes(p)));
    crowd.push(...residents.slice(0,14).map(([x,y],i) => makeActor(x,y,disguises[i%4])));
    publicOrder=shuffle(crowd.map((_,index)=>index));
    player=role==='seek' ? seeker : crowd[selectedSeat-1];
    updateHud(seconds);
  }

  function showOverlay(title,copy) {
    $('round-title').textContent=title;
    $('round-copy').textContent=copy;
    $('overlay').hidden=false;
  }

  function start(graceMs=headStartMs) {
    if (!ready || !$('game-board').hidden) return;
    reset();
    startedAt=performance.now();
    huntStartsAt=startedAt+Math.max(0,Math.min(headStartMs,graceMs));
    deadline=huntStartsAt+seconds*1000;
    nextScan=startedAt+5000;
    phase='playing';
    if(role==='hide'){for(const key of heldDirections)keys.add(key);sendKeys();}
    updateHeadStart(startedAt);
    $('lobby').hidden=true;
    $('game-board').hidden=false;
    $('overlay').hidden=true;
    $('map').focus({preventScroll:true});
  }

  function finish(seekerWon,reason) {
    phase='ended';
    $('seeker-countdown').hidden=true;$('headstart-hint').hidden=true;
    scope.hidden=true;
    const won=role==='seek' ? seekerWon : !seekerWon;
    showOverlay('라운드 완료',reason+' · 숨은 손님 '+found+'/4명 발견');
    $('lobby-return').focus({preventScroll:true});
  }

  const preparing=t=>phase==='playing' && t<huntStartsAt;
  function updateHeadStart(t){
    const remaining=Math.max(0,Math.ceil((huntStartsAt-t)/1000));
    const active=preparing(t),cover=$('seeker-countdown'),hint=$('headstart-hint');
    cover.hidden=!(active&&role==='seek');hint.hidden=!(active&&role==='hide');
    if(!active)return;
    if(role==='seek'){
      scope.hidden=true;
      const digit=$('countdown-digit'),value=String(remaining);
      if(digit.dataset.value!==value){digit.dataset.value=value;digit.textContent=value;
        if(!reducedMotion.matches){for(const animation of digit.getAnimations())animation.cancel();digit.animate([{transform:'scale(1.45)',opacity:0},{transform:'scale(1)',opacity:1,offset:.3},{transform:'scale(.92)',opacity:1}],{duration:850,easing:'cubic-bezier(.16,1,.3,1)',fill:'none'});}}
    }else{const text='먼저 숨어요! '+remaining+'초 · 지금 이동할 수 있어요';if(hint.textContent!==text)hint.textContent=text;}
  }
  function drawFrame(t){
    if(role==='seek'&&preparing(t)){ctx.fillStyle='#081624';ctx.fillRect(0,0,canvas.width,canvas.height);return;}
    render(t);
  }
  function updateHud(left) {
    left=Math.max(0,Math.min(seconds,left));
    const values = [String(Math.floor(left/60)).padStart(2,'0')+':'+String(left%60).padStart(2,'0'),found+' / 4',String(strikes)];
    ['time','found','strikes'].forEach((id,index) => {
      if ($(id).textContent!==values[index]) $(id).textContent=values[index];
    });
  }

  function notify(message, t) {
    $('toast').textContent=message;
    noticeUntil=t+2550;
  }

  function inspect(actor,t) {
    if (phase!=='playing' || preparing(t) || !actor || actor.tagged) return;
    actor.tagged=true;
    actor.moving=false;
    piles.push({x:actor.x,y:actor.y,dark:!actor.hiddenGuest});
    if (actor.hiddenGuest) {
      const [x,y]=project(actor.x,actor.y);
      bursts.push({x,y:y-24,at:t,particles:Array.from({length:35},(_,i)=>{
        const angle=i/35*Math.PI*2, speed=55+Math.random()*155;
        return {dx:Math.cos(angle)*speed,dy:Math.sin(angle)*speed,color:colors[i%colors.length]};
      })});
      found++;
      notify(actor===player && role==='hide' ? '들켰어요. 남은 팀원을 관전합니다.' : '숨은 손님을 찾았어요!',t);
      if (found===4) outcome={at:t+850,won:true,message:'숨은 손님 네 명을 모두 찾았어요'};
    } else {
      strikes--;
      notify('광장 주민이었어요!',t);
      if (strikes===0) outcome={at:t+450,won:false,message:'술래가 확인 기회를 모두 썼어요'};
    }
    updateHud(Math.max(0,Math.ceil((deadline-t)/1000)));
  }

  function route(actor,target) {
    const [x,y]=tile(actor), origin=y*cols+x, goal=target[1]*cols+target[0];
    const previous=new Map([[origin,null]]), queue=[origin];
    for (let i=0; i<queue.length && !previous.has(goal); i++) {
      const id=queue[i], cx=id%cols, cy=Math.floor(id/cols);
      for (const [dx,dy] of [[1,0],[-1,0],[0,1],[0,-1]]) {
        const nx=cx+dx, ny=cy+dy, next=ny*cols+nx;
        if (blocked(nx,ny) || previous.has(next)) continue;
        previous.set(next,id);
        queue.push(next);
      }
    }
    if (!previous.has(goal)) return [];
    const path=[];
    for (let id=goal; id!==origin; id=previous.get(id)) {
      path.push({x:(id%cols+.5)*size,y:(Math.floor(id/cols)+.5)*size});
    }
    return path.reverse();
  }

  function move(actor,dx,dy,facing=null) {
    const x=actor.x, y=actor.y;
    if (!blocked(Math.floor((x+dx)/size),Math.floor(y/size))) actor.x+=dx;
    if (!blocked(Math.floor(actor.x/size),Math.floor((y+dy)/size))) actor.y+=dy;
    actor.moving=actor.x!==x || actor.y!==y;
    if (actor.moving) {
      actor.dir=facing ?? (Math.abs(dx)>Math.abs(dy) ? (dx>0?'right':'left') : (dy>0?'down':'up'));
    }
  }

  function walkBot(actor,dt,t) {
    if (actor.tagged) return;
    actor.moving=false;
    if (t<actor.pause) return;
    if (!actor.path.length) {
      actor.path=route(actor,destinations[Math.floor(Math.random()*destinations.length)]);
      if (!actor.path.length) { actor.pause=t+450; return; }
    }
    const point=actor.path[0], remaining=distance(actor,point);
    const step=Math.min(remaining,dt*movementSpeed);
    if (remaining>.01) move(actor,(point.x-actor.x)*step/remaining,(point.y-actor.y)*step/remaining);
    if (remaining<=step+.01) {
      actor.path.shift();
      const change=actor.hiddenGuest && Math.random()<.13;
      if (change) actor.path=[];
      if (!actor.path.length) actor.pause=t+(change?110:900+Math.random()*1850);
    }
  }

  function update(dt,t) {
    if (phase!=='playing') return;
    if (shot && t-shot.at>=shot.flightMs) {
      inspect(shot.actor,t);
      if (!shot.actor) notify('장식탄이 빗나갔어요.',t);
      shot=null;
    }
    if (outcome) {
      if (t>=outcome.at) finish(outcome.won,outcome.message);
      return;
    }
    if (noticeUntil && t>=noticeUntil) { $('toast').textContent=''; noticeUntil=0; }
    const left=Math.max(0,Math.min(seconds,Math.ceil((deadline-t)/1000)));
    updateHud(left);
    if (!left) { finish(false,'숨는 팀이 제한 시간까지 버텼어요'); return; }
    for (let i=0;i<crowd.length;i++) {
      const actor=crowd[i];
      const controls=i===selectedSeat-1 ? keys : remoteKeys.get(i+1);
      const human=room ? i<4 && Boolean(room.slots[i+1]) : actor===player;
      if (human) moveHuman(actor,controls || [],dt,t);
      else walkBot(actor,dt,t);
    }
    if (!preparing(t) && (room ? !room.slots[0] : role==='hide')) scan(dt,t);
    for (const actor of [...crowd,seeker]) if (actor.moving) actor.walkTime+=dt;
  }

  function applyMovementKeys(actor,controls,dt) {
    if (actor.tagged) return;
    const pressed=[...controls].reverse().map(key=>directions[key]);
    const sx=Math.sign(Number(pressed.some(d=>d[0]===1))-Number(pressed.some(d=>d[0]===-1)));
    const sy=Math.sign(Number(pressed.some(d=>d[1]===1))-Number(pressed.some(d=>d[1]===-1)));
    // Facing follows the last active input, even when a diagonal hits a prop.
    const facing=pressed.find(([x,y])=>(x!==0&&x===sx)||(y!==0&&y===sy));
    const direction=facing && (facing[0] ? (facing[0]>0?'right':'left') : (facing[1]>0?'down':'up'));
    const norm=Math.hypot(sx,sy)||1;
    move(actor,sx/norm*movementSpeed*dt,sy/norm*movementSpeed*dt,direction);
  }

  function moveHuman(actor,controls,dt,t) {
      if (actor.tagged) return;
      const heading=actor.dir;
      applyMovementKeys(actor,controls,dt);
      const [px,py]=project(actor.x,actor.y);
      const nearby=Math.hypot(px-botFocus.x,py-20-botFocus.y)<175;
      if (actor.moving) {
        if (heading!==actor.dir && nearby) actor.exposure+=.22;
        actor.stillSince=t;
        actor.exposure=Math.max(0,actor.exposure-dt*.13);
      } else {
        actor.stillSince ??=t;
        if (t-actor.stillSince>3600 && nearby) actor.exposure+=dt*.55;
      }
  }

  function launch(actor,point,t) {
    if (preparing(t) || shot || outcome || t<nextShot) return;
    nextShot=t+570;
    const angle=aimAngle(point);
    shot={actor,x:point.x,y:point.y,at:t,flightMs:(room?.slots[0] || role==='seek')?110:235,
      fromX:muzzle.x+Math.cos(angle)*barrelLength,
      fromY:muzzle.y+Math.sin(angle)*barrelLength};
  }

  function scan(dt,t) {
    if(preparing(t))return;
    const i=(t-startedAt)/1000;
    const sweep={x:720+Math.sin(i*.56)*495,y:390+Math.sin(i*.34)*200};
    if (t>=botFocusUntil && !shot) {
      botFocus.x+=(sweep.x-botFocus.x)*Math.min(1,dt*2.7);
      botFocus.y+=(sweep.y-botFocus.y)*Math.min(1,dt*2.7);
    }
    if (t<nextScan) return;
    const candidates=crowd.filter(a=>!a.tagged).map(actor=>{
      const [x,y]=project(actor.x,actor.y);
      return {actor,x,y:y-20,score:suspicion(actor)};
    }).filter(p=>distance(p,botFocus)<155);
    const target=candidates.sort((a,b)=>b.score-a.score)[0];
    if (!target) { nextScan=t+650; return; }
    botFocus={x:target.x,y:target.y};
    botFocusUntil=t+550;
    launch(target.actor,target,t);
    nextScan=t+4700;
  }

  function suspicion(actor) {
    const behavior=(room ? Boolean(room.slots[crowd.indexOf(actor)+1]) && actor.hiddenGuest : actor===player)
      ? actor.exposure : actor.hiddenGuest ? .35 : 0;
    return behavior+Math.random()*.8;
  }

  function polygon(points,fill,stroke) {
    ctx.beginPath();
    for (const [i,[x,y]] of points.entries()) i ? ctx.lineTo(x,y) : ctx.moveTo(x,y);
    ctx.closePath();
    ctx.fillStyle=fill;
    ctx.fill();
    if (stroke) { ctx.strokeStyle=stroke; ctx.stroke(); }
  }

  function quad(x,y,w,h) {
    return [[x,y],[x+w,y],[x+w,y+h],[x,y+h]].map(([a,b]) => project(a,b));
  }

  const ground=document.createElement('canvas');
  ground.width=canvas.width;
  ground.height=canvas.height;
  const snow=Array.from({length:100},() => ({x:Math.random()*1440,y:Math.random()*820,r:1+Math.random()*2,v:12+Math.random()*27}));
  function paintGround() {
    const sky=ctx.createLinearGradient(0,0,0,820);
    sky.addColorStop(0,'#10242f');
    sky.addColorStop(1,'#274853');
    ctx.fillStyle=sky;
    ctx.fillRect(0,0,1440,820);
    const outline=quad(0,0,cols*size,rows*size);
    for (const [a,b,color] of [[1,2,'#617b80'],[2,3,'#47666e']]) {
      const p=outline[a], q=outline[b];
      polygon([p,q,[q[0],q[1]+24],[p[0],p[1]+24]],color);
    }
    for (let y=0;y<rows;y++) for (let x=0;x<cols;x++) {
      const aisle=(x>=6&&x<=7)||(x>=15&&x<=16)||(y>=11&&y<=12);
      const circle=(x-11)**2+(y-8)**2<15;
      const palette=circle?['#d0bca7','#dfcbb5']:aisle?['#a9bab8','#b0c1be']:['#d2e2df','#c9dbd8'];
      polygon(quad(x*size,y*size,size,size),palette[(x+y)%2],'#899f9c42');
    }
    for (const [x,y,label] of [[9,4,'선물 시장'],[13,9,'트리 광장'],[8,15,'눈사람 산책길']]) {
      const [sx,sy]=project(x*size,y*size);
      ctx.font='600 16px system-ui';
      ctx.textAlign='center';
      ctx.fillStyle='#42626a';
      ctx.fillText(label,sx,sy);
    }
    ctx.fillStyle='#294750';
    ctx.beginPath();
    ctx.roundRect(522,696,396,103,24);
    ctx.fill();
    ctx.strokeStyle='#557b7c';
    ctx.stroke();
    ctx.fillStyle='#e7c791';
    ctx.font='700 15px system-ui';
    ctx.fillText('썰매 사격석',825,760);
    ground.getContext('2d').drawImage(canvas,0,0);
  }
  paintGround();

  function drawPile(entry) {
    ctx.fillStyle=entry.dark?'#26333b':'#8dbbc6';
    ctx.beginPath();
    ctx.ellipse(0,3,25,7,0,0,Math.PI*2);
    ctx.fill();
    ctx.fillStyle=entry.dark?'#29313c':'#effcff';
    for (const [x,y,w,h] of [[-12,0,13,6],[0,-4,17,11],[13,0,12,6]]) {
      ctx.beginPath();
      ctx.ellipse(x,y,w,h,0,0,Math.PI*2);
      ctx.fill();
    }
    ctx.fillStyle=entry.dark?'#4b5665':'#fff';
    ctx.beginPath();
    ctx.ellipse(-3,-10,9,3,-.18,0,Math.PI*2);
    ctx.fill();
  }

  function paintCannon() {
    const sprite=document.createElement('canvas');
    sprite.width=106;
    sprite.height=76;
    const g=sprite.getContext('2d');
    g.translate(29,38);
    const gradient=(stops)=>{
      const paint=g.createLinearGradient(0,-23,0,23);
      stops.forEach(([offset,color])=>paint.addColorStop(offset,color));
      return paint;
    };
    const gold=gradient([[0,'#8c4826'],[.27,'#ffdf8b'],[.46,'#fff2b9'],[.57,'#d58a38'],[1,'#6d3324']]);
    const red=gradient([[0,'#572132'],[.34,'#e75c60'],[.5,'#bc354c'],[1,'#5d162e']]);
    const round=(x,y,w,h,r,color)=>{
      g.beginPath();g.roundRect(x,y,w,h,r);g.fillStyle=color;g.fill();
    };
    const oval=(x,y,rx,ry,color)=>{
      g.beginPath();g.ellipse(x,y,rx,ry,0,0,Math.PI*2);g.fillStyle=color;g.fill();
    };
    round(-27,-10,30,20,7,'#542e33');
    round(-23,-13,19,26,5,gold);
    round(-8,-15,66,30,12,'#4e2832');
    round(-5,-12,63,24,10,red);
    oval(17,0,21,18,'#fff4c2');
    oval(17,0,19,16,gradient([[0,'#f6d7c0'],[.42,'#61436a'],[1,'#492739']]));
    for(const [x,y,color] of [[10,4,'#d74663'],[22,7,'#54b09a'],[25,-4,'#e5725c'],[12,-7,'#e9a849']]){
      oval(x,y,5.5,5.5,color);
      oval(x-1.7,y-2.1,1.6,1.2,'#fff1bb');
    }
    oval(10,-10,5,2,'#fff8e6aa');
    g.fillStyle='#2a7160';
    g.beginPath();
    g.moveTo(0,-9);g.quadraticCurveTo(-23,-33,-10,-34);g.quadraticCurveTo(3,-35,5,-13);
    g.quadraticCurveTo(4,-39,18,-32);g.quadraticCurveTo(26,-24,7,-9);g.closePath();g.fill();
    g.lineWidth=1.6;g.strokeStyle='#eec18c';g.stroke();
    round(0,-16,8,11,3,'#df5768');
    round(39,-14,7,28,3,gold);
    round(51,-19,15,38,5,gold);
    oval(63,0,7,17,'#ffde96');
    oval(65,0,5,13,'#551d29');
    oval(66,0,3,10,'#271928');
    return sprite;
  }
  const cannon=paintCannon();

  function drawStation(point) {
    ctx.save();
    ctx.translate(muzzle.x,muzzle.y);
    if (sleigh.naturalWidth) ctx.drawImage(sleigh,-118,-115,180,225);
    ctx.save();
    ctx.translate(-14,32);
    ctx.scale(1.28,1.28);
    avatars.draw(ctx,seeker,0);
    ctx.restore();
    const direction=aimAngle(point);
    ctx.rotate(direction);
    if (Math.cos(direction)<0) ctx.scale(1,-1);
    ctx.drawImage(cannon,-29,-38);
    ctx.restore();
  }

  function spark(x,y,r,color) {
    polygon([[x,y-r],[x+r*.33,y-r*.25],[x+r,y],[x+r*.33,y+r*.25],
      [x,y+r],[x-r*.33,y+r*.25],[x-r,y],[x-r*.33,y-r*.25]],color);
  }

  function drawEffects(t) {
    if (shot) {
      const target=shot.actor ? project(shot.actor.x,shot.actor.y) : [shot.x,shot.y+21];
      const p=Math.min(1,(t-shot.at)/shot.flightMs);
      const {fromX,fromY}=shot;
      const x=fromX+(target[0]-fromX)*p;
      const y=fromY+(target[1]-21-fromY)*p-Math.sin(p*Math.PI)*28;
      ctx.strokeStyle='#fff0a8a6';
      ctx.lineWidth=2.5;
      ctx.setLineDash([3,8]);
      ctx.beginPath();
      ctx.moveTo(fromX,fromY);
      ctx.quadraticCurveTo((fromX+x)/2,(fromY+y)/2-22,x,y);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle='#e24b68';
      ctx.beginPath();
      ctx.arc(x,y,8,0,Math.PI*2);
      ctx.fill();
      spark(x-3,y-3,5,'#fff1ac');
      if (p<.4) spark(fromX,fromY,15*(1-p),'#fff0aa');
    }
    bursts=bursts.filter(burst=>t-burst.at<1050);
    for (const burst of bursts) {
      const age=(t-burst.at)/1000;
      ctx.save();
      ctx.globalAlpha=Math.max(0,1-age/1.06);
      if(age<.42) spark(burst.x,burst.y,12+age*38,'#fff4b9');
      for (const particle of burst.particles) {
        spark(burst.x+particle.dx*age,burst.y+particle.dy*age+118*age**2,3.8-age*1.7,particle.color);
      }
      ctx.restore();
    }
  }

  function drawScope(point) {
    const {x,y}=point, source=110;
    lensCtx.drawImage(canvas,x-source/2,y-source/2,source,source,0,0,160,160);
  }

  function drawWarning(t) {
    const {x,y}=botFocus;
    ctx.save();
    ctx.globalAlpha=shot?.8:.38;
    ctx.strokeStyle='#c54856';
    ctx.lineWidth=2;
    ctx.setLineDash([6,5]);
    ctx.beginPath();
    ctx.arc(x,y,23+Math.sin(t/150)*3,0,Math.PI*2);
    ctx.stroke();
    ctx.restore();
  }

  function render(t) {
    ctx.drawImage(ground,0,0);
    const showAnswers=phase==='ended';
    const propsAndActors=[...props,...crowd,...piles].sort((a,b)=>a.y-b.y);
    for (const entry of propsAndActors) {
      if (entry.tagged) continue;
      const [x,y]=project(entry.x,entry.y);
      ctx.save();
      ctx.translate(x,y);
      if (entry.image) {
        const {image,width}=entry;
        if (image.naturalWidth) {
          const height=width*image.naturalHeight/image.naturalWidth;
          ctx.drawImage(image,-width/2,-height*.89,width,height);
        }
      } else if (!entry.avatar) {
        drawPile(entry);
      } else {
        ctx.fillStyle='#28465044';
        ctx.beginPath();
        ctx.ellipse(0,0,11,4,0,0,Math.PI*2);
        ctx.fill();
        if (entry===player || entry===seeker || (showAnswers && entry.hiddenGuest)) {
          ctx.strokeStyle=entry===player?'#fff0aa':entry===seeker?'#cc5347':'#e39d47';
          ctx.lineWidth=2;
          ctx.beginPath();
          ctx.ellipse(0,0,15,6,0,0,Math.PI*2);
          ctx.stroke();
        }
        ctx.scale(1.16,1.16);
        avatars.draw(ctx,entry,t);
        if (entry===player || entry===seeker) {
          ctx.fillStyle=entry===player?'#fff0aa':'#ffb2a1';
          ctx.font='bold 11px system-ui';
          ctx.textAlign='center';
          ctx.strokeStyle='#24414b';
          ctx.lineWidth=3;
          const label=entry===player?'나':'술래';
          ctx.strokeText(label,0,-44);
          ctx.fillText(label,0,-44);
        }
      }
      ctx.restore();
    }
    const point=role==='seek'?aim:room?.slots[0]?remoteAim:botFocus;
    drawStation(shot || point);
    if (phase==='playing' && role==='hide' && !room?.slots[0]) drawWarning(t);
    drawEffects(t);
    ctx.fillStyle='#feffff9e';
    const elapsed=reducedMotion.matches?0:t/1000;
    ctx.beginPath();
    for (const flake of snow) {
      const x=flake.x+Math.sin(elapsed*.6+flake.y)*7, y=(flake.y+elapsed*flake.v)%820;
      ctx.moveTo(x+flake.r,y);
      ctx.arc(x,y,flake.r,0,Math.PI*2);
    }
    ctx.fill();
    if (!scope.hidden && aim) drawScope(aim);
  }

  const cards=seats.map((seat,index)=>{
    const button=document.createElement('button');
    button.type='button';
    button.className='slot';
    const portrait=document.createElement('img');
    portrait.src='assets/characters/'+seat.avatar+'-preview.png';
    portrait.alt='';
    const display=document.createElement('span');
    display.className='portrait-stage';
    display.append(portrait);
    const name=document.createElement('strong');
    const type=document.createElement('span');
    type.className='seat-type';
    const status=document.createElement('span');
    status.className='status';
    const tag=document.createElement('span');
    tag.className='seat-tag';
    tag.textContent='내 자리';
    button.append(display,name,type,status,tag);
    button.addEventListener('click',()=>select(index));
    $(seat.role+'-slots').append(button);
    return {button,name,type,status};
  });

  function updateLobby() {
    cards.forEach(({button,name,type,status},index)=>{
      const mine=index===selectedSeat, member=room?.slots[index];
      const seatReady=room ? (!member || member.ready) : !mine || ready;
      button.setAttribute('aria-pressed',String(mine));
      button.disabled=Boolean(room?.swap && !mine);
      button.title=mine?'내 자리':member?'클릭해서 자리 교환 요청':'연습 봇 자리 · 클릭하면 바로 이동';
      window.HideoutRankBadges.update(name,member?(member.name+(mine?' (나)':'')):(mine?'나':seats[index].name),member);
      type.textContent=mine?'플레이어':member?'플레이어 · 교환 요청':room?'연습 봇 · 바로 이동':'연습 봇';
      status.textContent=seatReady?'준비 완료':'대기 중';
      status.classList.toggle('is-ready',seatReady);
    });
    const members=room?.slots.filter(Boolean);
    const allReady=members ? members.every(member=>member.ready) : ready;
    const humans=members?.length ?? 1;
    const bots=seats.length-humans;
    const readyHumans=members ? members.filter(member=>member.ready).length : Number(ready);
    $('party-count').textContent='사람 '+humans+' · 연습 봇 '+bots+' · 준비 '+(readyHumans+bots)+'/5';
    $('ready').textContent=ready?'준비 취소':'준비하기';
    $('ready').setAttribute('aria-pressed',String(ready));
    $('ready').disabled=Boolean(lan && !room);
    $('start').disabled=lan ? !room?.host || !allReady || Boolean(room.swap) : !ready;
    $('start').textContent=room && !room.slots[0] ? (room.countdown!==null ? room.countdown+'초 뒤 자동 시작' : '전원 준비 시 자동 시작') : room && !room.host?'술래가 시작':'라운드 시작';
  }

  function select(index) {
    if (lan) { if(index!==selectedSeat) lan.send('seat',index); return; }
    if (index===selectedSeat) return;
    selectedSeat=index;
    role=seats[index].role;
    ready=false;
    $('seek-help').hidden=role!=='seek';
    $('hide-help').hidden=role!=='hide';
    updateLobby();
  }

  function returnToLobby() {
    reset();
    ready=false;
    $('game-board').hidden=true;
    $('lobby').hidden=false;
    updateLobby();
    cards[selectedSeat].button.focus({preventScroll:true});
  }

  function receivePositions(actors, sampleTime, now) {
    if(!Number.isFinite(sampleTime))sampleTime=now;
    const last=positionFrames.at(-1);
    if (last && sampleTime<=last.time) return;
    matchClockOffset=Math.min(matchClockOffset,now-sampleTime);
    positionFrames.push({time:sampleTime,actors});
    if(positionFrames.length>8)positionFrames.shift();
    if (!synchronized) {
      crowd=actors.map(actor=>({...actor}));
      player=role==='seek'?seeker:crowd.find(actor=>actor.mine);
    }
    actors.forEach((actor,index)=>{
      // Hits are applied immediately even though the remote movement is interpolated.
      crowd[index].tagged=actor.tagged;
      crowd[index].hiddenGuest=actor.hiddenGuest;
      if(actor.tagged) {
        crowd[index].x=actor.x;
        crowd[index].y=actor.y;
        crowd[index].moving=false;
      }
    });
  }

  function drawGuestPositions(now, dt) {
    const latest=positionFrames.at(-1);
    const previous=positionFrames.at(-2);
    const matchNow=now-matchClockOffset;
    const displayAt=matchNow-100;
    const nextIndex=positionFrames.findIndex(frame=>frame.time>=displayAt);
    const first=nextIndex===-1?latest:positionFrames[Math.max(0,nextIndex-1)];
    const second=nextIndex===-1?latest:positionFrames[nextIndex];
    const ratio=first===second?1:Math.max(0,Math.min(1,(displayAt-first.time)/(second.time-first.time)));
    crowd.forEach((actor,index)=>{
      if(actor.tagged)return;
      if(actor===player) {
        if(phase==='playing') predictPlayer(actor,latest,previous,index,matchNow,now,dt);
        return;
      }
      const a=first.actors[index], b=second.actors[index];
      actor.x=a.x+(b.x-a.x)*ratio;
      actor.y=a.y+(b.y-a.y)*ratio;
      actor.walkTime=a.walkTime+(b.walkTime-a.walkTime)*ratio;
      actor.dir=(ratio<.5?a:b).dir;
      actor.moving=ratio<1?(a.moving||b.moving):b.moving && displayAt-latest.time<130;
    });
  }

  function predictPlayer(actor, latest, previous, index, matchNow, now, dt) {
    applyMovementKeys(actor,keys,dt);
    if(actor.moving)actor.walkTime+=dt;
    const target=latest.actors[index];
    const error=Math.hypot(target.x-actor.x,target.y-actor.y);
    if (error>52) {
      actor.x=target.x;
      actor.y=target.y;
      return;
    }
    if(now-lastLocalInputAt<115)return;
    const older=previous?.actors[index];
    const lookAhead=Math.max(0,Math.min(95,matchNow-latest.time+28));
    const fraction=keys.size && target.moving && older ? lookAhead/(latest.time-previous.time) : 0;
    const goalX=target.x+(target.x-(older?.x ?? target.x))*fraction;
    const goalY=target.y+(target.y-(older?.y ?? target.y))*fraction;
    const blend=1-Math.exp(-dt*13);
    const moving=actor.moving, dir=actor.dir;
    move(actor,(goalX-actor.x)*blend,(goalY-actor.y)*blend,dir);
    actor.moving=moving;
  }

  function sendSnapshot(now) {
    if(now<snapshotAt)return;
    snapshotAt=now+(phase==='ended'?650:65);
    const actors=publicOrder.map(index=>{
      const {x,y,dir,avatar,tagged,moving,walkTime}=crowd[index];
      return {x,y,dir,avatar,tagged,moving,walkTime,seat:index<4?index+1:null,
        hiddenGuest:phase==='ended' && index<4};
    });
    const projectile=shot && {
      x:shot.x,y:shot.y,flightMs:shot.flightMs,fromX:shot.fromX,fromY:shot.fromY,age:now-shot.at,
      actor:shot.actor && {x:shot.actor.x,y:shot.actor.y}
    };
    lan.send('state',{phase,actors,sampleTime:now-startedAt,shot:projectile,piles,found,strikes,remaining:Math.max(0,Math.ceil((deadline-now)/1000)),
      bursts:bursts.map(({at,...burst})=>({...burst,age:now-at})),focus:room.slots[0]?(role==='seek'?aim:remoteAim):botFocus,
      message:$('toast').textContent,winner:outcome?.won ?? (found===4),
      reason:phase==='ended'?$('round-copy').textContent.split(' · 숨은 손님 ')[0]:null});
  }

  if (lan) {
    const status=$('lan-status');
    status.hidden=false;
    status.textContent='내부망 대기실에 연결 중…';
    $('seat-swap-accept').onclick=()=>lan.send('swap',true);
    $('seat-swap-decline').onclick=()=>lan.send('swap',false);
    const showSwap=request=>{
      $('seat-swap').hidden=!request;
      if (!request) return;
      $('seat-swap-text').textContent=request.name+(request.incoming?' 님이 자리 교환을 요청했어요.':' 님의 응답을 기다리는 중이에요.');
      $('seat-swap-accept').hidden=!request.incoming;
      $('seat-swap-decline').textContent=request.incoming?'거절':'요청 취소';
    };
    lan.onError=message=>{status.textContent=message;};
    lan.onDisconnect=()=>{
      room=null;
      showSwap(null);
      if (!$('game-board').hidden) returnToLobby();
      updateLobby();
    };
    lan.onRoom=next=>{
      const previous=room;
      room=next;
      selectedSeat=next.seat;
      role=seats[selectedSeat].role;
      $('seek-help').hidden=role!=='seek';
      $('hide-help').hidden=role!=='hide';
      if (!next.playing && previous?.playing) returnToLobby();
      ready=Boolean(next.slots[selectedSeat]?.ready);
      $('current-room').textContent=next.name;
      status.textContent=!next.slots[0]?'봇 술래 · 전원 준비 시 3초 후 자동 시작':next.host?'술래 · 방장':'술래가 라운드를 시작해요.';
      showSwap(next.swap);
      updateLobby();
      if(next.playing && (!previous?.playing || previous.round!==next.round)) {
        start(next.headStartRemainingMs??headStartMs);
        $('reset').hidden=!next.host;
      }
    };
    lan.onControl=({type,seat,value})=>{
      if (!room?.host || phase!=='playing') return;
      if (type==='input' && Array.isArray(value)) {
        remoteKeys.set(seat,[...new Set(value.filter(key=>typeof key==='string' && Object.hasOwn(directions,key)))]);
      } else if (type==='aim' || type==='fire') {
        const point=value && Number.isFinite(value.x) && Number.isFinite(value.y) &&
          value.x>=115 && value.x<=1325 && value.y>=95 && value.y<=646 ? {x:value.x,y:value.y}:null;
        remoteAim=point;
        if(type==='fire' && point)fireAt(point);
      }
    };
    lan.onScore=result=>{
      const mine=result.rows.find(row=>row.seat===selectedSeat);
      $('my-score').textContent=(mine?.points||0)+'점';
      $('score-mode').textContent=result.ranked?'랭크 점수':'연습 점수';
      if(result.final){$('round-scores').replaceChildren();const heading=document.createElement('p');heading.textContent=result.ranked?'누적 랭크에 반영했어요.':'연습 경기 · 누적 랭크에는 반영하지 않아요.';$('round-scores').append(heading);
        for(const row of result.rows){const line=document.createElement('p');line.textContent=`${row.seat===0?'술래':'생존자'} ${row.name} · ${row.points}점`;$('round-scores').append(line);}}
    };
    lan.onState=state=>{
      if (!room?.playing || room.host || phase!=='playing') return;
      const now=performance.now();
      const wasTagged=player?.tagged;
      receivePositions(state.actors,state.sampleTime,now);
      synchronized=true;
      ({piles,found,strikes}=state);
      shot=state.shot && {...state.shot,at:now-state.shot.age};
      bursts=state.bursts.map(burst=>({...burst,at:now-burst.age}));
      if (room.slots[0]) remoteAim=state.focus;
      else botFocus=state.focus;
      huntStartsAt=now+Math.max(0,state.headStartRemainingMs||0);
      deadline=huntStartsAt+state.remaining*1000;
      updateHud(state.remaining);
      if(player?.tagged && !wasTagged) notify('들켰어요. 남은 팀원을 관전합니다.',now);
      else if(now>=noticeUntil) $('toast').textContent=state.message;
      if(state.phase==='ended')finish(state.winner,state.reason);
    };
    lan.connect();
  }
  window.addEventListener('keydown',event => {
    if(directions[event.code]&&!event.target.closest?.('input,textarea,select,[contenteditable]'))heldDirections.add(event.code);
    if (phase!=='playing' || role!=='hide') return;
    if (directions[event.code]) {
      if (!keys.has(event.code)) { keys.add(event.code); sendKeys(); }
      event.preventDefault();
    }
  });
  const sendKeys=()=>{
    lastLocalInputAt=performance.now();
    if(room && !room.host) lan.send('input',[...keys]);
  };
  window.addEventListener('keyup',event=>{heldDirections.delete(event.code);if(keys.delete(event.code))sendKeys();});
  window.addEventListener('blur',()=>{heldDirections.clear();keys.clear();sendKeys();});
  function mapPointer(event) {
    const rect=canvas.getBoundingClientRect();
    const localX=event.clientX-rect.left, localY=event.clientY-rect.top;
    const x=localX*canvas.width/rect.width, y=localY*canvas.height/rect.height;
    return x>=115 && x<=1325 && y>=95 && y<=646 ? {x,y,localX,localY} : null;
  }
  function positionScope(event) {
    aim=mapPointer(event);
    scope.hidden=!aim;
    if (!aim) return;
    scope.style.transform='translate3d('+aim.localX+'px,'+aim.localY+'px,0) translate(-50%,-50%)';
  }
  canvas.addEventListener('pointermove',event=>{
    if (phase!=='playing' || role!=='seek' || preparing(performance.now())) return;
    positionScope(event);
    if(room && !room.host && performance.now()-aimSentAt>70) {
      aimSentAt=performance.now();
      lan.send('aim',aim && {x:aim.x,y:aim.y});
    }
  });
  canvas.addEventListener('pointerleave',()=>{
    aim=null;
    scope.hidden=true;
  });
  canvas.addEventListener('pointerdown',event => {
    if (phase!=='playing' || role!=='seek' || preparing(performance.now())) return;
    if (!event.isPrimary || event.button!==0) return;
    positionScope(event);
    if (!aim) return;
    if (room && !room.host) lan.send('fire',{x:aim.x,y:aim.y});
    else fireAt(aim);
  });
  function fireAt(point) {
    if(preparing(performance.now()))return;
    const target=crowd.filter(a=>!a.tagged).sort((a,b)=>b.y-a.y).find(a => {
      const [ax,ay]=project(a.x,a.y);
      return Math.abs(point.x-ax)<16 && point.y>=ay-43 && point.y<=ay+3;
    });
    launch(target,point,performance.now());
  }
  $('ready').addEventListener('click',()=>{
    if(lan){lan.send('ready');return;}
    ready=!ready;
    updateLobby();
  });
  $('start').addEventListener('click',()=>lan ? lan.send('start') : start());
  const requestLobby=()=>lan ? lan.send('reset') : returnToLobby();
  $('reset').addEventListener('click',requestLobby);
  $('lobby-return').addEventListener('click',requestLobby);
  updateLobby();
  let last=performance.now();
  function frame(now) {
    if (!$('game-board').hidden) {
      updateHeadStart(now);
      const dt=Math.min((now-last)/1000,.045);
      if (!room || room.host) {
        update(dt,now);
        if(room)sendSnapshot(now);
        drawFrame(now);
      } else if(synchronized){
        drawGuestPositions(now,dt);
        drawFrame(now);
      }
    }
    last=now;
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
})();

const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');

test('네 방향 모두 지팡이 아래에 눈더미 두 개를 그리고 방어 성공 시에만 종이 흔들린다',()=>{
  const motion={matches:false};
  const window={matchMedia:()=>motion,CampusJump:{height:()=>0}};
  const document={getElementById:()=>({}),querySelectorAll:()=>[]};
  vm.runInNewContext(fs.readFileSync(require.resolve('../dist/snowfight.js'),'utf8'),
    {window,document,Path2D:class {},performance:{now:()=>100}});
  const player={guarding:true},peer={guarding:true};
  const ui=window.CampusSnow.create({player,presence:{selfId:'me',peers:new Map([['other',peer]])}});
  function draw(actor,t){
    const sides=[],angles=[],shadows=[];
    let depth=0;
    const ctx=new Proxy({globalAlpha:1,save(){depth++;},restore(){depth--;assert.ok(depth>=0);},
      createLinearGradient(){return {addColorStop(){}};},
      setLineDash(){assert.fail('발밑에 줄무늬 원이 남아 있습니다.');},
      ellipse(x,y,rx,ry){if(y>=0)shadows.push([x,y,rx,ry]);},
      scale(x,y){if(depth===2)sides.push([x,y]);},
      rotate(a){angles.push(a);}}, {get:(o,k)=>o[k]??(()=>{})});
    window.CampusSnow.guard(ctx,actor,t);
    assert.equal(depth,0);
    return {sides,angles,shadows};
  }
  const idle=draw(player,140);
  assert.deepEqual(idle.sides,[[-1,1],[1,1]]);
  assert.deepEqual(idle.shadows,[[0,2.3,10.5,1.92],[0,2.3,10.5,1.92]]);
  for(const dir of ['up','down','left','right'])assert.deepEqual(draw({guarding:true,dir},140),idle);
  ui.receive({type:'snow_end',reason:'hit',targetId:'me'});
  assert.deepEqual(draw(player,140),idle);
  ui.receive({type:'snow_end',reason:'guard',targetId:'other'});
  assert.notEqual(draw(peer,140).angles[0],idle.angles[0]);
  assert.deepEqual(draw(peer,140).shadows,idle.shadows);
  assert.deepEqual(draw(player,140),idle);
  motion.matches=true;
  assert.deepEqual(draw(peer,140).angles,idle.angles);
  peer.guarding=false;
  assert.equal(draw(peer,519).sides.length,2);
  assert.equal(draw(peer,520).sides.length,0);
  assert.equal(draw(peer,520).shadows.length,0);
  assert.equal(peer._campusGuardPulse,undefined);
});

test('비행 중 작은 눈과 큰 눈의 반지름과 그림자가 확대 비율을 따른다',()=>{
  const window={matchMedia:()=>({matches:false}),CampusJump:{height:()=>0}};
  const document={getElementById:()=>({}),querySelectorAll:()=>[]};
  vm.runInNewContext(fs.readFileSync(require.resolve('../dist/snowfight.js'),'utf8'),
    {window,document,performance:{now:()=>0}});
  for(const [big,radius] of [[false,10],[true,19.5]]){
    const ui=window.CampusSnow.create({player:{},presence:{selfId:'me',peers:new Map()}});
    ui.receive({type:'snow_fire',id:'s',actorId:'me',floor:'campus',big,speed:100,x:0,y:0,dx:1,dy:0});
    const arcs=[],shadows=[];
    const ctx=new Proxy({arc:(x,y,r)=>arcs.push(r),ellipse:(x,y,r)=>shadows.push(r)},
      {get:(o,k)=>o[k]??(()=>{})});
    ui.draw(ctx,100,(x,y)=>({x,y}),1.5,'campus');
    assert.equal(arcs[1],radius*1.5);
    assert.deepEqual(shadows,[radius*1.5]);
  }
});

test('점프 중 발사한 눈은 본인과 상대 화면에서 발사 높이를 한 번만 반영한다',()=>{
  let now=360;
  const window={matchMedia:()=>({matches:false}),dispatchEvent(){}};
  const document={getElementById:()=>({}),querySelectorAll:()=>[]};
  for(const script of ['jump','snowfight']){
    vm.runInNewContext(fs.readFileSync(require.resolve('../dist/'+script+'.js'),'utf8'),
      {window,document,performance:{now:()=>now}});
  }
  for(const id of ['self','peer']){
    const actor={x:12,y:10,_campusJump:{started:0}};
    const presence={selfId:'self',peers:new Map([['peer',actor]])};
    const ui=window.CampusSnow.create({presence,player:id==='self'?actor:{}});
    const positions=[];
    const ctx=new Proxy({translate:(x,y)=>positions.push([x,y])},{get:(o,k)=>o[k]||(()=>{})});
    const draw=t=>ui.draw(ctx,t,(x,y)=>({x,y}),1.5,'campus');
    ui.receive({type:'snow_fire',id:'shot',actorId:id,floor:'campus',speed:400,x:10,y:10,dx:1,dy:0});
    draw(now);
    assert.deepEqual(positions,[[12,10],[0,-(15+52)*1.5]]);
    actor.x=500;
    delete actor._campusJump;
    draw(now+200);
    assert.deepEqual(positions.slice(-2),[[91,10],[0,-(15+26)*1.5]]);
    draw(now+400);
    assert.deepEqual(positions.slice(-2),[[170,10],[0,-15*1.5]]);
  }
});

test('일반 맵에서는 본인·상대·꾸왕이에게 마지막 명중부터 각각 3초만 눈을 표시한다',()=>{
  let now=0;
  const player={floor:'campus'},peer={floor:'campus',inArcade:true},guide={guideNpc:true};
  const presence={selfId:'me',peers:new Map([['peer',peer]])};
  const window={matchMedia:()=>({matches:false}),CampusWorlds:{campus:{npcs:[guide]}}};
  const document={getElementById:()=>({}),querySelectorAll:()=>[]};
  for(const script of ['jump','snowfight']){
    vm.runInNewContext(fs.readFileSync(require.resolve('../dist/'+script+'.js'),'utf8'),
      {window,document,performance:{now:()=>now}});
  }
  const ui=window.CampusSnow.create({presence,player});
  const hit=(targetId,extra={})=>ui.receive({type:'snow_end',targetId,reason:'hit',floor:'campus',arena:false,...extra});
  const snow=actor=>{
    let circles=0;
    window.CampusSnow.actor({save(){},restore(){},beginPath(){},arc(){circles++;},fill(){}},actor,now);
    return circles;
  };
  const visible=()=>[player,peer,guide].map(snow);
  hit('me',{arena:true});hit('peer',{reason:'guard'});hit('campus-guide-kkuwang',{floor:'rooftop'});
  peer.floor='rooftop';hit('peer');peer.floor='campus';
  player.combat={damage:0};hit('me');delete player.combat;
  assert.deepEqual(visible(),[0,0,0]);
  hit('me');hit('peer');hit('campus-guide-kkuwang');
  assert.deepEqual(visible(),[5,5,5]);
  now=2000;hit('me');hit('campus-guide-kkuwang');
  now=3000;assert.deepEqual(visible(),[5,0,5]);
  now=4999;assert.deepEqual(visible(),[5,0,5]);
  now=5000;assert.deepEqual(visible(),[0,0,0]);
  assert.ok(peer.inArcade);
  assert.equal(player.combat,undefined);
  hit('me');hit('peer');hit('campus-guide-kkuwang');ui.reset();
  assert.deepEqual(visible(),[0,0,0]);
});

test('재고 복구와 일시정지 해제 뒤에는 새 입력만 발사한다',()=>{
  const window={matchMedia:()=>({matches:false}),dispatchEvent(){}};
  const sent=[],control={classList:{toggle(){}},style:{setProperty(){}},querySelector:()=>({})};
  const buttons=['z','f'].map(throwKey=>({...control,dataset:{throw:throwKey}}));
  const document={getElementById:()=>({...control}),querySelectorAll:()=>buttons};
  vm.runInNewContext(fs.readFileSync(require.resolve('../dist/snowfight.js'),'utf8'),{window,document,CustomEvent});
  const ui=window.CampusSnow.create({presence:{connected:true},blocked:()=>false,
    notify(){},send:held=>sent.push([...held])});
  const sync=inventory=>ui.sync({arena:{zone:'arena'},main:{},snow:{inventory}});
  sync(null);ui.press('z');ui.press('f');
  sync({small:3,big:1});
  assert.deepEqual(sent,[]);
  ui.press('z');sync(null);sync({small:2,big:1});
  ui.press('f');ui.pause();
  assert.deepEqual(sent,[['z'],[],['f'],[]]);
  assert.equal(ui.held.size,0);
});

test('완전한 눈사람에서 시작하고 캐릭터는 키우지 않으며 물웅덩이는 앞 장면 하나의 절반만 표시한다',()=>{
  const frames=[];
  const window={matchMedia:()=>({matches:false}),Image:class{complete=true;naturalWidth=1536;},
    CampusAvatars:{draw(){frames.push('avatar');return true;}}};
  vm.runInNewContext(fs.readFileSync(require.resolve('../dist/snowfight.js'),'utf8'),{window,Date:{now:()=>10000}});
  const ctx={save(){},restore(){},beginPath(){},ellipse(){},clip(){},translate(){},
    drawImage:(image,x,y,w,h,dx,dy,width)=>frames.push([x,y,width])};
  for(const [left,cell] of [[5001,0],[5000,0],[3889,0],[3888,1],[2778,1],[2777,2],[1667,2],[1666,3],[556,3],[555,4],[1,4],[0,4]]){
    const actor={dir:'down',combat:{frozen:true,frozenUntil:10000+left}};
    frames.length=0;
    if(!window.CampusSnow.drawFrozen(ctx,actor,0))window.CampusAvatars.draw();
    window.CampusSnow.actor(ctx,actor,0);
    const sprite=[cell%3*512,Math.floor(cell/3)*512,cell===4?54:65];
    assert.deepEqual(frames,cell===0?[sprite]:cell===4?[sprite,'avatar']:['avatar',sprite]);
  }
});

test('무적 캐릭터와 테두리는 2초간 네 번 깜빡이고 동작 줄이기에서는 고정된다',()=>{
  const motion={matches:false};
  const window={matchMedia:()=>motion,CampusAvatars:{size:40,draw:()=>true}};
  const canvas={cloneNode(){return this;},getContext:()=>({canvas,setTransform(){},clearRect(){},fillRect(){},drawImage(){}})};
  const document={createElement:()=>canvas};
  vm.runInNewContext(fs.readFileSync(require.resolve('../dist/snowfight.js'),'utf8'),{window,document,Date:{now:()=>10000}});
  function opacity(left,frozen=false){
    let alpha;
    const ctx={globalAlpha:1,save(){},restore(){},drawImage(){alpha=this.globalAlpha;}};
    window.CampusSnow.drawProtection(ctx,{combat:{frozen,protectedUntil:10000+left}},0);
    return alpha;
  }
  for(const left of [2000,1500,1000,500]){
    assert.equal(opacity(left),1);
    assert.ok(Math.abs(opacity(left-250)-.4)<1e-6);
  }
  assert.equal(opacity(3000,true),undefined);
  motion.matches=true;
  assert.equal(opacity(250),1);
  assert.equal(opacity(0),undefined);
});

test('결빙 중 피해 숫자를 숨기고 보호와 회복 상태를 표시한다',()=>{
  const window={matchMedia:()=>({matches:false}),dispatchEvent(){}};
  const button={dataset:{throw:'z'}},hud={classList:{toggle(){}}};
  const nodes={snowHud:hud,snowPack:{},snowMeter:{style:{setProperty(){}}},snowStatus:{},snowSmall:{},snowBig:{},snowHealth:{}};
  const document={getElementById:id=>nodes[id],querySelectorAll:()=>[button,{dataset:{throw:'f'}}]};
  vm.runInNewContext(fs.readFileSync(require.resolve('../dist/snowfight.js'),'utf8'),{window,document,CustomEvent});
  const ui=window.CampusSnow.create({});
  const labels=[],circles=[];
  const ctx=new Proxy({fillText:n=>labels.push(n),arc:()=>circles.push(1)},{get:(o,k)=>o[k]||(()=>{})});
  function draw(combat){
    labels.length=circles.length=0;
    ui.sync({main:{combat},arena:{zone:combat.warming?'warm':'arena'},snow:{inventory:{small:3,big:1}}});
    window.CampusSnow.actor(ctx,{combat},100);
  }
  draw({frozen:true,damage:10,frozenUntil:Date.now()+2000});
  assert.equal(nodes.snowStatus.textContent,'결빙 중');
  assert.equal(button.disabled,true);
  assert.deepEqual(labels,[]);
  draw({protectedUntil:Date.now()+1000,damage:0});
  assert.match(nodes.snowStatus.textContent,/보호 중/);
  assert.equal(circles.length,0);
  assert.equal(button.disabled,false);
  draw({warming:true,damage:2});
  assert.equal(button.disabled,true);
  assert.deepEqual(labels,[2]);
  assert.ok(circles.length);
  draw({warming:true,damage:0});
  assert.equal(labels.length+circles.length,0);
});

test('F는 눈싸움장 안에서만 발사하고 승인된 잔량을 상점에 알린다',()=>{
  const events=[],sent=[],buttons=['z','f'].map(key=>({dataset:{throw:key},classList:{toggle(){}}}));
  const window={matchMedia:()=>({matches:false}),dispatchEvent:event=>events.push(event)};
  const big={};
  window.CampusStock={snow:value=>big.textContent=value.big};
  const node={classList:{toggle(){}},style:{setProperty(){}}};
  const document={getElementById:id=>id==='snowPack'?{}:node,querySelectorAll:()=>buttons};
  class CustomEvent{constructor(type,{detail}){this.type=type;this.detail=detail;}}
  vm.runInNewContext(fs.readFileSync(require.resolve('../dist/snowfight.js'),'utf8'),{window,document,CustomEvent});
  const ui=window.CampusSnow.create({presence:{connected:true},blocked:()=>false,notify(){},send:k=>sent.push([...k])});
  const enter=zone=>ui.sync({main:{},arena:{zone},snow:{inventory:{small:0,big:1}}});
  enter('outside');ui.press('f');
  assert.equal(node.hidden,true);
  enter('warm');ui.press('f');
  assert.deepEqual(sent,[]);
  enter('arena');ui.press('f');
  assert.equal(node.hidden,false);
  assert.deepEqual(sent,[['f']]);
  assert.equal(big.textContent,1);
  ui.receive({type:'snow_approved',inventory:{small:0,big:0}});
  assert.equal(big.textContent,0);
  assert.equal(events[0].type,'campus:snow-stock');
  assert.deepEqual(events.map(e=>e.detail.big),[1,0]);
});

test('눈더미 근처에서 한 번만 제작하고 취소와 완료를 반영한다', async()=>{
  const requests=[],messages=[],label={},stock=[];
  const window={matchMedia:()=>({matches:false}),dispatchEvent(){},CampusStock:{snow:v=>stock.push(v.small)}};
  const pack={classList:{toggle(){}},querySelector:()=>label};
  const buttons=['z','f'].map(key=>({dataset:{throw:key}}));
  const node={classList:{toggle(){}},style:{setProperty(){}}};
  const document={getElementById:id=>id==='snowPack'?pack:node,querySelectorAll:()=>buttons};
  vm.runInNewContext(fs.readFileSync(require.resolve('../dist/snowfight.js'),'utf8'),{window,document,CustomEvent,crypto});
  const presence={connected:true,command:async(action,data)=>requests.push({action,data})};
  const ui=window.CampusSnow.create({presence,blocked:()=>false,focus(){},notify:m=>messages.push(m)});
  const sync=(nearPile,packing,small=950)=>ui.sync({main:{},arena:{zone:'packing'},
    snow:{nearPile,packing,inventory:{small,big:5}}});
  sync(false,false);
  await ui.pack();
  assert.equal(requests.length,0);
  sync(true,false);
  await Promise.all([ui.pack(),ui.pack()]);
  assert.match(requests[0].data.actionId,/^[0-9a-f]{32}$/);
  sync(true,true);
  await ui.pack();
  assert.match(label.textContent,/취소/);
  await pack.onclick();
  assert.deepEqual(requests.map(r=>r.action),['snow_pack_start','snow_pack_cancel']);
  sync(true,false);
  assert.equal(label.textContent,'눈 뭉치기');
  await ui.pack();
  assert.notEqual(requests[0].data.actionId,requests[2].data.actionId);
  sync(true,true);
  ui.receive({type:'snow_pack_done',changed:true,inventory:{small:1000,big:5}});
  sync(true,false,1000);
  assert.deepEqual(stock,[950,1000]);
  assert.equal(messages.length,1);
  assert.equal(ui.packing,false);
});

test('송희 매니저의 안내 3종을 새로 열고 다른 시설에서는 숨긴다',()=>{
  const window={matchMedia:()=>({matches:false})};
  const guides={rules:'피해가 10점이 되면 5초 동안 얼어요.',rooms:'두 방',shop:'기프트샵에서 구매'};
  const html=fs.readFileSync(require.resolve('../dist/index.html'),'utf8');
  const fields=Array.from(html.matchAll(/data-guide="(\w+)"/g),([,guide])=>({dataset:{guide}}));
  const cards=Array.from(html.matchAll(/<details name="songhee">/g),()=>({open:true}));
  assert.equal(cards.length,3);
  const section=html.split('<section id="songheeGuides"')[1].split('</section>')[0];
  assert.deepEqual(Array.from(section.matchAll(/<summary><img [^>]+>([^<]+)<\/summary>/g),m=>m[1]),
    ['눈덩이 준비','눈싸움 규칙','특수 공간 이용법']);
  const panel={querySelectorAll:selector=>selector==='details'?cards:fields};
  const document={getElementById:id=>id==='songheeGuides'?panel:null};
  vm.runInNewContext(fs.readFileSync(require.resolve('../dist/snowfight.js'),'utf8'),{window,document});
  const {setGuides}=window.CampusSnow;
  setGuides(guides);
  assert.equal(panel.hidden,false);
  assert.deepEqual(fields.map(node=>node.textContent),['기프트 마켓에서 구매','피해가 10점이 되면 5초 동안 결빙돼요.']);
  cards[1].open=true;
  setGuides(guides);
  assert.ok(cards.every(card=>!card.open));
  setGuides(null);
  assert.equal(panel.hidden,true);
  assert.throws(()=>setGuides({...guides,shop:null}),/안내를 불러오지/);
  assert.equal(panel.hidden,true);
  setGuides(guides);
  assert.equal(panel.hidden,false);
});

test('방별 안내는 한 문단씩 표시하고 큰 눈덩이 구매처와 한도를 함께 안내한다',()=>{
  const html=fs.readFileSync(require.resolve('../dist/index.html'),'utf8');
  const section=html.split('<section id="songheeGuides"')[1].split('</section>')[0];
  const paragraphs=Array.from(section.matchAll(/<p>(.*?)<\/p>/gs),m=>m[1]);
  const warm=paragraphs.find(p=>p.includes('몸 녹이는 방'));
  const pack=paragraphs.find(p=>p.includes('data-key-action="interact"'));
  assert.notEqual(warm,pack);
  assert.match(warm,/0\.3초마다 1점/);
  assert.match(pack,/눈 뭉치는 방.*작은 눈덩이.*눈더미/);
  assert.match(paragraphs.find(p=>p.includes('data-guide="shop"')), /100개까지/);
});

test('눈싸움 규칙은 각 조작키와 해당 피해량을 함께 표시한다',()=>{
  const html=fs.readFileSync(require.resolve('../dist/index.html'),'utf8');
  const rows=Array.from(html.replaceAll('<br>',' ').matchAll(/<dt><kbd data-key-action="(\w+)">[^<]+<\/kbd>[^<]+<\/dt>\s*<dd>([^<]+)<\/dd>/g));
  assert.deepEqual(rows.map(([,action,damage])=>[action,damage]),[
    ['smallSnow','명중 시 피해 +1'],['bigSnow','직격 시 피해 +10 스치면 피해 +5'],['guard','방어 성공 시 피해 없음']
  ]);
});

test('연속 킬 효과와 자세를 재사용하고 결빙 시 즉시 제거한다',()=>{
  const motion={matches:false},window={matchMedia:()=>motion};
  let canvases=0;
  const document={createElement(){
    canvases++;
    const ctx=new Proxy({},{get:(o,k)=>o[k]??(()=>{})});
    return {getContext:()=>ctx};
  }};
  class Image{complete=true;naturalWidth=512;naturalHeight=512;}
  for(const file of ['avatars','snowfight']){
    vm.runInNewContext(fs.readFileSync(require.resolve('../dist/'+file+'.js'),'utf8'),{window,document,Image});
  }
  const draws=[],ctx={save(){},restore(){},drawImage(...args){draws.push(args);}};
  const actor={avatar:'male-1',dir:'right',combat:{}};
  function draw(streak,t){
    actor.combat.streak=streak;
    const color=window.CampusSnow.streakEffect(ctx,actor,t);
    window.CampusAvatars.draw(ctx,actor,t,color);
    return color;
  }
  assert.equal(draw(2,0),undefined);
  assert.equal(canvases,0);
  assert.equal(draw(3,0),'#62eaff');
  assert.equal(draw(4,130),'#62eaff');
  assert.equal(canvases,2);
  assert.equal(draws.length,5);
  assert.equal(draws[1][0],draws[3][0]);
  assert.notEqual(draws[1][1],draws[3][1]);
  assert.equal(draws[2][0],draws[4][0]);
  assert.equal(draw(5,0),'#ff5723');
  assert.equal(draw(9,80),'#ff5723');
  motion.matches=true;
  assert.equal(draw(10,0),'#ffc226');
  assert.equal(draw(11,130),'#ffc226');
  assert.equal(draws.at(-2)[1],0);
  assert.equal(canvases,6);
  actor.combat.frozen=true;
  draws.length=0;
  assert.equal(window.CampusSnow.streakEffect(ctx,actor,0),undefined);
  assert.equal(draws.length,0);
});

test('연속 킬 순위는 변경분이 없으면 유지하고 퇴장 시 숨긴다',()=>{
  const window={matchMedia:()=>({matches:true}),dispatchEvent(){}};
  const node=()=>({children:[],append(item){this.children.push(item);},replaceChildren(){this.children=[];},
    classList:{toggle(){}},style:{setProperty(){}},querySelector:()=>({})});
  const nodes={snowRank:{hidden:true},snowMine:node(),snowLeaders:node()};
  const document={getElementById:id=>nodes[id]??node(),createElement:node,
    querySelectorAll:()=>['z','f'].map(key=>({...node(),dataset:{throw:key}}))};
  vm.runInNewContext(fs.readFileSync(require.resolve('../dist/snowfight.js'),'utf8'),{window,document,CustomEvent});
  const ui=window.CampusSnow.create({presence:{peers:new Map()},player:{}});
  const sync=(zone,streak,snowRank)=>ui.sync({arena:{zone},main:{combat:{streak}},snowRank,snow:{inventory:{small:1,big:2}}});
  sync('arena',3,{top:[[1,'<test>',3]],rank:1});
  assert.equal(nodes.snowRank.open,false);
  assert.equal(nodes.snowMine.textContent,'1위 · 3킬');
  const row=nodes.snowLeaders.children[0];
  assert.equal(row.children[1].textContent,'<test>');
  sync('warm',3);
  assert.equal(nodes.snowLeaders.children[0],row);
  sync('arena',0,{top:[],rank:null});
  assert.equal(nodes.snowMine.textContent,'0킬');
  assert.equal(nodes.snowLeaders.children.length,0);
  sync('outside',0);
  assert.equal(nodes.snowRank.hidden,true);
});

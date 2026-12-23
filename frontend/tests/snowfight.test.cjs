const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');

test('점프 중 발사한 눈은 본인과 상대 화면에서 발사 높이를 한 번만 반영한다',()=>{
  let now=360;
  const window={matchMedia:()=>({matches:false})};
  const document={getElementById:()=>({querySelectorAll:()=>[]})};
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

test('재고 복구와 일시정지 해제 뒤에는 새 입력만 발사한다',()=>{
  const window={matchMedia:()=>({matches:false}),dispatchEvent(){}};
  const sent=[],control={classList:{toggle(){}},style:{setProperty(){}},querySelector:()=>({})};
  const buttons=['z','f'].map(throwKey=>({...control,dataset:{throw:throwKey}}));
  const document={getElementById:()=>({...control,querySelectorAll:()=>buttons})};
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

test('결빙 중 피해 숫자를 숨기고 보호와 회복 상태를 표시한다',()=>{
  const window={matchMedia:()=>({matches:false}),dispatchEvent(){}};
  const button={dataset:{throw:'z'}},hud={classList:{toggle(){}},querySelectorAll:()=>[button,{dataset:{throw:'f'}}]};
  const nodes={snowHud:hud,snowMeter:{style:{setProperty(){}}},snowStatus:{},snowSmall:{},snowBig:{},snowHealth:{}};
  const document={getElementById:id=>nodes[id]};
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
  const big={},node={querySelectorAll:()=>buttons,classList:{toggle(){}},style:{setProperty(){}}};
  const document={getElementById:id=>id==='snowBig'?big:node};
  window.CampusStock={snow(stock){big.textContent=stock.big;}};
  class CustomEvent{constructor(type,{detail}){this.type=type;this.detail=detail;}}
  vm.runInNewContext(fs.readFileSync(require.resolve('../dist/snowfight.js'),'utf8'),{window,document,CustomEvent});
  const ui=window.CampusSnow.create({presence:{connected:true},blocked:()=>false,notify(){},send:k=>sent.push([...k])});
  const enter=zone=>ui.sync({main:{},arena:{zone},snow:{inventory:{small:0,big:1}}});
  enter('outside');ui.press('f');
  enter('warm');ui.press('f');
  assert.deepEqual(sent,[]);
  enter('arena');ui.press('f');
  assert.deepEqual(sent,[['f']]);
  assert.equal(big.textContent,1);
  ui.receive({type:'snow_approved',inventory:{small:0,big:0}});
  assert.equal(big.textContent,0);
  assert.equal(events.at(-1).type,'campus:snow-stock');
  assert.equal(events.at(-1).detail.big,0);
});

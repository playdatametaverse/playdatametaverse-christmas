const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {webcrypto} = require('node:crypto');

// Isolated element doubles. No browser, network or account is needed.
class Element {
  children = [];
  style = {setProperty(key,value) {this[key]=value;}};
  setPointerCapture() {}
  dataset = {};
  classList = {add(){}};
  append(child) { this.children.push(child); child.parentElement = this; }
  replaceChildren() { this.children = []; }
  setAttribute(name, value) { this[name] = String(value); }
  removeAttribute(name) { delete this[name]; }
  showModal() { this.open = true; }
  close() { this.open = false; }
  focus() {}
  contains(child) { return this.all().includes(child); }
  querySelector() { return null; }
  all() { return [this, ...this.children.flatMap(item => item.all())]; }
}
const flush = () => new Promise(resolve => setImmediate(resolve));
function setup(initial, game01, crypto=webcrypto, options={}) {
  const body = new Element(), viewport = new Element();
  const nodes = {campusGuideOpen:new Element()};
  const document = {body, createElement:tag => Object.assign(new Element(), {tag}),
    getElementById:id => nodes[id]};
  const window = Object.assign(new EventTarget(), {CampusKeyboard:{label:() => 'Q'}});
  let now = 0;
  const timers=new Set();
  const context=vm.createContext({document, window, crypto, Event, performance:{now:() => now},
    setTimeout(fn,ms){const task={fn,at:now+ms};timers.add(task);return task;},
    clearTimeout(task){timers.delete(task);}});
  vm.runInContext(fs.readFileSync(require.resolve('../dist/tutorial.js'), 'utf8'),context);
  let state = {shards:0, notes:0, snowballs:0, now:100, sites:{target:[100,100,75],'campus-guide-kkuwang':[500,500,60]},
    target:'target', ...initial};
  const replies = {}, calls = [], notices = [];
  const presence = {selfId:'a', connected:true, async command(action, data) {
    if (action==='navigate') {calls.push({op:action,...data}); return;}
    assert.equal(action, 'tutorial');
    calls.push(data);
    const change = replies[data.op];
    if (typeof change === 'function') return state=change(data,state);
    return state = {...state, ...change};
  }};
  const player = {x:100,y:100};
  const ui = window.CampusTutorial.create({viewport, canvas:new Element(), presence, player,
    game01, treeDialog:new Element(), entryPoint:options.entryPoint,
    worldToScreen:() => options.screen || ({x:400,y:200}), toast:message=>notices.push(message), isDialogOpen:() => ui.blocking});
  const tick = (ms,nearby=null) => {
    now += ms || 0;
    for(const task of timers) if(task.at<=now){timers.delete(task);task.fn();}
    return ui.update(nearby,'campus',900,600,ui.blocking);
  };
  const modal = body.children[0];
  const find = label => modal.all().find(el => el.textContent === label);
  const click = async label => {const b=find(label); assert.ok(b && !b.disabled, label); b.onclick(); await flush();};
  const open = async nearby => {ui.interact(tick(0,nearby)); await flush();};
  const escape = () => modal.oncancel({preventDefault(){}});
  tick();
  return {ui,calls,replies,open,click,escape,tick,modal,find,viewport,player,presence,window,notices};
}

test('첫 입장만 자동 이동하고 정지하면 상호작용을 돌려준다', async () => {
  const entryPoint={x:2156,y:869};
  const s=setup({step:'NOT_STARTED',sites:{target:[2156,869,75]}},null,webcrypto,{entryPoint});
  await flush();
  s.tick();
  s.ui.interact({id:'target'});
  s.tick(549);
  assert.deepEqual(s.calls.map(c=>c.op),['status']);
  s.tick(1);
  assert.deepEqual(s.calls[1],{op:'navigate',...entryPoint});
  Object.assign(s.player, entryPoint, {moving:true});
  assert.equal(s.tick(200),null);
  s.player.moving=false;
  assert.match(s.tick(10).name,/수현.*\[Q\]/);
  assert.equal(s.ui.entering,false);
  s.presence.selfId='new';
  s.tick();
  await flush();
  s.tick(600);
  assert.equal(s.ui.entering,false);
  assert.equal(s.calls.filter(c=>c.op==='navigate').length,1);
});

test('길을 찾지 못해도 자동 이동 제한이 풀리고 진행 중인 계정은 이동하지 않는다', async () => {
  const options={entryPoint:{x:2156,y:869}};
  for (const step of ['NOT_STARTED','MANAGER_TALK','COMPLETED']) {
    const s=setup({step},null,webcrypto,options);
    await flush();
    s.tick();s.tick(550);s.tick(2501);
    assert.equal(s.ui.entering,false);
    assert.equal(s.calls.filter(c=>c.op==='navigate').length,step==='NOT_STARTED'?1:0);
  }
});

test('꾸왕이 대화에서 구매로 바로 이어지고 화면 밖 목표만 화살표로 표시한다', async () => {
  const options={screen:{x:1200,y:300}};
  const s=setup({step:'MANAGER_TALK'},null,webcrypto,options);
  await flush();
  s.replies.guide={step:'GUIDE_TALK',shards:100};
  await s.open();
  assert.ok(s.modal.all().some(el=>el.textContent.includes('100개')));
  await s.click('확인');
  s.tick();
  const marker=s.viewport.all().find(el=>el.className==='ct-marker');
  assert.equal(marker.dataset.offscreen,'true');
  assert.equal(marker.children[0].style.transform,'rotate('+Math.PI/2+'rad)');
  options.screen.x=400;
  s.tick();
  assert.equal(marker.dataset.offscreen,'false');
  assert.equal(marker.children[0].textContent,'!');
  await s.open();
  assert.deepEqual(s.calls.map(c=>c.op),['status','guide','market']);
  assert.ok(s.find('구매'));
});

test('튜토리얼 마켓에서는 큰 눈덩이 두 옵션을 표시하고 쪽지만 구매한다', async () => {
  const s=setup({step:'GAME01_DONE',shards:100});
  await flush();
  await s.open();
  for (const label of ['큰 눈덩이 1개 · 12조각','큰 눈덩이 5개 · 50조각']) {
    assert.equal(s.find(label).disabled,true);
  }
  s.replies.buy={step:'NOTE_BOUGHT',notes:1,shards:0};
  await s.click('구매');
  assert.equal(s.calls.filter(c=>c.op==='buy').length,1);
  assert.equal(s.modal.open,false);
});

test('완료창에는 현재 보유량 대신 확정된 첫 등록 지급량을 표시한다', async () => {
  for(const qty of [0,20,50]){
    const s=setup({step:'NOTE_BOUGHT',notes:1});
    await flush();
    const id=webcrypto.randomUUID();
    s.replies.status={step:'COMPLETED',registrationRequestId:id,rewardPending:false,
      rewardSnowballs:qty,snowballs:999,shards:100};
    s.window.dispatchEvent(Object.assign(new Event('wish-tree:completed'),{detail:{request_uuid:id}}));
    await flush();
    assert.ok(s.find('100조각 · 작은 눈덩이 '+qty+'개'));
    await s.click('자유 플레이 시작');
    assert.equal(s.ui.blocking,false);
  }
});

test('지급 대기는 완료를 막지 않고 정산 전에는 예상 수량을 표시하지 않는다',async()=>{
  const s=setup({step:'NOTE_BOUGHT',notes:1});
  await flush();
  const id=webcrypto.randomUUID();
  let confirm;
  s.replies.status={step:'COMPLETED',registrationRequestId:id,rewardPending:true};
  s.replies.settle=(_,state)=>new Promise(resolve=>{
    confirm=()=>resolve({...state,rewardPending:false,rewardSnowballs:0});
  });
  s.window.dispatchEvent(Object.assign(new Event('wish-tree:completed'),{detail:{request_uuid:id}}));
  await flush();
  assert.ok(s.find('보상 지급 대기'));
  assert.ok(!s.modal.all().some(el=>el.textContent?.includes('눈덩이')));
  await s.click('자유 플레이 시작');
  confirm();
  await flush();
  assert.deepEqual(s.notices,['완료 보상 지급 · 100조각 · 작은 눈덩이 0개']);
});

test('configured prompt, first interaction, Escape and reconnect', async () => {
  const s = setup({step:'NOT_STARTED'});
  await flush();
  assert.match(s.tick().name, /\[Q\]/);
  assert.ok(s.viewport.all().some(e=>e.textContent==='수현 매니저님에게 말 걸기'));
  s.replies.manager = {step:'MANAGER_TALK'};
  await s.open();
  assert.ok(s.find('수현 매니저님'));
  assert.equal(s.tick(), null);
  s.escape();
  assert.match(s.tick().name, /꾸왕이/);
  s.presence.selfId = 'b';
  s.tick();
  await flush();
  assert.deepEqual(s.calls.map(c=>c.op), ['status','manager','status']);
});

test('replacement game can drive the tutorial without the prototype board', async () => {
  const events=[];
  let hooks;
  const game01={
    prepare:()=>({ticket:'other-game'}),
    mount(host,options) {
      hooks=options;
      return {tick(){},acceptFirst(ms){events.push(ms);},requestExit(){},destroy(){events.push('destroy');}};
    },
  };
  const s=setup({step:'MARKET_INTRO'},game01);
  await flush();
  s.replies.start={round:{id:'second',until:null}};
  s.replies.swap={round:{id:'second',until:130}};
  s.replies.finish={round:null,step:'GAME01_DONE',shards:100};
  assert.equal(s.window.CampusTutorialGame01, undefined);
  assert.equal(s.tick(0,{id:'arcade-1'}),null);
  await s.open({id:'target'});
  await s.click('게임 시작');
  assert.equal(s.calls.at(-1).ticket,'other-game');
  hooks.firstSwap([5,6]);
  await flush();
  assert.equal(s.calls.at(-1).roundId,'second');
  hooks.finish(750);
  await flush();
  assert.deepEqual(events,[30000,'destroy']);
  assert.ok(s.find('튜토리얼 보상 +100조각'));
});

test('market retries the same transaction and draft survives closing until registration', async () => {
  const s = setup({step:'GAME01_DONE',shards:100});
  await flush();
  s.replies.buy = () => {
    s.replies.buy = {step:'NOTE_BOUGHT',notes:1,shards:0};
    throw Error('lost response');
  };
  await s.open();
  await s.click('구매');
  assert.equal(s.calls.at(-1).id, s.calls.at(-2).id);
  await s.open();
  await s.click('쪽지 작성하기');
  assert.ok(s.find('보내기').disabled);
  const input = () => s.modal.all().find(b => b.tag==='textarea');
  input().value='가'.repeat(51);
  input().oninput();
  assert.equal(input().value.length,50);
  input().value='    ';
  input().oninput();
  assert.ok(s.find('보내기').disabled);
  input().value='새해 소원';
  input().oninput();
  const nick = s.modal.all().find(b => b.tag==='input');
  nick.value='👨‍👩‍👧‍👦'.repeat(7);
  nick.oninput({});
  assert.equal(nick.value, '👨‍👩‍👧‍👦'.repeat(6));
  s.modal.getBoundingClientRect=()=>({left:100,top:100,right:500,bottom:500});
  s.modal.onclick({target:s.modal,clientX:10,clientY:200});
  assert.equal(s.modal.open,false);
  await s.open();
  await s.click('쪽지 작성하기');
  assert.equal(input().value, '새해 소원');
  s.replies.send = {step:'COMPLETED',rewardPending:true,target:null};
  s.replies.settle = {rewardPending:false,notes:0,shards:100,snowballs:50,rewardSnowballs:50};
  await s.click('보내기');
  assert.equal(s.calls.at(-2).body, '새해 소원');
  await s.click('자유 플레이 시작');
  assert.equal(s.modal.open, false);
});

test('first hint survives nearby entrance and there is only one interaction prompt', async () => {
  const s=setup({step:'NOT_STARTED'});
  await flush();
  s.player.x=300;
  assert.ok(s.tick(0,{type:'sliding-door'}).tutorialHint);
  assert.ok(s.viewport.all().some(e=>e.textContent?.includes('로 가까이 가세요')&&!e.hidden));
  s.player.x=100;
  assert.ok(s.tick().tutorialHint);
});

test('study desks, rankings and other cabinets stay locked only during the tutorial', async () => {
  const s=setup({step:'GUIDE_TALK'});
  const objects=[
    {id:'SQL-desk-0',action:'study_desk'},
    {id:'SQL-board',action:'study_rank'},
    {id:'arcade-2',type:'winter-arcade'},
  ];
  await flush();
  s.player.x=300;
  for(const item of objects){
    assert.equal(s.tick(0,item),null);
    assert.equal(s.ui.interact(item),true);
    assert.equal(s.notices.at(-1),'튜토리얼 완료 후 이용 가능');
  }
  assert.deepEqual(s.calls.map(c=>c.op),['status']);
  s.replies.status={step:'COMPLETED',target:null};
  s.presence.selfId='reconnected';
  s.tick();
  await flush();
  for(const item of objects){
    assert.equal(s.tick(0,item),item);
    assert.equal(s.ui.interact(item),false);
  }
});

test('pending reward notice waits for the map and is acknowledged once', async () => {
  const s=setup({step:'COMPLETED',target:null,rewardNotice:true,rewardSnowballs:20,snowballs:999});
  await flush();
  s.ui.update(null,'campus',900,600,true);
  assert.equal(s.notices.length,0);
  s.replies.notice_seen={rewardNotice:false};
  s.tick();
  await flush();
  s.tick();
  assert.equal(s.notices.length,1);
  assert.match(s.notices[0],/100조각.*작은 눈덩이 20개/);
  assert.equal(s.calls.filter(c=>c.op==='notice_seen').length,1);
});

test('status recovery releases both the retry and logout confirmation dialogs', async () => {
  for (const step of ['MARKET_INTRO','COMPLETED']) {
    const s=setup({step});
    await flush();
    s.replies.status=()=>{throw Error('offline');};
    s.presence.selfId='new';
    s.tick();
    await flush();
    assert.ok(s.find('재시도') && s.ui.blocking);
    s.replies.status={step,round:null,panel:null};
    if (step==='COMPLETED') {
      await s.click('로그아웃');
      await s.click('돌아가기');
    } else await s.click('재시도');
    assert.equal(s.ui.blocking,false);
    assert.equal(s.modal.open,false);
    s.tick();
    assert.equal(s.viewport.dataset.tutorialActive,String(step!=='COMPLETED'));
  }
});

async function submitWithLostReplies(s) {
  await flush();
  await s.open();
  await s.click('쪽지 작성하기');
  const body=s.modal.all().find(el=>el.tag==='textarea');
  body.value='새해 소원';
  body.oninput();
  s.replies.send=()=>{throw Error('lost response');};
  await s.click('보내기');
  const sent=s.calls.filter(c=>c.op==='send');
  assert.equal(sent.length,2);
  assert.equal(sent[0].id,sent[1].id);
  return sent[0].id;
}

test('recovered registration shows completion once, including after a status retry', async () => {
  for (const retry of [false,true]) {
    const s=setup({step:'NOTE_BOUGHT',notes:1});
    await flush();
    const done={step:'COMPLETED',target:null,panel:null,notes:0,rewardPending:!retry};
    s.replies.status=retry ? ()=>{throw Error('offline');} : done;
    s.replies.settle={rewardPending:false,shards:100,snowballs:50,rewardSnowballs:50};
    const id=await submitWithLostReplies(s);
    if (retry) {
      s.replies.status={...done,registrationId:id};
      await s.click('재시도');
    }
    assert.ok(s.find('튜토리얼 완료!'));
    await s.click('자유 플레이 시작');
    s.replies.status={...done,rewardPending:false};
    s.presence.selfId='next';
    s.tick();
    await flush();
    assert.equal(s.ui.blocking,false);
    assert.equal(s.calls.filter(c=>c.op==='settle').length,retry?0:1);
  }
});

test('a registration not confirmed by the server preserves the draft', async () => {
  const s=setup({step:'NOTE_BOUGHT',notes:1});
  await flush();
  s.replies.status={step:'NOTE_BOUGHT',panel:'write',notes:1};
  await submitWithLostReplies(s);
  assert.equal(s.modal.all().find(el=>el.tag==='textarea').value,'새해 소원');
  assert.ok(!s.find('튜토리얼 완료!'));
  assert.ok(!s.calls.some(c=>c.op==='settle'));
});

test('integration recovery matches the request even when the DB assigns its own registration ID', async () => {
  const s=setup({step:'NOTE_BOUGHT',notes:1});
  s.replies.status=(_,state)=>{
    const send=s.calls.find(c=>c.op==='send');
    return {...state,step:'COMPLETED',target:null,panel:null,notes:0,rewardPending:false,
      registrationRequestId:send.id,registrationId:'db-registration-782'};
  };
  await submitWithLostReplies(s);
  assert.ok(s.find('튜토리얼 완료!'));
});


test('all requests use UUIDv4 on secure and LAN origins, retries keep the same ID', async () => {
  for(const crypto of [webcrypto,{getRandomValues:bytes=>webcrypto.getRandomValues(bytes)}]) {
    const s=setup({step:'GAME01_DONE',shards:100},undefined,crypto);
    await flush();
    s.replies.buy=()=>{throw Error('lost');};
    await s.open();
    await s.click('구매');
    const ids=s.calls.filter(c=>c.op==='buy').map(c=>c.id);
    assert.equal(ids.length,2);
    assert.equal(ids[0],ids[1]);
    assert.ok(s.calls.every(c=>/^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/.test(c.id)));
    assert.notEqual(s.calls[0].id,ids[0]);
  }
});

test('PR 26 completion is confirmed by status, then shown once after the tree closes', async () => {
  const s=setup({step:'NOTE_BOUGHT',notes:1});
  await flush();
  let opened;
  const tree=s.window.CampusWishTree={open(dialog){opened=dialog;this.blocking=true;}};
  await s.open();
  assert.ok(opened);
  assert.equal(s.modal.open,undefined);
  const id=webcrypto.randomUUID();
  const notify=()=>s.window.dispatchEvent(Object.assign(new Event('wish-tree:completed'),
    {detail:{request_uuid:id,reward_status:'DONE'}}));
  notify();
  await flush();
  assert.equal(s.viewport.dataset.tutorialActive,'true');
  assert.ok(!s.find('튜토리얼 완료!'));
  s.replies.status={step:'COMPLETED',registrationRequestId:id,notes:0,target:null,rewardPending:false};
  notify();notify();
  await flush();
  assert.equal(s.viewport.dataset.tutorialActive,'false');
  assert.ok(!s.find('튜토리얼 완료!'));
  tree.blocking=false;
  s.tick();
  await s.click('자유 플레이 시작');
  notify();s.tick();
  assert.equal(s.ui.blocking,false);
  assert.equal(s.calls.filter(c=>c.op==='status').length,3);
  assert.ok(!s.calls.some(c=>['send','settle'].includes(c.op)));
});

test('a delayed reshuffle confirmation cannot swallow the final score',async()=>{
  let hooks,confirm;
  const game={prepare:()=>({}),mount(host,opts){
    hooks=opts;
    return {destroy(){},tick(){},acceptFirst(){},syncTime(){}};
  }};
  const s=setup({step:'MARKET_INTRO'},game);
  await flush();
  s.replies.start={round:{id:'match',until:null}};
  s.replies.swap={round:{id:'match',until:130}};
  s.replies.finish={step:'GAME01_DONE',round:null,shards:100};
  await s.open({id:'target'});
  await s.click('게임 시작');
  await hooks.firstSwap([0,1]);
  s.replies.reshuffle=(_,state)=>new Promise(resolve=>{confirm=()=>resolve(state);});
  const reshuffling=hooks.reshuffle();
  hooks.finish(900);
  assert.equal(s.calls.at(-1).op,'reshuffle');
  confirm();
  await reshuffling;
  assert.equal(s.calls.at(-1).op,'finish');
  assert.equal(s.calls.at(-1).score,900);
  assert.ok(s.find('30초 완주!'));
});

test('대기 판은 다시 시작하지 않고 정산 결과만 조회한 뒤 표시한 결과를 확인한다', async () => {
  const s=setup({step:'MARKET_INTRO',waiting:['GAME_REWARD']});
  await flush();
  assert.ok(s.find('처리 결과 확인 중'));
  assert.equal(s.tick(4999),null);
  assert.deepEqual(s.calls.map(c=>c.op),['status']);
  const id=webcrypto.randomUUID();
  s.replies.status={step:'GAME01_DONE',waiting:[],shards:100,
    notices:[{kind:'GAME_REWARD',id,status:'DONE'}]};
  s.tick(1);
  await flush();
  assert.equal(s.modal.open,false);
  assert.deepEqual(s.calls.map(c=>c.op),['status','status','notice_seen']);
  assert.equal(s.calls.at(-1).receipts[0].id,id);
  assert.match(s.notices[0],/게임 보상 지급 완료/);
  assert.match(s.tick().name,/기프트 마켓/);
});

test('트리 작성 버튼은 외부 화면을 중복 개설하지 않고 작성 시도만 전달한다', async () => {
  const s=setup({step:'NOTE_BOUGHT'});
  await flush();
  s.window.CampusWishTree={open(){}};
  s.replies.tree={panel:'tree'};
  s.replies.write={panel:'write'};
  await s.open();
  s.window.dispatchEvent(new Event('wish-tree:write'));
  await flush();
  assert.deepEqual(s.calls.map(c=>c.op),['status','tree','write']);
  assert.ok(!s.modal.open);
});

test('공통 소원트리 완료창은 한 번만 열리고 서버 확정 후 자유 플레이로 전환된다',async()=>{
  const s=setup({step:'NOTE_BOUGHT',notes:1});
  const tree=s.window.CampusWishTree={open(){this.blocking=true;},showsCompletion:true};
  await flush();
  s.replies.tree={panel:'tree'};
  s.replies.write={panel:'write'};
  await s.open();
  for(let i=0;i<2;i++){
    s.window.dispatchEvent(new Event('wish-tree:write'));
    await flush();
  }
  const id=webcrypto.randomUUID();
  s.replies.status={step:'COMPLETED',target:null,registrationRequestId:id,notes:0};
  s.window.dispatchEvent(Object.assign(new Event('wish-tree:completed'),{detail:{request_uuid:id}}));
  await flush();
  const gift=s.viewport.all().find(el=>el.className==='ct-gift');
  s.tick();
  assert.equal(gift.hidden,true);
  tree.blocking=false;
  s.ui.treeClosed();
  s.tick();
  assert.equal(gift.hidden,false);
  assert.equal(s.ui.blocking,false);
  assert.match(gift.all().map(el=>el.textContent).join(''),/꾸왕이편지 5통을 보내면특별한 선물을 받으실 수 있어요!/);
  s.tick(4999);
  assert.equal(gift.hidden,false);
  s.tick(1);
  assert.equal(gift.hidden,true);
  s.tick();
  assert.equal(gift.hidden,true);
  assert.equal(s.calls.filter(c=>c.op==='write').length,2);
  assert.equal(s.viewport.dataset.tutorialActive,'false');
  assert.ok(!s.modal.open);
  assert.ok(!s.calls.some(c=>c.op==='send'));
});

test('첫 교환 전 마감 시 진행 중인 판 번호로 종료를 요청한다',async()=>{
  const s=setup({step:'MARKET_INTRO',closesAt:101,round:{id:'abc',until:null}},
    {mount(){return {tick(){},destroy(){}};}});
  await flush();
  s.replies.quit={round:null,now:101};
  s.tick(1000);
  await flush();
  assert.equal(s.calls.at(-1).op,'quit');
  assert.equal(s.calls.at(-1).roundId,'abc');
  assert.ok(s.find('운영이 마감되었어요.'));
});

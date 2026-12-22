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
  querySelector() { return null; }
  all() { return [this, ...this.children.flatMap(item => item.all())]; }
}
const flush = () => new Promise(resolve => setImmediate(resolve));
function setup(initial, game01) {
  const body = new Element(), viewport = new Element(), toolbar = new Element();
  const nodes = {campusNavToggle:new Element(), campusGuideOpen:new Element()};
  toolbar.append(nodes.campusNavToggle);
  const document = {body, createElement:tag => Object.assign(new Element(), {tag}),
    getElementById:id => nodes[id]};
  const window = {dispatchEvent(){}, CampusKeyboard:{label:() => 'Q'}};
  let now = 0;
  const context=vm.createContext({document, window, crypto:webcrypto, Event, performance:{now:() => now}});
  vm.runInContext(fs.readFileSync(require.resolve('../dist/tutorial.js'), 'utf8'),context);
  let state = {shards:0, notes:0, snowballs:0, reserve:0, now:100, sites:{target:[100,100,75]},
    target:'target', ...initial};
  const replies = {}, calls = [], notices = [];
  const presence = {selfId:'a', connected:true, async command(action, data) {
    assert.equal(action, 'tutorial');
    calls.push(data);
    const change = replies[data.op];
    if (typeof change === 'function') return state=change(data,state);
    return state = {...state, ...change};
  }};
  const player = {x:100,y:100};
  const ui = window.CampusTutorial.create({viewport, canvas:new Element(), presence, player,
    game01,
    worldToScreen:() => ({x:400,y:200}), toast:message=>notices.push(message), isDialogOpen:() => ui.blocking});
  const tick = (ms,nearby=null) => {now += ms || 0; return ui.update(nearby,'campus',900,600,ui.blocking);};
  const modal = body.children[0];
  const find = label => modal.all().find(el => el.textContent === label);
  const click = async label => {const b=find(label); assert.ok(b && !b.disabled, label); b.onclick(); await flush();};
  const open = async nearby => {ui.interact(tick(0,nearby)); await flush();};
  const escape = () => modal.oncancel({preventDefault(){}});
  tick();
  return {ui,calls,replies,open,click,escape,tick,modal,find,viewport,player,presence,window,notices};
}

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
  s.replies.settle = {rewardPending:false,notes:0,shards:100,snowballs:50};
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

test('snow arena guide is cancellable, and approval does not trigger movement', async () => {
  const s=setup({step:'COMPLETED',target:null});
  await flush();
  const calls=[];
  s.presence.command=async (op,data)=>calls.push([op,data.accept]);
  s.ui.arenaEvent();
  s.tick();
  assert.ok(s.find('입장하기'));
  s.escape();
  await flush();
  assert.equal(s.modal.open,false);
  s.ui.arenaEvent();
  s.tick();
  await s.click('입장하기');
  assert.equal(s.modal.open,false);
  assert.deepEqual(calls,[['tutorial_arena',false],['tutorial_arena',true]]);
});

test('pending reward notice waits for the map and is acknowledged once', async () => {
  const s=setup({step:'COMPLETED',target:null,rewardNotice:true});
  await flush();
  s.ui.update(null,'campus',900,600,true);
  assert.equal(s.notices.length,0);
  s.replies.notice_seen={rewardNotice:false};
  s.tick();
  await flush();
  s.tick();
  assert.equal(s.notices.length,1);
  assert.match(s.notices[0],/100조각.*50개/);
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

test('arena decision retries lost acknowledgement without another movement', async () => {
  for (const accept of [true,false]) {
    const s=setup({step:'COMPLETED',target:null});
    await flush();
    const replies=[];
    s.presence.command=async (op,data)=>{
      assert.equal(op,'tutorial_arena');
      replies.push(data.accept);
      if (replies.length===1) throw Error('lost response');
      return {accepted:accept};
    };
    s.ui.arenaEvent();
    s.tick();
    if (accept) await s.click('입장하기');
    else {s.escape(); await flush();}
    assert.deepEqual(replies,[accept,accept]);
    assert.equal(s.ui.blocking,false);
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
    s.replies.settle={rewardPending:false,shards:100,snowballs:50};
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

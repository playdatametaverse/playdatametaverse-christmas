const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../dist/gift-market.js'),'utf8');
const market=(balance,note,big)=>({balance,snow:{small:0,big,reserve:0},products:[
  {product_code:'NOTE',name:'쪽지',unit:'장',unit_qty:1,price:100,limit:100,held:note},
  {product_code:'BIG_SNOWBALL',name:'큰 눈덩이',unit:'개',unit_qty:5,price:50,limit:25,held:big}]});
const sale=(id,state)=>({order:{request_uuid:id,product_code:'NOTE',unit_qty:1,status:'SUCCEEDED'},...state});
const settle=()=>new Promise(resolve=>setTimeout(resolve,20));
async function waitForRelease(view){
  for(let attempt=0;attempt<50 && view.stored['campus:market-request'];attempt++)await settle();
  assert.equal(view.stored['campus:market-request'],undefined);
}

function page(answer,stored={}){
  const node=()=>({children:[],contains:()=>true,focus(){},textContent:'',disabled:false,open:false,setAttribute(){},append(...rows){this.children.push(...rows);},
    showModal(){this.open=true;},close(){this.open=false;}});
  const ids=Object.fromEntries(['marketDialog','marketProducts','marketStatus','marketClose','stockNote',
    'winterMenu','stockBar','stockGain','mapWalletBalance','snowSmall','snowBig','smallStock','reserveHint'].map(id=>[id,node()]));
  const held={NOTE:ids.stockNote,BIG_SNOWBALL:ids.snowBig};
  const calls=[],handlers={},window={addEventListener(type,run){handlers[type]=run;},dispatchEvent(){}};
  const stock=fs.readFileSync(path.join(__dirname,'../dist/point-wallet.js'),'utf8');
  vm.runInNewContext(stock+'\n'+source,{window,crypto,queueMicrotask,AbortController,CustomEvent:class{},clearTimeout,setTimeout:(run,ms)=>setTimeout(run,ms===2000?0:ms).unref(),
    MutationObserver:class {observe(){}},
    document:{cookie:'campus_csrftoken=t',getElementById:id=>ids[id],createElement:node,addEventListener(){},querySelector(){return null;}},
    sessionStorage:{getItem:key=>stored[key]??null,setItem:(key,value)=>{stored[key]=value;},removeItem:key=>{delete stored[key];}},
    fetch:async(url,options)=>{const call={path:url.replace('/api/christmas/market/',''),method:options.method,headers:options.headers,body:options.body&&JSON.parse(options.body)};
      calls.push(call);const [status,data]=await answer(call,calls);return {status,json:async()=>data};}});
  const cards=()=>ids.marketProducts.children.map(({children})=>({button:children[4],reason:children[5].textContent}));
  handlers['campus:ready']();
  return {calls,cards,held,ids,stored,window,handlers};
}

test('cards explain why a product cannot be bought',async()=>{
  for(const [state,reasons] of [[market(97,0,20),['조각 3개 부족','']],[market(500,100,21),['보유 한도 도달','큰 눈덩이 4개 더 보유 가능']]]){
    const view=page(async()=>[200,state]);await settle();
    assert.deepEqual(view.cards().map(card=>card.reason),reasons);
    assert.deepEqual(view.cards().map(card=>card.button.disabled),reasons.map(Boolean));
  }
});
test('a double click sends one purchase and updates the counts',async()=>{
  const view=page(async call=>call.method==='POST'?[201,sale(call.body.request_uuid,market(100,1,0))]:[200,market(200,0,0)]);await settle();
  const {button}=view.cards()[0];button.onclick();button.onclick();
  assert.ok(view.cards().every(card=>card.button.disabled));await settle();
  assert.equal(view.calls.filter(call=>call.method==='POST').length,1);
  assert.equal(view.held.NOTE.textContent,'1');assert.equal(view.ids.marketStatus.textContent,'쪽지 1장 구매 완료');
  assert.deepEqual(view.stored,{});assert.ok(!button.disabled);
});
test('a lost answer stays locked until the same order is found',async()=>{
  let found=false;
  const view=page(async call=>{
    if(call.method==='POST')throw new Error('connection lost');
    if(call.path==='')return [200,market(200,0,0)];
    if(!found)throw new Error('offline');
    return [200,sale(call.path.split('/')[1],market(100,1,0))];
  });await settle();
  view.cards()[0].button.onclick();await settle();
  assert.ok(view.cards().every(card=>card.button.disabled));assert.equal(Object.keys(view.stored).length,1);
  view.ids.marketDialog.close();await view.window.CampusMarket.open();assert.equal(view.ids.marketStatus.textContent,'구매 결과 확인 중이에요…');
  const id=Object.values(view.stored)[0];found=true;await settle();
  assert.equal(view.held.NOTE.textContent,'1');assert.deepEqual(view.stored,{});
  assert.ok(view.calls.filter(call=>call.path.startsWith('orders/')&&call.method==='GET').every(call=>call.path===`orders/${id}/`));
  assert.equal(view.calls.filter(call=>call.method==='POST').length,1);
});
test('a purchase that never arrived is released, also after a reload',async()=>{
  const view=page(async call=>call.path===''?[200,market(200,0,0)]:[404,{error:'order_not_found'}],{'campus:market-request':'old'});await settle();
  await waitForRelease(view);
  assert.equal(view.calls.filter(call=>call.path==='orders/old/').length,5);
  assert.deepEqual(view.stored,{});assert.ok(!view.cards()[0].button.disabled);
});
test('a slow older read cannot overwrite the counts after a purchase',async()=>{
  let reads=0,release;
  const view=page(async call=>{
    if(call.method==='POST')return [201,sale(call.body.request_uuid,market(100,1,0))];
    if(++reads===1)return [200,market(200,0,0)];
    await new Promise(resolve=>{release=resolve;});return [200,market(200,0,0)];
  });await settle();
  view.window.CampusMarket.open();view.cards()[0].button.onclick();await settle();release();await settle();
  assert.equal(view.held.NOTE.textContent,'1');
});
test('a gateway error is not taken as a failed purchase',async()=>{
  let sent;
  const view=page(async call=>{
    if(call.method==='POST'){sent=call.body.request_uuid;return [502,{error:'bad_gateway'}];}
    return [200,call.path===''?market(200,0,0):sale(sent,market(100,1,0))];
  });await settle();
  view.cards()[0].button.onclick();assert.ok(view.cards()[0].button.disabled);await settle();
  assert.equal(view.held.NOTE.textContent,'1');assert.equal(view.ids.marketStatus.textContent,'쪽지 1장 구매 완료');
});
test('trying again after an unanswered purchase reuses its number, a new purchase does not',async()=>{
  let lost=true;const sent=[];
  const view=page(async call=>{
    if(call.method==='POST'){sent.push(call.body.request_uuid);if(lost)throw new Error('timeout');return [200,sale(call.body.request_uuid,market(300,1,0))];}
    return call.path===''?[200,market(400,0,0)]:[404,{error:'order_not_found'}];
  });await settle();
  const {button}=view.cards()[0];
  button.onclick();await waitForRelease(view);assert.ok(!button.disabled);
  lost=false;button.onclick();await settle();button.onclick();await settle();
  assert.equal(sent[1],sent[0]);assert.notEqual(sent[2],sent[0]);
});
test('a lifted freeze loads the counts',async()=>{
  let frozen=true;const paused=page(async()=>frozen?[423,{error:'강의 중'}]:[200,market(200,3,0)]);await settle();
  frozen=false;paused.handlers['campus:freeze']({detail:{blocking:false}});await settle();assert.equal(paused.held.NOTE.textContent,'3');
});
test('a missing event is reported at once',async()=>{
  const view=page(async call=>call.method==='POST'?[503,{error:'event_not_configured',message:'이벤트가 설정되지 않았습니다.'}]:[200,market(200,0,0)]);await settle();
  view.cards()[0].button.onclick();await settle();
  assert.equal(view.ids.marketStatus.textContent,'이벤트가 설정되지 않았습니다.');assert.ok(!view.cards()[0].button.disabled);
});
test('a purchase carries the CSRF token and an expired login releases the lock',async()=>{
  const view=page(async call=>call.method==='POST'?[401,{error:'authentication_required',message:'다시 로그인해 주세요.'}]:[200,market(200,0,0)]);await settle();
  view.cards()[0].button.onclick();await settle();
  assert.equal(view.calls.find(call=>call.method==='POST').headers['X-CSRFToken'],'t');
  assert.equal(view.ids.marketStatus.textContent,'다시 로그인해 주세요.');assert.deepEqual(view.stored,{});
});
test('a lecture pause closes the window and an ending session stops the lookups',async()=>{
  const view=page(async call=>{if(call.path==='')return [200,market(200,0,0)];throw new Error('offline');});await settle();
  await view.window.CampusMarket.open();view.handlers['campus:freeze']({detail:{blocking:true}});assert.ok(!view.ids.marketDialog.open);
  view.cards()[0].button.onclick();await settle();view.window.CampusSession={ending:true};await settle();
  const sent=view.calls.length;await settle();assert.equal(view.calls.length,sent);assert.equal(Object.keys(view.stored).length,1);
});

test('큰 눈덩이 구매 후 재고를 동기화하고 발사 후에는 추가 조회 없이 잔량을 표시한다',async()=>{
  const view=page(async call=>call.method==='POST'?
    [201,{order:{status:'SUCCEEDED',product_code:'BIG_SNOWBALL',unit_qty:5},...market(50,0,5)}]:[200,market(100,0,0)]);
  const commands=[];
  view.window.CampusApp={toast(){},presence:{command:async name=>commands.push(name)}};
  await settle();
  view.cards()[1].button.onclick();await settle();
  assert.deepEqual(commands,['snow_inventory']);
  assert.equal(view.held.BIG_SNOWBALL.textContent,'5');
  view.window.CampusStock.snow({big:4});
  view.handlers['campus:snow-stock']({detail:{big:4}});
  assert.equal(view.held.BIG_SNOWBALL.textContent,'4');
  assert.equal(view.calls.length,2);
});

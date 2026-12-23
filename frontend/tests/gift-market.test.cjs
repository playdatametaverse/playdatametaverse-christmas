const {test:run}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const test=(name,check)=>run(name,{timeout:10000},check); // A purchase that never settles fails instead of hanging.
const source=fs.readFileSync(path.join(__dirname,'../dist/gift-market.js'),'utf8');
const market=(balance,note,big)=>({balance,products:[
  {product_code:'NOTE',name:'쪽지',unit:'장',options:[{unit_qty:1,price:100}],limit:100,held:note},
  {product_code:'BIG_SNOWBALL',name:'큰 눈덩이',unit:'개',options:[{unit_qty:1,price:12},{unit_qty:5,price:50}],limit:25,held:big}]});
const sale=(id,state)=>({order:{request_uuid:id,product_code:'NOTE',unit_qty:1,status:'SUCCEEDED'},...state});
// Counted turns instead of milliseconds, so a slow machine still finishes all five lookups.
const settle=async()=>{for(let turn=0;turn<100;turn++)await new Promise(resolve=>setImmediate(resolve));};

function page(answer,stored={}){
  const node=()=>({children:[],contains:()=>true,focus(){},textContent:'',disabled:false,open:false,setAttribute(){},append(...rows){this.children.push(...rows);},
    showModal(){this.open=true;},close(){this.open=false;}});
  const ids={marketDialog:node(),marketProducts:node(),marketStatus:node(),marketClose:node()},held={}; // What the top bar was last told to show.
  const calls=[],handlers={},window={addEventListener(type,run){handlers[type]=run;},dispatchEvent(){},
    CampusStock:{market(data){for(const item of data.products)held[item.product_code]=item.held+item.unit;}}};
  vm.runInNewContext(source,{window,crypto,AbortController,CustomEvent:class{},clearTimeout,queueMicrotask,
    setTimeout:(run,ms)=>ms===2000?setImmediate(run).unref():setTimeout(run,ms).unref(),
    document:{cookie:'campus_csrftoken=t',addEventListener(){},getElementById:id=>ids[id],createElement:node},
    sessionStorage:{getItem:key=>stored[key]??null,setItem:(key,value)=>{stored[key]=value;},removeItem:key=>{delete stored[key];}},
    fetch:async(url,options)=>{const call={path:url.replace('/api/christmas/market/',''),method:options.method,headers:options.headers,body:options.body&&JSON.parse(options.body)};
      calls.push(call);const [status,data]=await answer(call,calls);return {status,json:async()=>data};}});
  const offers=()=>ids.marketProducts.children.flatMap(card=>card.children[3].children).map(({children})=>({button:children[0],reason:children[1].textContent})); // Note, one big snowball, five.
  handlers['campus:ready']();
  return {calls,offers,held,ids,stored,window,handlers};
}

test('cards explain why a product cannot be bought',async()=>{
  for(const [state,reasons] of [[market(97,0,20),['조각 3개 부족','','']],[market(500,100,21),['보유 한도 도달','','큰 눈덩이 4개 더 보유 가능']],
    [market(100,0,24),['','','큰 눈덩이 1개 더 보유 가능']],[market(40,0,25),['조각 60개 부족','보유 한도 도달','보유 한도 도달']],[market(40,0,21),['조각 60개 부족','','큰 눈덩이 4개 더 보유 가능']],
    [market(11,0,0),['조각 89개 부족','조각 1개 부족','조각 39개 부족']],[market(12,0,0),['조각 88개 부족','','조각 38개 부족']],
    [market(49,0,0),['조각 51개 부족','','조각 1개 부족']],[market(50,0,0),['조각 50개 부족','','']]]){
    const view=page(async()=>[200,state]);await settle();
    assert.deepEqual(view.offers().map(offer=>offer.reason),reasons);
    assert.deepEqual(view.offers().map(offer=>offer.button.disabled),reasons.map(Boolean));
  }
});
test('a double click sends one purchase and updates the counts',async()=>{
  const view=page(async call=>call.method==='POST'?[201,sale(call.body.request_uuid,market(100,1,0))]:[200,market(200,0,0)]);await settle();
  const {button}=view.offers()[0];button.onclick();button.onclick();
  assert.ok(view.offers().every(offer=>offer.button.disabled));
  assert.deepEqual(view.offers().map(offer=>offer.button.textContent),['구매 중…','1개 · 12조각','5개 · 50조각']);await settle();
  assert.equal(view.calls.filter(call=>call.method==='POST').length,1);assert.equal(button.textContent,'1장 · 100조각');
  assert.equal(view.held.NOTE,'1장');assert.equal(view.ids.marketStatus.textContent,'쪽지 1장 구매 완료');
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
  view.offers()[0].button.onclick();await settle();
  assert.ok(view.offers().every(offer=>offer.button.disabled));assert.equal(view.offers()[0].button.textContent,'구매 중…');assert.equal(Object.keys(view.stored).length,1);
  view.ids.marketDialog.close();await view.window.CampusMarket.open();assert.equal(view.ids.marketStatus.textContent,'구매 결과 확인 중이에요…');
  const id=Object.values(view.stored)[0];found=true;await settle();
  assert.equal(view.held.NOTE,'1장');assert.deepEqual(view.stored,{});
  assert.ok(view.calls.filter(call=>call.path.startsWith('orders/')&&call.method==='GET').every(call=>call.path===`orders/${id}/`));
  assert.equal(view.calls.filter(call=>call.method==='POST').length,1);
});
test('a purchase that never arrived is released, also after a reload',async()=>{
  const view=page(async call=>call.path===''?[200,market(200,0,0)]:[404,{error:'order_not_found'}],{'campus:market-request':'old'});await settle();
  assert.equal(view.calls.filter(call=>call.path==='orders/old/').length,5);
  assert.deepEqual(view.stored,{});assert.ok(!view.offers()[0].button.disabled);
});
test('a slow older read cannot overwrite the counts after a purchase',async()=>{
  let reads=0,release;
  const view=page(async call=>{
    if(call.method==='POST')return [201,sale(call.body.request_uuid,market(100,1,0))];
    if(++reads===1)return [200,market(200,0,0)];
    await new Promise(resolve=>{release=resolve;});return [200,market(200,0,0)];
  });await settle();
  view.window.CampusMarket.open();view.offers()[0].button.onclick();await settle();release();await settle();
  assert.equal(view.held.NOTE,'1장');
});
test('a gateway error is not taken as a failed purchase',async()=>{
  let sent;
  const view=page(async call=>{
    if(call.method==='POST'){sent=call.body.request_uuid;return [502,{error:'bad_gateway'}];}
    return [200,call.path===''?market(200,0,0):sale(sent,market(100,1,0))];
  });await settle();
  view.offers()[0].button.onclick();assert.ok(view.offers()[0].button.disabled);await settle();
  assert.equal(view.held.NOTE,'1장');assert.equal(view.ids.marketStatus.textContent,'쪽지 1장 구매 완료');
});
test('trying again after an unanswered purchase reuses its number, a new purchase does not',async()=>{
  let lost=true;const sent=[];
  const view=page(async call=>{
    if(call.method==='POST'){sent.push(call.body.request_uuid);if(lost)throw new Error('timeout');return [200,sale(call.body.request_uuid,market(300,1,0))];}
    return call.path===''?[200,market(400,0,0)]:[404,{error:'order_not_found'}];
  });await settle();
  const {button}=view.offers()[0];
  button.onclick();await settle();assert.ok(!button.disabled);
  lost=false;button.onclick();await settle();button.onclick();await settle();
  assert.equal(sent[1],sent[0]);assert.notEqual(sent[2],sent[0]);
});
test('one and five big snowballs are separate purchases',async()=>{
  const sent=[];
  const view=page(async call=>{
    if(call.method==='POST'){sent.push(call.body);throw new Error('timeout');}
    return call.path===''?[200,market(400,0,0)]:[404,{error:'order_not_found'}];
  });await settle();
  view.offers()[1].button.onclick();assert.deepEqual(view.offers().map(offer=>offer.button.textContent),['1장 · 100조각','구매 중…','5개 · 50조각']);await settle();
  view.offers()[2].button.onclick();await settle();
  assert.deepEqual(sent.map(body=>[body.product_code,body.unit_qty]),[['BIG_SNOWBALL',1],['BIG_SNOWBALL',5]]);
  assert.notEqual(sent[0].request_uuid,sent[1].request_uuid);
});
test('a lifted freeze loads the counts',async()=>{
  let frozen=true;const paused=page(async()=>frozen?[423,{error:'강의 중'}]:[200,market(200,3,0)]);await settle();
  frozen=false;paused.handlers['campus:freeze']({detail:{blocking:false}});await settle();assert.equal(paused.held.NOTE,'3장');
});
test('a missing event is reported at once',async()=>{
  const view=page(async call=>call.method==='POST'?[503,{error:'event_not_configured',message:'이벤트가 설정되지 않았습니다.'}]:[200,market(200,0,0)]);await settle();
  view.offers()[0].button.onclick();await settle();
  assert.equal(view.ids.marketStatus.textContent,'이벤트가 설정되지 않았습니다.');assert.ok(!view.offers()[0].button.disabled);
});
test('a purchase carries the CSRF token and an expired login releases the lock',async()=>{
  const view=page(async call=>call.method==='POST'?[401,{error:'authentication_required',message:'다시 로그인해 주세요.'}]:[200,market(200,0,0)]);await settle();
  view.offers()[0].button.onclick();await settle();
  assert.equal(view.calls.find(call=>call.method==='POST').headers['X-CSRFToken'],'t');
  assert.equal(view.ids.marketStatus.textContent,'다시 로그인해 주세요.');assert.deepEqual(view.stored,{});
});
test('a lecture pause closes the window and an ending session stops the lookups',async()=>{
  const view=page(async call=>{if(call.path==='')return [200,market(200,0,0)];throw new Error('offline');});await settle();
  await view.window.CampusMarket.open();view.handlers['campus:freeze']({detail:{blocking:true}});assert.ok(!view.ids.marketDialog.open);
  view.offers()[0].button.onclick();await settle();view.window.CampusSession={ending:true};await settle();
  const sent=view.calls.length;await settle();assert.equal(view.calls.length,sent);assert.equal(Object.keys(view.stored).length,1);
});

test('큰 눈덩이 구매 후 재고를 동기화하고 발사 후에는 추가 조회 없이 구매 한도를 갱신한다',async()=>{
  const view=page(async call=>call.method==='POST'?
    [201,{order:{status:'SUCCEEDED',product_code:'BIG_SNOWBALL',unit_qty:5},...market(50,0,5)}]:[200,market(100,0,0)]);
  const commands=[];
  view.window.CampusApp={toast(){},presence:{command:async name=>commands.push(name)}};
  await settle();
  view.offers()[2].button.onclick();await settle();
  assert.deepEqual(commands,['snow_inventory']);
  assert.equal(view.held.BIG_SNOWBALL,'5개');
  await view.window.CampusMarket.open();const sent=view.calls.length;
  for(const [big,reason] of [[21,'큰 눈덩이 4개 더 보유 가능'],[20,'']]){
    view.handlers['campus:snow-stock']({detail:{small:0,big}});
    assert.equal(view.offers()[2].reason,reason);assert.equal(view.offers()[2].button.disabled,!!reason);assert.ok(!view.offers()[1].button.disabled);
  }
  assert.equal(view.calls.length,sent);
});

/* Gift market. An unanswered purchase is looked up by its number before a new one can be sent. */
(() => {
  'use strict';
  const $=id=>document.getElementById(id);
  const dialog=$('marketDialog'),list=$('marketProducts'),status=$('marketStatus');
  if(!dialog)return;
  const API='/api/christmas/market/',KEY='campus:market-request',LOOKUPS=5;
  const icons={NOTE:'📝',BIG_SNOWBALL:'❄️'},offers=new Map();
  const offerKey=(code,qty)=>`${code}:${qty}`;
  const count=value=>value.toLocaleString('ko-KR');
  const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
  let state=null,pending=sessionStorage.getItem(KEY),checking=false,version=0,asked=null;

  function requestId(){
    if(crypto.randomUUID)return crypto.randomUUID();
    const b=crypto.getRandomValues(new Uint8Array(16));b[6]=(b[6]&15)|64;b[8]=(b[8]&63)|128;
    const h=Array.from(b,x=>x.toString(16).padStart(2,'0')).join('');
    return `${h.slice(0,8)}-${h.slice(8,12)}-${h.slice(12,16)}-${h.slice(16,20)}-${h.slice(20)}`;
  }
  async function call(path='',body){
    const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),10000);
    const token=document.cookie.match(/(?:^|; )campus_csrftoken=([^;]*)/)?.[1]||'';
    try{
      const response=await fetch(API+path,{method:body?'POST':'GET',credentials:'same-origin',cache:'no-store',signal:controller.signal,
        headers:body?{'Content-Type':'application/json','X-CSRFToken':decodeURIComponent(token)}:undefined,
        body:body&&JSON.stringify(body)});
      return {code:response.status,data:await response.json()};
    }finally{clearTimeout(timer);}
  }
  function blocked(product,{unit_qty,price}){
    const room=product.limit-product.held;
    if(room<=0)return '보유 한도 도달';
    if(room<unit_qty)return `${product.name} ${room}${product.unit} 더 보유 가능`;
    return state.balance<price?`조각 ${count(price-state.balance)}개 부족`:'';
  }
  function card(product){
    const root=document.createElement('li'),icon=document.createElement('span'),name=document.createElement('strong');
    const limit=document.createElement('small'),options=document.createElement('div');
    icon.className='market-icon';icon.setAttribute('aria-hidden','true');icon.textContent=icons[product.product_code];
    name.textContent=product.name;
    limit.textContent=`최대 ${count(product.limit)}${product.unit}`;
    options.className='market-options';
    for(const option of product.options){
      const offer=document.createElement('div'),button=document.createElement('button'),reason=document.createElement('p');
      const label=`${option.unit_qty}${product.unit} · ${count(option.price)}조각`;
      button.type='button';button.className='btn solid';
      button.setAttribute('aria-label',`${product.name} ${label} 구매`);
      button.onclick=()=>buy(product.product_code,option);
      offer.append(button,reason);options.append(offer);
      offers.set(offerKey(product.product_code,option.unit_qty),{button,reason,label});
    }
    root.append(icon,name,limit,options);list.append(root);
  }
  function render(){
    if(!state)return;
    if(!offers.size)state.products.forEach(card);
    for(const product of state.products)for(const option of product.options){
      const key=offerKey(product.product_code,option.unit_qty),{button,reason,label}=offers.get(key);
      reason.textContent=blocked(product,option);
      button.disabled=!!pending||!!reason.textContent;
      button.textContent=pending&&asked?.key===key?'구매 중…':label;
    }
  }
  function say(text){
    status.textContent=text;
    if(text&&!dialog.open)window.CampusApp?.toast(text);
  }
  let lastRead=0,reconnecting=false,scheduled=false;
  // A socket update can overtake a GET. Keep just the newer fields so
  // the same response can still settle points and notes.
  const snowChanges={small:0,big:0},latestSnow={};
  window.addEventListener('campus:snow-stock',({detail})=>{
    for(const key of ['small','big']){
      if(Number.isSafeInteger(detail[key])&&detail[key]!==latestSnow[key]){
        latestSnow[key]=detail[key];
        snowChanges[key]++;
      }
    }
    const product=state?.products.find(item=>item.product_code==='BIG_SNOWBALL');
    if(product&&product.held!==latestSnow.big&&Number.isSafeInteger(latestSnow.big)){
      product.held=latestSnow.big;
      if(dialog.open)render();
    }
  });
  function applySnapshot(data){
    state=data;
    window.CampusStock.market(data);
  }
  // The tree can confirm a note and a reward in the same turn.
  function requestRefresh(){
    if(scheduled||window.CampusSession?.ending)return;
    scheduled=true;
    queueMicrotask(()=>{scheduled=false;refresh();});
  }
  async function refresh(){
    lastRead=Date.now();
    const turn=++version,atStart={...snowChanges};
    let data={};
    try{({data}=await call());}catch{ /* Reported below. */ }
    if(turn!==version)return; // A purchase or a newer read has answered since.
    if(data.products){
      for(const key of ['small','big']){
        if(!data.snow||atStart[key]===snowChanges[key])continue;
        data.snow[key]=latestSnow[key];
        if(key==='big'){
          const big=data.products.find(item=>item.product_code==='BIG_SNOWBALL');
          if(big)big.held=latestSnow.big;
        }
      }
      applySnapshot(data);
    }else if(dialog.open)say(data.message||'상품을 불러오지 못했어요. 창을 닫았다가 다시 열어 주세요.');
    render();
  }
  let settleOrder;
  function finish(data){
    if(settleOrder){
      settleOrder(data.order?.status==='SUCCEEDED'?'상품 구매가 완료됐어요.':'구매가 승인되지 않았어요.');
      settleOrder=null;
    }
    pending=null;sessionStorage.removeItem(KEY);version++;
    if(data.order)asked=null;
    if(data.products)applySnapshot(data);
    render();
    const sold=data.order?.status==='SUCCEEDED'&&state.products.find(product=>product.product_code===data.order.product_code);
    say(sold?`${sold.name} ${data.order.unit_qty}${sold.unit} 구매 완료`:data.message||'구매하지 못했어요.');
    if(sold&&!data.products)requestRefresh();
    if(sold?.product_code==='BIG_SNOWBALL'){
      window.CampusApp?.presence.command('snow_inventory').catch(error=>say(error.message));
    }
    if(!dialog.open||dialog.contains(document.activeElement))return;
    const button=offers.get(offerKey(data.order?.product_code,data.order?.unit_qty))?.button; // Disabling the pressed button dropped the focus.
    (button&&!button.disabled?button:$('marketClose')).focus({preventScroll:true});
  }
  async function buy(code,option){
    const product=state.products.find(item=>item.product_code===code),key=offerKey(code,option.unit_qty);
    if(pending||blocked(product,option))return;
    // Until an order is known for it, the same purchase keeps its number, so trying again cannot buy twice.
    if(asked?.key!==key)asked={key,id:requestId()};
    pending=asked.id;sessionStorage.setItem(KEY,pending);
    checking=true;render();say('구매하고 있어요…');
    let answer=null;
    try{answer=await call('orders/',{product_code:code,unit_qty:option.unit_qty,request_uuid:pending});}catch{ /* The server may still have sold it. */ }
    checking=false;
    if(answer&&(answer.data.order||answer.code<500||answer.data.error==='event_not_configured'))finish(answer.data);
    else await check();
  }
  async function check(){
    if(!pending)return;
    say('구매 결과 확인 중이에요…');
    if(checking)return;
    checking=true;render();
    for(let missing=0;pending&&!window.CampusSession?.ending;){
      try{
        const {code,data}=await call(`orders/${pending}/`);
        if(data.order||code===401)finish(data);
        else if(code===404&&++missing===LOOKUPS)finish({message:'구매되지 않았어요. 다시 시도해 주세요.'});
      }catch{ /* Offline: keep the purchase locked and ask again. */ }
      if(pending)await wait(2000);
    }
    checking=false;
  }
  $('marketClose').onclick=()=>dialog.close();
  window.addEventListener('campus:freeze',event=>{if(event.detail?.blocking!==false)dialog.close();else if(!state)refresh();});
  window.addEventListener('campus:inventory',requestRefresh);
  window.addEventListener('campus:wallet',requestRefresh);
  window.addEventListener('pageshow',e=>{if(e.persisted)requestRefresh();});
  window.addEventListener('online',requestRefresh);
  function resume(){
    if(!document.hidden&&Date.now()-lastRead>15000)requestRefresh();
  }
  window.addEventListener('focus',resume);
  document.addEventListener('visibilitychange',resume);
  window.CampusMarket={
    finishAtClose(){
      if(!pending && window.CampusTutorial?.orderId)pending=window.CampusTutorial.orderId;
      if(!pending)return null;
      const result=new Promise(resolve=>{settleOrder=resolve;});
      if(!checking)check();
      return result;
    },
    connection(connected){
      if(!connected)reconnecting=true;
      else if(reconnecting){reconnecting=false;requestRefresh();}
    },
    async open(){
      if(dialog.open)return;
      say('');dialog.showModal();
      await refresh();
      await check();
    }
  };
  refresh();
  window.addEventListener('campus:ready',()=>check(),{once:true}); // The result is shown as a map notice.
})();

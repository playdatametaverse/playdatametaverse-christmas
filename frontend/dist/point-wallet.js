// Render absolute server balances. Pending rewards and demo scores never enter this view.
(() => {
  'use strict';
  const $=id=>document.getElementById(id);
  const bar=$('stockBar'), menu=$('winterMenu'), gain=$('stockGain');
  if(!bar)return;
  let balance=null,gainTimer;
  const valid=value=>Number.isSafeInteger(value)&&value>=0;
  const count=value=>value.toLocaleString('ko-KR');
  function write(id,value){
    if(!valid(value))return;
    const node=$(id),text=count(value);
    if(node.textContent!==text)node.textContent=text;
  }
  function wallet(next){
    if(!valid(next)||balance===next)return;
    clearTimeout(gainTimer);
    gain.hidden=true;
    if(balance!==null&&next>balance){
      gain.textContent='+'+count(next-balance)+'조각';
      gain.hidden=false;
      gainTimer=setTimeout(()=>{gain.hidden=true;},1800);
    }
    write('mapWalletBalance',next);
    balance=next;
  }
  let unlimited=false;
  function snow(stock,fromMarket=false){
    if(!stock)return;
    if(!fromMarket)unlimited=stock.unlimited===true;
    if(unlimited){
      $('snowSmall').textContent=$('snowBig').textContent='∞';
      return;
    }
    write('snowSmall',stock.small);
    write('snowBig',stock.big);
  }
  function market(snapshot){
    wallet(snapshot.balance);
    const note=snapshot.products.find(p=>p.product_code==='NOTE');
    write('stockNote',note?.held);
    snow(snapshot.snow,true);
  }
  window.CampusStock={market,snow};
  window.addEventListener('campus:wallet',event=>wallet(event.detail?.balance));

  const viewport=$('viewport'),hud=$('snowHud');
  const alignHud=new ResizeObserver(()=>{
    if(menu.hasAttribute('popover')||menu.hidden||hud.hidden)return;
    const gap=12,space=menu.offsetLeft-gap;
    const fits=space>=hud.offsetWidth+gap;
    const top=menu.offsetTop+(fits?0:menu.offsetHeight+gap);
    viewport.style.setProperty('--snow-top',top+'px');
    hud.style.left=fits?Math.min(viewport.clientWidth/2,space-hud.offsetWidth/2)+'px':'50%';
  });
  for(const element of [viewport,menu,hud])alignHud.observe(element);

  // Modal dialogs live in the browser top layer. Lift the same read-only bar
  // above them without moving the focused content or duplicating counters.
  function syncLayer(){
    const visible=document.querySelector('dialog[open]')&&!window.CampusWishTree?.blocking;
    if(!menu.showPopover)return;
    if(menu.matches(':popover-open'))menu.hidePopover();
    if(visible){
      menu.setAttribute('popover','manual');
      menu.showPopover();
    }else menu.removeAttribute('popover');
  }
  new MutationObserver(syncLayer).observe(document.body,{subtree:true,attributes:true,attributeFilter:['open']});
  syncLayer();
})();

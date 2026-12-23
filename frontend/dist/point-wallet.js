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
  function snow(stock){
    if(!stock)return;
    write('snowSmall',stock.small);
    write('snowBig',stock.big);
    if(valid(stock.reserve)){
      $('reserveHint').textContent='튜토리얼 보관분 '+count(stock.reserve)+'개';
      $('smallStock').setAttribute('aria-describedby','reserveHint');
    }
  }
  function market(snapshot){
    wallet(snapshot.balance);
    const note=snapshot.products.find(p=>p.product_code==='NOTE');
    write('stockNote',note?.held);
    snow(snapshot.snow);
  }
  window.CampusStock={market,snow};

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

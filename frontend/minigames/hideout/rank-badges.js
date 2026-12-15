(() => {
 'use strict';
 const tiers=[{name:'브론즈',key:'bronze',min:0,color:'#d59363'},{name:'실버',key:'silver',min:1000,color:'#c2ddf8'},{name:'골드',key:'gold',min:3000,color:'#ffd06c'},{name:'플래티넘',key:'platinum',min:6000,color:'#70f1d4'},{name:'다이아',key:'diamond',min:10000,color:'#bda7ff'}];
 const source=tier=>'assets/ranks/'+tier.key+'-medal-v2.webp';
 const card=document.createElement('aside');card.className='rank-hovercard';card.id='rank-medal-tooltip';card.setAttribute('role','tooltip');card.hidden=true;
 card.innerHTML='<span class="rank-preview-season">CHRISTMAS · SEASON RANK</span><div class="rank-preview-stage"><img class="rank-preview-image" alt=""></div><strong class="rank-preview-title"></strong><span class="rank-preview-points"></span><div class="rank-preview-track"><i></i></div><span class="rank-preview-goal"></span>';
 document.body.append(card);let owner=null;
 function hide(){if(owner){owner.closest('button')?.removeAttribute('aria-describedby');owner=null;}card.hidden=true;}
 function show(badge){
  if(document.getElementById('lobby')?.hidden)return;
  const index=tiers.findIndex(t=>t.key===badge.dataset.tier),tier=tiers[index];if(!tier)return;
  owner=badge;const points=Number(badge.dataset.points||0),next=tiers[index+1];card.style.setProperty('--rank-color',tier.color);
  card.querySelector('.rank-preview-image').src=source(tier);card.querySelector('.rank-preview-title').textContent=tier.name;
  card.querySelector('.rank-preview-points').textContent='누적 '+points.toLocaleString()+'점';
  card.querySelector('.rank-preview-goal').textContent=next?next.name+'까지 '+Math.max(0,next.min-points).toLocaleString()+'점':'최상위 티어에 도달했어요';
  card.querySelector('.rank-preview-track i').style.width=(next?Math.max(0,Math.min(100,(points-tier.min)/(next.min-tier.min)*100)):100)+'%';
  card.hidden=false;const rect=badge.getBoundingClientRect(),width=card.offsetWidth,height=card.offsetHeight;
  card.style.left=Math.max(8,Math.min(innerWidth-width-8,rect.left+rect.width/2-width/2))+'px';
  card.style.top=(rect.top-height-12>=8?rect.top-height-12:Math.min(innerHeight-height-8,rect.bottom+12))+'px';badge.closest('button')?.setAttribute('aria-describedby',card.id);
 }
 document.addEventListener('pointerover',e=>{const badge=e.target.closest?.('.rank-badge');if(badge)show(badge);else if(owner&&!e.target.closest?.('.rank-name'))hide();});
 document.addEventListener('pointerout',e=>{if(owner&&!e.relatedTarget?.closest?.('.rank-name'))hide();});
 document.addEventListener('focusin',e=>{const badge=e.target.querySelector?.('.rank-badge');if(badge)show(badge);else hide();});
 document.addEventListener('focusout',hide);addEventListener('blur',hide);addEventListener('resize',hide);document.addEventListener('keydown',e=>{if(e.key==='Escape')hide();});
 const lobby=document.getElementById('lobby');if(lobby)new MutationObserver(()=>{if(lobby.hidden)hide();}).observe(lobby,{attributes:true,attributeFilter:['hidden']});
 window.HideoutRankBadges={update(container,label,member){
  let name=container.querySelector('.rank-name-label');if(!name){name=document.createElement('span');name.className='rank-name-label';container.replaceChildren(name);}if(name.textContent!==label)name.textContent=label;container.classList.add('rank-name');container.title=label;
  const tier=tiers.find(t=>t.name===member?.rankTier);let badge=container.querySelector('.rank-badge');if(!tier){badge?.remove();delete container.dataset.tier;container.style.removeProperty('--rank-color');return;}container.dataset.tier=tier.key;container.style.setProperty('--rank-color',tier.color);
  if(!badge){badge=document.createElement('img');badge.className='rank-badge';badge.width=30;badge.height=30;container.append(badge);}if(badge.dataset.tier!==tier.key){badge.src=source(tier);badge.alt=tier.name+' 티어';badge.dataset.tier=tier.key;}badge.dataset.points=String(member.rankPoints||0);
 }};
})();

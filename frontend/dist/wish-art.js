'use strict';
// Official 1586 × 992 artwork. Persist the server slot, never visual coordinates.
const tones=['#ffdfa0','#bde2fa','#ffd1cc','#fff1ce','#c6e6ab'];
const colors=[0,1,2,1,0,2,3,1,2,3,3,1,3,2,4,1,4,0,1,2,4,3,2,3,0,4,4,0,2,3];
let layout, knotSvg;
async function loadArt(){
  const [map,svg]=await Promise.all(['layout.json','tie.svg'].map(file=>fetch('wish-assets/'+file)));
  if(!map.ok||!svg.ok)throw Error('Tree artwork unavailable');
  layout=await map.json();
  if(layout.slots.length!==30 || layout.slots.some((s,i)=>s.id!==i+1))throw Error('Invalid ribbon layout');
  knotSvg=new DOMParser().parseFromString(await svg.text(),'image/svg+xml').documentElement;
}
function point(slot){
  const p=layout.slots[slot-1];
  return {x:p.x*100/layout.width,y:p.y*100/layout.height,c:colors[slot-1]};
}
function decorate(el,n){
  el.style.left=n.x+'%';
  el.style.top=n.y+'%';
  if(el.tagName==='BUTTON'){
    const ribbon=document.createElement('img');
    ribbon.alt='';ribbon.className='ribbon';
    ribbon.src='wish-assets/ribbon-'+n.c+'.png';
    el.append(ribbon);
  }else{
    const paper=document.importNode(knotSvg,true);
    paper.style.setProperty('--tone',tones[n.c]);
    el.append(paper);
  }
}
function showCount(button,count){
  button.querySelector('.heartCount')?.remove();
  button.setAttribute('aria-label',button.dataset.label+(count?', 하트 '+count+'개':''));
  if(!count)return;
  const badge=document.createElement('span');
  badge.className='heartCount'+(count>99?' large':'');
  badge.textContent=count;
  button.append(badge);
}
// 전구의 중심은 tree.png와 layout.json의 원본 좌표계(1586 × 992)를 공유한다.
const bulbs = [
  [766,236], [778,240], [791,243], [803,240], [725,268], [742,274], [758,276], [781,280],
  [804,280], [822,278], [842,271], [853,268], [705,318], [716,323], [733,330], [758,337],
  [770,340], [789,342], [822,341], [848,338], [864,333], [648,401], [659,408], [681,413],
  [698,420], [721,427], [737,431], [761,439], [794,439], [819,438], [843,434], [858,429],
  [879,423], [902,414], [922,405], [936,398], [598,494], [608,502], [622,513], [645,525],
  [669,536], [694,543], [717,550], [743,557], [792,562], [830,556], [869,547], [889,539],
  [908,535], [938,521], [960,510], [975,500], [561,604], [594,609], [611,614], [626,620],
  [645,625], [673,635], [692,636], [709,638], [733,642], [764,643], [797,644], [827,648],
  [859,650], [890,646], [912,642], [928,639], [963,631], [998,611], [1015,601], [1020,589]
];
const reducedMotion=matchMedia('(prefers-reduced-motion: reduce)');
async function sparkle(slot) {
  if (reducedMotion.matches) return;
  const target=layout.slots[slot-1];
  const distance=([x,y])=>Math.hypot(x-target.x,y-target.y);
  const nearby=bulbs.filter(p=>distance(p)<115 && distance(p)>30)
    .sort((a,b)=>distance(a)-distance(b)).slice(0,5);
  await Promise.all(nearby.map(async ([x,y],i)=>{
    const light=document.createElement('i');
    light.className='bulb';
    light.style.left=x*100/layout.width+'%';
    light.style.top=y*100/layout.height+'%';
    $('scene').append(light);
    try {
      await animate(light,[
        {opacity:0,scale:.4},
        {opacity:1,scale:1.7,offset:.24+i*.08},
        {opacity:.5,scale:1,offset:.72},
        {opacity:0,scale:.5}
      ],700);
    } finally { light.remove(); }
  }));
}

async function animate(el,frames,duration,reverse=false) {
  if (reducedMotion.matches) return;
  const effect=el.animate(frames,{duration,easing:'ease-in-out',direction:reverse?'reverse':'normal',fill:'both'});
  let stop;
  try {
    await Promise.race([effect.finished,new Promise(done=>{stop=setTimeout(done,duration+150);})]);
  } catch {} finally { clearTimeout(stop);effect.cancel(); }
}
const bounds=el=>{
  const b=el.getBoundingClientRect();
  return {x:b.x+b.width/2,y:b.y+b.height/2,w:b.width,h:b.height};
};
function knotAt(slot) {
  const el=document.createElement('div');
  el.className='note tying';
  el.setAttribute('aria-hidden','true');
  decorate(el,point(slot));
  $('scene').append(el);
  return el;
}

// 같은 본문을 세 조각으로 잘라 위·아래 면이 가운데를 덮게 한다.
async function foldPaper(entry,anchor,tone) {
  const f=$('flight');
  f.style.setProperty('--tone',tone);
  for (let i=0;i<3;i++) {
    const panel=document.createElement('div');
    const copy=document.createElement('span');
    copy.textContent=entry.body;
    copy.style.top=(-100*i)+'%';
    panel.append(copy);
    f.append(panel);
  }
  f.hidden=false;
  try {
    const b=bounds(f);
    const fold=dir=>[
      {transform:'rotateX(0)',offset:dir<0 ? .06:.19},
      {transform:'rotateX('+dir*95+'deg)',offset:dir<0 ? .27:.39},
      {transform:'rotateX('+dir*180+'deg)',offset:dir<0 ? .48:.6},
      {transform:'rotateX('+dir*180+'deg)'}
    ];
    const dx=anchor.x-b.x,dy=anchor.y-b.y-anchor.h*.3;
    await Promise.all([
      animate(f.firstElementChild,fold(-1),870),
      animate(f.lastElementChild,fold(1),870),
      animate(f,[
        {opacity:0,transform:'translateY(20px)'},
        {opacity:1,transform:'none',offset:.12},
        {transform:'none',offset:.54},
        {transform:'translate('+dx+'px,'+dy+'px) scale('+anchor.w*1.85/b.w+','+anchor.h*1.65/b.h+')'}
      ],870)
    ]);
  } finally {
    f.hidden=true;
    f.replaceChildren();
  }
}

async function tie(slot,entry,button) {
  if (reducedMotion.matches || !button) return;
  const el=knotAt(slot);
  el.style.opacity=0;
  button.style.visibility='hidden';
  try {
    const a=bounds(el);
    await foldPaper(entry,a,tones[point(slot).c]);
    const knot=el.querySelector('.knot');
    el.style.scale=Math.min(3.2,180/a.w);
    el.style.opacity=1;
    knot.style.opacity=0;
    const tail=(part,dir)=>animate(el.querySelector(part),[65,94,-28,12,0].map((angle,i)=>({
      transform:'rotate('+dir*angle+'deg) scaleY('+(i===0 ? .7 : 1)+')',
      offset:[0,.25,.62,.81,1][i]
    })),850);
    const wrap=async()=>{
      await animate(el.querySelector('.loop'),[{strokeDashoffset:1},{strokeDashoffset:0}],390);
      knot.style.opacity=1;
      await animate(knot,[{transform:'rotate(65deg) scale(.05)'},{transform:'rotate(-9deg) scale(1.2)'},{transform:'none'}],350);
    };
    await Promise.all([tail('.leftEnd',1),tail('.rightEnd',-1),wrap()]);
    await animate(el,[{scale:el.style.scale,rotate:'-5deg'},{scale:1,rotate:'7deg',offset:.68},{scale:1,rotate:'0deg'}],460);
  } finally {
    el.remove();
    button.style.visibility='';
  }
  await sparkle(slot);
}

// 양 끝이 풀려 만들어진 띠와 펼친 편지지의 중심을 같은 가지에 맞춘다.
async function untie(slot,reverse=false) {
  if (reducedMotion.matches) return;
  const el=knotAt(slot);
  const band=document.createElement('span');
  band.className='band';
  el.append(band);
  try {
    const move=(selector,frames)=>animate(el.querySelector(selector),frames,220,reverse);
    const end=(selector,dir)=>move(selector,[
      {transform:'none'},{transform:'rotate('+dir*70+'deg) scaleY(1.2)',offset:.7},
      {transform:'rotate('+dir*90+'deg) scaleY(1.35)',opacity:0}
    ]);
    await Promise.all([
      move('.knot',[{transform:'none'},{transform:'rotate(60deg) scale(.05)',opacity:0}]),
      move('.loop',[{strokeDashoffset:0},{strokeDashoffset:1}]),
      end('.leftEnd',1),end('.rightEnd',-1),
      move('.band',[{scale:'0 1',opacity:0},{scale:'1 1',opacity:1}])
    ]);
  } finally { el.remove(); }
}
async function unfold(button,reverse=false) {
  if (reducedMotion.matches) return;
  const card=$('card'),sheet=bounds(card.querySelector('.sheet')),origin=bounds(button);
  const box=card.getBoundingClientRect();
  const dx=origin.x-sheet.x,dy=origin.y-origin.h*.3-sheet.y;
  card.style.transformOrigin=(sheet.x-box.left)+'px '+(sheet.y-box.top)+'px';
  try {
    await animate(card,[
      {transform:'translate('+dx+'px,'+dy+'px) scale('+origin.w*2.4/sheet.w+','+origin.h*.25/sheet.h+')'},
      {transform:'translate('+dx*.28+'px,'+dy*.28+'px) scale(.86,.19)',offset:.46},
      {transform:'scale(1.01,1.03)',offset:.86},
      {transform:'none'}
    ],reverse?380:480,reverse);
  } finally { card.style.transformOrigin=''; }
}

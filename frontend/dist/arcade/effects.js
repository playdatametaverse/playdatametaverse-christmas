'use strict';
function at(el){
 const a=el.getBoundingClientRect(),b=$('fx').getBoundingClientRect()
 return [(a.x+a.width/2-b.x)/b.width*100,(a.y+a.height/2-b.y)/b.height*100]
}
function fx(cls,x,y,frames,ms,delay=0){
 if(reduceMotion)return
 const el=document.createElement('div')
 el.className=cls;el.style.left=x+'%';el.style.top=y+'%'
 $('fx').append(el)
 const anim=tween(el,frames,ms,delay)
 anim.fill='both';anim.onfinish=()=>el.remove()
 return el
}
function floatLabel(x,y,text){
 for(const item of $('fx').querySelectorAll('.float'))if(Math.abs(parseFloat(item.style.left)-x)<10)item.remove()
 const label=fx('float',x,y,[{translate:'0 .7cqw',scale:.55,opacity:0},{opacity:1,scale:1.16,offset:.14},{opacity:1,scale:1,offset:.57},{translate:'0 -3cqw',opacity:0}],670)
 if(label)label.innerHTML=text
}
function glints(x,y,count,color='#ffca40'){
 for(let j=0;j<count;j++){
  const angle=j*2*Math.PI/count+x,r=2.6+(j%4)*.68
  const s=fx('spark',x,y,[{opacity:0,scale:.4},{scale:1.38,opacity:1,offset:.22},{translate:`${Math.cos(angle)*r}cqw ${Math.sin(angle)*r}cqw`,rotate:'90deg',scale:0,opacity:0}],325,j*7)
  s?.style.setProperty('--color',color)
 }
}
function swapMotion(i,j,invalid){
 const nodes=$('tiles').children
 for(const [from,to] of [[i,j],[j,i]]){
  const a=nodes[from],b=nodes[to]
  const shift=`translate(${a.offsetLeft-b.offsetLeft}px,${a.offsetTop-b.offsetTop}px)`
  const frames=[{transform:shift},{transform:'none'}]
  if(invalid)frames.push({transform:shift})
  tween(b.firstChild,frames,invalid?140:95,0,'ease-in-out')
 }
 lever([1,-1].includes(j-i)?j-i:(j>i?8:-8))
}
function burst(hit,stage,amount){
 const cells=$('tiles').children
 const idx=Array.from(hit)[0], start=at(cells[idx])
 hit.forEach(i=>glints(...at(cells[i]),5,['#ffcf32','#6af5ff','#ffa7ef','#ff9848','#db97ff','#bcff58'][+cells[i].firstChild.dataset.icon]))
 if(stage){
  $('fx').querySelectorAll('.combo,.float').forEach(el=>el.remove())
  const combo=document.createElement('div')
  combo.className='combo'
  combo.innerHTML='<strong>'+(stage+1)+'콤보</strong><span>+'+amount.toLocaleString()+'</span>'
  $('fx').append(combo)
  setTimeout(()=>combo.remove(),625)
 }else floatLabel(start[0]<50?86:14,50,'+'+amount.toLocaleString())
 const strip=$('tiles'),[x,y]=at(strip),w=strip.offsetWidth/$('fx').offsetWidth*50+.9,h=strip.offsetHeight/$('fx').offsetHeight*50+1.7
 let bulbs=[]
 for(let i=0;i<12;i++){
  const t=2*i/12-1
  bulbs.push([x+w*t,y-h],[x+w,y+h*t],[x-w*t,y+h],[x-w,y-h*t])
 }
 const d=([u,v])=>Math.hypot((start[0]-u)*1.82,start[1]-v)
 bulbs.sort((a,b)=>d(a)-d(b)).slice(0,12+stage*12).forEach(([u,v],i)=>fx('bulb',u,v,[{opacity:0},{opacity:1,offset:.14},{opacity:0}],300,i*5))
 pulse(stage%3);if(stage>1){pulse(0);pulse(1);pulse(2)}
}
function fallMotion(fall){
 const cells=$('tiles').children
 fall.forEach((h,i)=>{
  if(h)tween(cells[i].firstChild,[{transform:'translateY('+(-104*h)+'%)'},{transform:'translateY(4%)',offset:.82},{transform:'none'}],95)
 })
}
function parcel(color){
 const paths=['M50 89C-42 30 18 -6 50 26C82 -6 142 30 50 89','M50 5L95 50 50 95 5 50Z','M38 10H62V38H90V62H62V90H38V62H10V38H38Z']
 return `<div class="wrapped">${art(16+color)}<svg viewBox="0 0 100 100"><path d="${paths[color]}" stroke="#fff" stroke-width="3" stroke-linejoin="round"/></svg></div>`
}
function rebound(el,last){
 tween(el.firstChild,[{transform:last},{transform:'none'}],160)
}
function binFeedback(idx,good){
 const el=document.querySelectorAll('.bin')[idx],[x,y]=at(el)
 const fly=$('gift').cloneNode(true)
 fly.removeAttribute('id');fly.style.transform='none';fly.style.left=(x-9)+'%';fly.style.top=(y-31)+'%'
 if(!reduceMotion){
  $('fx').append(fly)
  tween(fly,[{opacity:1,scale:.82},{opacity:0,scale:.25,translate:'0 7cqw'}],130).onfinish=()=>fly.remove()
 }
 floatLabel(x,y-19,good?'+1':'−1')
 if(good){
  pulse(idx);glints(x,y-11,9)
  tween(el.firstChild,[{transform:'none'},{transform:'translateY(.85cqw) scale(1.03,.94)'},{transform:'none'}],195)
 }else tween(el.firstChild,[-.7,.7,-.55,.55,0].map(dx=>({translate:dx+'cqw 0'})),195)
}
function stepMotion(d,pushing,delivered){
 const cells=$('village').children,x=d===1?-100:d===-1?100:0,y=d===8?-100:d===-8?100:0
 if(x)g.facing=x>0?-1:1
 const rudolph=cells[g.pos].firstChild
 rudolph.style.scale=(g.facing||1)+' 1'
 const frames=[{translate:x+'% '+y+'%'},{translate:'0 0'}]
 tween(rudolph,frames,82,0,'linear')
 const button=document.querySelectorAll('.pad button')[[-1,-8,8,1].indexOf(d)]
 tween(button,[{filter:'brightness(1.24)'},{filter:'none'}],140)
 if(pushing&&!delivered)tween(cells[g.pos+d].firstChild,frames,82,0,'linear')
 if(delivered){
  const dest=cells[g.pos+d],[a,b]=at(dest)
  pulse(1)
  floatLabel(a,Math.max(b-9,13),'+100')
  tween(dest.firstChild,[{filter:'brightness(1.9) drop-shadow(0 0 .8cqw gold)'},{filter:'none'}],490)
  for(let i=0;i<4;i++)fx('puff',a+1,b-4,[{scale:.32,opacity:1},{translate:(i%2?1:-1)+'cqw -4cqw',scale:1.3,opacity:0}],510,i*76)
 }
}

function heatScene(){
 return `<svg class="engine" viewBox="0 0 720 400" preserveAspectRatio="none" aria-hidden="true">
<path d="M0 256H720" stroke="#9a6049" stroke-width="20"/>
<path d="M0 253H720" stroke="#d58e66" stroke-width="11"/>
<path d="M218 169Q220 152 240 152H480Q500 152 502 169L542 410H178Z" fill="#b75d41" stroke="#863f32" stroke-width="5"/>
<rect x="208" y="144" width="304" height="35" rx="12" fill="#864538"/>
<rect x="217" y="144" width="286" height="23" rx="9" fill="#efb478"/>
<rect x="249" y="148" width="222" height="15" rx="7" fill="#633b34"/>
<rect x="249" y="148" width="222" height="15" rx="7" fill="#ffad29" style="opacity:var(--heat)"/>
<circle cx="360" cy="299" r="94" fill="#814737" stroke="#e29b69" stroke-width="5"/>
<path d="M241 299A119 106 0 0 1 479 299" stroke="#683930" stroke-width="22" fill="none" stroke-linecap="round"/>
<path id="heatBar" d="M241 299A119 106 0 0 1 479 299" pathLength="100" stroke-dasharray="0 100" stroke="#ffbd32" stroke-width="15" fill="none" stroke-linecap="round"/>
<g fill="#f6c488"><circle cx="236" cy="335" r="6"/><circle cx="484" cy="335" r="6"/></g></svg>

 <div id="iceScene">
  <div class="package">${art(9)}</div>
  <div id="ice">${art(10)}
   <svg viewBox="0 0 200 200" fill="none" stroke="white" stroke-width="1.2"><path d="M15 70L52 105L25 128L54 183M51 105L77 124L63 133M167 51L125 91L153 140L140 171M125 91L95 89L106 72L81 46M143 124L122 131L94 124"/></svg>
  </div>
 </div>
 <div id="handCrank" aria-label="해동용 크랭크 손잡이" role="application">
  <svg class="turnGuide" aria-hidden="true" viewBox="0 0 200 200">
   <path d="M47 133 A62 62 0 0 0 153 133" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"/>
   <path d="M41 123L43 142L58 134Z M159 123L157 142L142 134Z" fill="currentColor"/>
  </svg>
  <div class="crank"><div class="grip"></div></div><div class="hub"></div>
 </div>`
}
function thaw(scene,ok){
 if(reduceMotion)return
 scene.id='endHeat'
 scene.classList.add(ok?'thaw':'refreeze')
 $('live').append(scene)
 const ice=scene.querySelector('#ice')
 if(ok){
  const right=ice.cloneNode(true)
  right.removeAttribute('id');right.className='rightIce'
  ice.after(right);pulse(2)
 }
 scene.addEventListener('animationend',e=>{if(e.target===scene)scene.remove()})
}

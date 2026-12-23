'use strict'
const side=7
const ornaments=['🔔','🎁','⭐','🎀','🎄','🧦']

// 겹치는 가로·세로 묶음의 공통 칸은 한 번만 센다.
function matches(board){
  const hits=new Set()
  for(let i=0;i<board.length;i++){
    for(const d of [1,side]){
      if(d===1 && i%side>side-3)continue
      if(board[i]===board[i+d] && board[i]===board[i+2*d]){
        hits.add(i);hits.add(i+d);hits.add(i+2*d)
      }
    }
  }
  return hits
}

function swapCells(board,a,b){
  ;[board[a],board[b]]=[board[b],board[a]]
}

function availablePair(board){
  for(let i=0;i<board.length;i++){
    for(const j of [i+1,i+side]){
      if(j>=board.length||!adjacent(i,j,side)||board[i]===board[j])continue
      swapCells(board,i,j)
      const hits=matches(board)
      swapCells(board,i,j)
      if(hits.has(i)||hits.has(j))return [i,j]
    }
  }
  return null
}

function freshBoard(){
  let board
  do{
    board=[]
    for(let i=0;i<side*side;i++){
      const choices=ornaments.filter(v=>
        !(i%side>=2&&board[i-1]===v&&board[i-2]===v)&&
        !(board[i-side]===v&&board[i-2*side]===v))
      board.push(pick(choices))
    }
  }while(!availablePair(board))
  return board
}

function dropTiles(board,hits){
  const fall=Array(board.length).fill(0)
  for(let x=0;x<side;x++){
    let dest=(side-1)*side+x
    for(let i=dest;i>=0;i-=side){
      if(hits.has(i))continue
      board[dest]=board[i]
      fall[dest]=(dest-i)/side
      dest-=side
    }
    const height=Math.floor(dest/side)+1
    for(;dest>=0;dest-=side){
      board[dest]=pick(ornaments)
      fall[dest]=height
    }
  }
  return fall
}


const deliveryMaps = [
  {name:'종소리 광장', rows:["........","...#..A.",".1...2..","...##...","B..R..#.",".#..3...","...#..C.","........"]},
  {name:'눈꽃 골목', rows:["...A....",".#...#..","..1.2...","...R..#.","..#..3..","B...#..C","..#.....","........"]},
  {name:'소나무 숲길', rows:["........",".A...#..","..1..2.B",".#..#...","...R....","..#..3..","...C..#.","........"]},
  {name:'별빛 마을', rows:["..#.....",".1...A..","...#..#.","B.2..R..",".#..#...","....3.C.","...#....","........"]},
  {name:'산타 언덕', rows:[".....#..","..A.....","....1.#.",".#.R..B.","...#2...","..3..#..",".C......","....#..."]}
].map(({name,rows},id)=>{
  const plan=rows.join('')
  const locate=letters=>Array.from(letters,c=>plan.indexOf(c))
  return {id,name,plan,start:plan.indexOf('R'),gifts:locate('123'),homes:locate('ABC')}
})
const deliveryDirs=[-8,-1,8,1]


'use strict'
function adjacent(i,j,size){
 return Math.abs(i%size-j%size)+Math.abs(Math.floor(i/size)-Math.floor(j/size))===1
}
function later(callback,delay){
 const round=g
 setTimeout(()=>{if(g===round&&active())callback()},delay)
}
// 한 단계에 여러 줄이 동시에 완성되면 교차 칸은 한 번, 길이 보너스는 줄마다 계산한다.
function bonus(board){
 let extra=0
 for(let i=0;i<49;i++)for(const step of [1,7]){
  if(adjacent(i,i-step,7)&&board[i-step]===board[i])continue
  let j=i,len=1
  while(j+step<49&&adjacent(j,j+step,7)&&board[j+step]===board[i]){len++;j+=step}
  extra+=Math.max(0,len-3)
 }
 return extra
}
function setupMatch(board=freshBoard()){
 g.board=board;g.sel=null
 $('game').innerHTML='<div class="grid" id="tiles">'+g.board.map((_,i)=>'<button class="tile" tabindex="-1" data-i="'+i+'"></button>').join('')+'</div>'
 paintTiles()
 note('두 칸을 클릭하거나 이웃한 칸으로 드래그하세요.')
 const tiles=$('tiles')
 tiles.onpointerdown=e=>{
  if(!inputOK()||e.button!==0||!e.isPrimary||!e.target.matches('.tile'))return;if(e.target.disabled)return
  g.down={i:+e.target.dataset.i,x:e.clientX,y:e.clientY,id:e.pointerId}
  tiles.setPointerCapture(e.pointerId)
 }
 tiles.onpointercancel=()=>g.down=null
 tiles.onpointerup=e=>{
  let a=g.down;g.down=null
  if(!a||a.id!==e.pointerId||!inputOK())return
  const dx=e.clientX-a.x,dy=e.clientY-a.y
  if(Math.hypot(dx,dy)>12){
   const j=a.i+(Math.abs(dx)>Math.abs(dy)?Math.sign(dx):7*Math.sign(dy))
   if(j>=0&&j<49&&adjacent(a.i,j,7))exchange(a.i,j)
  }else if(g.sel!==null&&adjacent(g.sel,a.i,7))exchange(g.sel,a.i)
  else{g.sel=g.sel===a.i?null:a.i;paintTiles()}
 }
}
function paintTiles(hit=new Set()){
 Array.from($('tiles').querySelectorAll('.tile')).forEach((el,i)=>{
  const kind=ornaments.indexOf(g.board[i])
  const idx=[1,4,0,2,5,3][kind]
  if(el.firstElementChild?.dataset.icon!==String(idx))el.innerHTML=art(idx)
  el.setAttribute('aria-label',['종','선물','별','리본','트리','양말'][kind])
  el.className='tile'+(g.sel===i||g.pair?.includes(i)?' chosen':'')+(hit.has(i)?' match':'');el.disabled=!!g.first&&!g.first.includes(i);if(g.first&&!el.disabled)el.classList.add('guide')
 })
}
function exchange(i,j,elapsed=now()-g.begin){
 if(g.first){
  if(!g.first.includes(i)||!g.first.includes(j)||i===j)return
  if(parent.CampusClosing?.remaining()<=0)return;
  if(tutorialSession){
   g.lock=true;g.awaitingFirst=true
   tutorialSession.firstSwap([i,j])
   return
  }
  return measureTutorial(i,j)
 }
 if(elapsed>=g.end-g.begin)return
 g.inputs.push([elapsed,i,j])
 g.lock=true;g.sel=null;g.pair=[i,j]
 swapCells(g.board,i,j);paintTiles()
 const hit=matches(g.board)
 if(!hit.has(i)&&!hit.has(j)){
  swapCells(g.board,i,j)
  swapMotion(i,j,true)
  note('3개 이상 이어지는 칸을 찾아보세요.')
  later(()=>{g.pair=null;paintTiles();unlockBoard()},140)
  return
 }
 g.moves++
 swapMotion(i,j,false)
 later(()=>{g.pair=null;collect(hit,0)},95)
}
function collect(hit,stage){
 const amount=(hit.size+bonus(g.board)+stage)*100
 g.score+=amount;updateScore();paintTiles(hit);burst(hit,stage,amount)
 note((stage?'연쇄 '+stage+' · ':'')+hit.size+'개 수집　+'+amount+'점')
 later(()=>{
  const fall=dropTiles(g.board,hit);paintTiles();fallMotion(fall)
  let next=matches(g.board)
  if(next.size)later(()=>collect(next,stage+1),95)
  else unlockBoard()
 },145)
}
function unlockBoard(){
 g.lock=false
 if(phase==='settle'||now()>=g.end){finish();return}
 if(availablePair(g.board))return
 g.lock=true;g.pauseStart=now()
 cover('다시 섞는 중');note('가능한 교환이 없어 시간을 잠시 멈췄어요.')
 later(()=>{
  do{g.board=Array.from({length:49},()=>pick(ornaments))}while(!matches(g.board).size&&!availablePair(g.board))
  paintTiles();cover('')
  const pause=now()-g.pauseStart
  g.paused+=pause;g.end+=pause;g.pauseStart=0
  tutorialSession?.reshuffle()
  const next=matches(g.board)
  if(next.size)collect(next,1)
  else{g.lock=false;note('새 배치에서 계속해요.')}
 },650)
}
const shades=['#c3384b','#3269c1','#21835b'], marks=['♥','◆','✚'],inks=['빨강','파랑','초록']
function setupSort(){
 $('game').innerHTML='<div id="sorter"><div id="gift" class="parcel"></div>'+inks.map((c,i)=>'<div class="bin" aria-label="'+c+' 상자">'+art(12+i)+'</div>').join('')+'</div>'
 note('선물의 절반 이상을 같은 상자에 넣으세요.')
 newParcel()
 const el=$('gift')
 el.onpointerdown=e=>{
  if(!inputOK()||!e.isPrimary||e.button!==0)return
  e.preventDefault()
  el.classList.add('lift');el.firstChild.getAnimations().forEach(a=>a.cancel());g.drag={x:e.clientX,y:e.clientY,id:e.pointerId};el.setPointerCapture(e.pointerId)
 }
 function place(e){
  el.style.transform='translate('+(e.clientX-g.drag.x)+'px,'+(e.clientY-g.drag.y)+'px)'
  const a=el.getBoundingClientRect()
  let dest=-1
  document.querySelectorAll('.bin').forEach((bin,i)=>{
   const b=bin.getBoundingClientRect()
   const overlap=Math.max(0,Math.min(a.right,b.right)-Math.max(a.left,b.left))*Math.max(0,Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top))
   const inside=overlap*2>=a.width*a.height
   bin.classList.toggle('over',inside)
   if(inside)dest=i
  })
  return dest
 }
 el.onpointermove=e=>{if(g.drag?.id===e.pointerId&&inputOK())place(e)}
 el.onpointerup=e=>{
  if(g.drag?.id!==e.pointerId||!inputOK())return
  const idx=place(e),last=el.style.transform;resetParcel()
  if(idx<0){rebound(el,last);note('상자 안에 절반 이상 넣어 주세요.');return}
  const elapsed=now()-g.begin
  if(elapsed>=20000||elapsed-(g.inputs.at(-1)?.[0]||0)<80||g.inputs.length>=240)return
  g.inputs.push([elapsed,idx])
  const good=idx===g.color
  if(good)g.correct=true
  binFeedback(idx,good)
  g.score=Math.max(0,g.score+(good?1:-1));g.moves++;updateScore()
  note(good?'정답!　+1점':'다른 상자예요.　−1점 · 최저 0점')
  newParcel()
 }
 el.onpointercancel=resetParcel
}
function resetParcel(){
 if(!$('gift'))return
 g.drag=null;$('gift').classList.remove('lift');$('gift').style.transform=''
 document.querySelectorAll('.bin').forEach(b=>b.classList.remove('over'))
}
function newParcel(){
 g.color=pick([0,1,2])
 $('gift').style.setProperty('--tone',shades[g.color])
 $('gift').innerHTML=parcel(g.color)
 $('gift').setAttribute('aria-label',inks[g.color]+' 선물')
}
// 현재 루돌프 위치에서 밀기 전후 도달 가능한 칸을 탐색한다. 다른 선물은 장애물로 유지한다.
function pathToHouse(map,pos,boxes,target){
 const staticBoxes=new Set(boxes.filter(x=>x!==target))
 const free=i=>i>=0&&i<64&&map.plan[i]!=='#'&&!staticBoxes.has(i)
 const queue=[[pos,target,[]]],seen=new Set()
 for(const [person,box,steps] of queue){
  if(seen.has(person*64+box))continue
  const walkable=new Map([[person,steps]])
  for(const [at,route] of walkable){
   seen.add(at*64+box)
   for(const d of deliveryDirs){
    const to=at+d
    if(!free(to)||!adjacent(at,to,8))continue
    if(to===box){
     const after=box+d
     if(!free(after)||!adjacent(box,after,8))continue
     if(map.homes.includes(after))return [...route,d]
     if(!seen.has(box*64+after))queue.push([box,after,[...route,d]])
    }else if(!walkable.has(to))walkable.set(to,[...route,d])
   }
  }
 }
 return null
}
function replenish(){
 while(g.boxes.length<3){
  const candidates=Array.from({length:64},(_,i)=>i).filter(i=>![0,7,56,63,g.pos,...g.boxes,...g.map.homes].includes(i)&&g.map.plan[i]!=='#')
  let added=false
  while(candidates.length){
   const idx=candidates.splice(draw(candidates.length),1)[0]
   if(pathToHouse(g.map,g.pos,g.boxes,idx)){
    g.boxes.push(idx);added=true;break
   }
  }
  if(!added)break
 }
}
function setupDelivery(){
 g.map=deliveryMaps[g.layout]
 g.pos=g.map.start;g.boxes=g.map.gifts.slice()
 $('game').innerHTML='<div class="grid" id="village"></div><div class="pad">'+[-1,-8,8,1].map((d,i)=>btn(['◀','▲','▼','▶'][i],'if(inputOK())walk('+d+')')).join('')+'</div>'
 note(g.map.name+' · 방향키로 선물을 집까지 밀어 주세요.')
 paintMap()
}
function paintMap(){
 const board=$('village')
 if(!board.childElementCount){
  board.innerHTML=Array.from({length:64},(_,i)=>{
   const kind=g.map.homes.includes(i)?' house':g.map.plan[i]==='#'?' tree':''
   return '<div data-cell="'+i+'" class="cell'+kind+'"></div>'
  }).join('')
 }
 for(let i=0;i<64;i++){
  const cell=board.children[i]
  const icon=g.pos===i?6:g.boxes.includes(i)?9:g.map.plan[i]==='#'?8:g.map.homes.includes(i)?7:null
  if((cell.firstElementChild?.dataset.icon??'')!==String(icon??''))cell.innerHTML=icon===null?'':art(icon)
 }
}
function walk(d){
 if(!deliveryDirs.includes(d))return
 const elapsed=now()-g.begin
 if(elapsed>=30000||elapsed-(g.inputs.at(-1)?.[0]??-35)<35||g.inputs.length>=750)return
 const clear=(a,b)=>b>=0&&b<64&&adjacent(a,b,8)&&g.map.plan[b]!=='#'
 const dest=g.pos+d,box=g.boxes.indexOf(dest)
 lever(d)
 if(!clear(g.pos,dest))return
 let delivered=false
 if(box!==-1){
  const next=dest+d
  if(!clear(dest,next)||g.boxes.includes(next))return
  if(g.map.homes.includes(next)){g.boxes.splice(box,1);delivered=true;g.score+=100}
  else g.boxes[box]=next
 }
 g.inputs.push([elapsed,d])
 g.pos=dest;g.moves++
 replenish();paintMap();updateScore();stepMotion(d,box!==-1,delivered)
 note((delivered?'배달 완료! +100점　':g.map.name+' · ')+g.score/100+'건 배달'+(g.boxes.length<3?' · 보충 대기':''))
}
function setupHeat(){
 $('game').innerHTML=heatScene()
 const el=$('handCrank')
 g.coolFrom=Infinity;g.budget=10
 note('빨간 손잡이를 잡고 축 주위를 돌리세요.')
 function angle(e){
  let r=el.getBoundingClientRect(),x=e.clientX-r.left-r.width/2,y=e.clientY-r.top-r.height/2
  return Math.hypot(x,y)<r.width*.17?null:Math.atan2(y,x)
 }
 el.onpointerdown=e=>{
  if(!inputOK()||!e.isPrimary||e.button!==0)return
  e.preventDefault();el.setPointerCapture(e.pointerId)
  g.drag=e.pointerId;g.previous=angle(e);el.classList.add('held')
 }
 el.onpointermove=e=>{
  if(g.drag!==e.pointerId||!inputOK())return
  const t=now()
  if(t>g.end)return live(t)
  cool(t)
  let a=angle(e),b=g.previous;g.previous=a
  if(a==null||b==null)return
  const delta=Math.atan2(Math.sin(a-b),Math.cos(a-b))
  if(!delta||Math.abs(delta)>Math.PI/2)return
  const elapsed=t-g.begin
  const cost=Math.abs(delta)*5/Math.PI
  const budget=Math.min(10,g.budget+(elapsed-(g.inputs.at(-1)?.[0]||0))*.12)
  if(cost>budget||g.inputs.length>=6000)return
  g.budget=budget-cost
  g.inputs.push([elapsed,Math.abs(delta)])
  g.angle=(g.angle||0)+delta;g.turns+=Math.abs(delta)/(Math.PI*2)
  g.heat=Math.min(100,g.heat+Math.abs(delta)*5/Math.PI)
  g.coolFrom=t+200;paintHeat()
  if(g.heat>=100-1e-8)finish(t-g.begin)
 }
 el.onpointerup=el.onpointercancel=el.onlostpointercapture=e=>{
  if(g?.drag===e.pointerId){g.drag=null;el.classList.remove('held')}
 }
 paintHeat()
}
function cool(t){
 if(g.heat>0&&t>g.coolFrom){
  g.heat=Math.max(0,g.heat-(t-g.coolFrom)/100)
  g.coolFrom=t;paintHeat(true)
 }
}
function paintHeat(cooling=false){
 updateScore()
 $('heatBar').style.strokeDasharray=g.heat+' 100'
 $('game').style.setProperty('--heat',g.heat/100)
 $('iceScene').style.setProperty('--heat',g.heat/100)
 $('handCrank').style.setProperty('--spin',(g.angle||0)+'rad')
 $('iceScene').classList.toggle('on',!cooling&&g.heat>0)
 note(cooling&&g.heat>0?'다시 얼고 있어요! 초당 −10%p':'빨간 손잡이를 돌리세요 · '+g.turns.toFixed(1)+'바퀴')
}
// Effects live outside input targets. Do not wait for animations to score or unlock.

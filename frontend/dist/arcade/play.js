'use strict'
const $=id=>document.getElementById(id), now=()=>Math.floor(performance.now()), pick=a=>a[draw(a.length)]
const modal=$('modal'),ask=$('ask')
const names=['','뒤섞인 트리 장식','산타의 선물 분류','루돌프의 선물 배달','얼어붙은 선물상자']
const tips=['','이웃한 두 칸을 클릭하거나 드래그해 가로·세로로 3개 이상 맞추세요. 장식당 100점, 긴 줄과 연쇄에는 보너스가 있어요.',
'선물을 같은 색·기호 상자에 절반 이상 넣으세요. 정답 +1점, 오답 −1점, 최저 0점이에요. 놓은 순간에 판정해요.',
'방향키를 한 번씩 눌러 선물을 집까지 밀어 주세요. 한 건당 100점, 같은 집에 여러 번 배달할 수 있어요. 나무와 모서리에 주의하세요.',
'빨간 손잡이를 잡고 축 주위를 돌리세요. 어느 방향이든 한 바퀴에 10%p씩 녹아요. 0.2초 넘게 멈추면 초당 10%p씩 다시 얼어요.']

let tutorialSession=null;
let n=Number(location.hash.slice(1)),phase='map',g=null,action='';
const play=()=>phase==='play', active=()=>play()||phase==='settle';
function btn(label,fn,cls=''){return '<button class="'+cls+'" onclick="'+fn.replaceAll('"','&quot;')+'">'+label+'</button>'}
const primary=(l,f)=>btn(l,f,'primary')
// Flat, independent artwork. Game logic uses the original item indices.
const paperIcons=(()=>{
 const rect=(x,y,w,h,r,c)=>`<rect x="`+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="'+r+'" fill="'+c+'"/>'
 const path=(d,c,stroke=c,width=0)=>`<path d="${d}" fill="${c}" stroke="${stroke}" stroke-width="${width}" stroke-linejoin="round" stroke-linecap="round"/>`
 const dot=(x,y,r,c)=>`<circle cx="${x}" cy="${y}" r="${r}" fill="${c}"/>`
 const gold='#ffbb22',blue='#3974cb',red='#de3639',white='#fff8ea',pine='#176144',ink='#502d2b'
 const gift=(c,r)=>path('M50 26Q19 26 21 12T50 21Q73 -7 79 11T50 26',r)+rect(11,26,78,66,7,c)+rect(7,22,86,16,5,c)+rect(11,50,78,10,2,r)+rect(45,22,10,70,2,r)
 const fir=rect(44,74,12,21,2,'#995627')+path('M50 8L27 32H37L17 55H29L11 79H89L71 55H83L63 32H73Z',pine,pine,7)
 const box=(c,d,sign)=>path('M5 30L16 7H114L125 30V88Q125 96 117 96H13Q5 96 5 88Z',c)+path('M14 28L21 13H109L116 28Z',d)+rect(2,28,126,10,4,c)+rect(5,38,120,4,1,d)+path(sign,white,white,3)
 return [
 path('M50 10L62 35L90 39L70 59L75 87L50 74L25 87L30 59L10 39L38 35Z',gold,gold,9),
 dot(50,79,11,'#214f94')+dot(50,16,8,blue)+path('M13 71C30 50 17 22 47 19C82 15 70 50 87 71Q93 81 80 81H20Q7 81 13 71',blue),
 path('M44 50L22 81L35 78L40 89L54 58L70 89L74 78L87 80L56 47','#de4263')+path('M49 40Q5 8 6 32L7 54Q8 73 49 52Q95 75 94 53L94 30Q92 11 49 40','#f36a82')+rect(41,34,19,23,8,'#e54b6a'),
 path('M43 20H83V61Q83 78 59 88C13 110 2 66 28 57L43 51Z',red)+rect(37,7,52,22,6,'#eedccd')+rect(37,6,52,20,6,white),
 gift('#9752ae','#ffc436'),fir,
 // Reindeer with a scarlet scarf and branch antlers.
 path('M29 82V94M48 82V94M68 81V94','none',ink,7)+dot(18,63,8,white)+rect(16,54,62,34,17,'#ab5935')+dot(31,65,3,white)+dot(41,62,3,white)+path('M55 36L40 17L42 6M40 17L30 13M74 34L84 15L82 5M84 15L94 10','none','#713e2c',6)+path('M54 36Q25 14 35 40L48 48M73 34Q105 15 92 39L78 48','#be7546')+rect(43,27,43,42,19,'#c97642')+dot(75,55,15,'#faddae')+dot(57,44,3.7,ink)+dot(81,43,3,ink)+dot(85,50,8,'#e42e2c')+path('M43 59Q52 73 74 69M48 65L32 75','none','#c92b2f',7),
 rect(14,35,72,55,3,'#be5638')+rect(68,12,11,22,2,ink)+path('M5 44L50 7L95 44','#b13837',ink,6)+path('M5 40L50 4L95 40','none',white,9)+rect(41,55,18,35,3,ink)+rect(20,55,13,16,2,gold)+rect(67,55,13,16,2,gold)+dot(50,33,7,white),
 fir+path('M50 5L23 34Q38 32 49 26Q62 34 77 34Z M18 55L26 46Q50 56 74 46L82 55Q50 67 18 55M11 78L18 69Q50 82 82 69L89 78Q50 93 11 78',white),
 gift(red,'#ffc236'),
 rect(5,1,90,98,13,'#b1e6f5')+path('M9 33L42 4H62L9 60M28 94L93 25V39L39 94','#def7fb')+path('M7 18V84Q7 97 20 97H79Q94 97 94 83V14','none','#65b5cd',5),
 path('M23 25H6Q6 57 36 59M77 25H94Q94 57 64 59','none',gold,7)+rect(44,55,12,28,2,gold)+rect(26,78,48,10,4,gold)+path('M19 15H81Q80 67 50 67T19 15',gold),
 box('#db4046','#992d33','M65 86Q22 59 47 50Q56 47 65 57Q76 45 86 52Q103 64 65 86'),
 box('#397acc','#224c92','M65 47L88 66L65 86L42 66Z'),
 box('#379565','#13623e','M59 48H71V60H85V72H71V85H59V72H45V60H59Z'),
 dot(50,50,43,white)+dot(50,50,33,'#19433c')+path('M50 27V52L68 60','none',white,8),
 ...['#db4046','#397acc','#379565'].map(c=>gift(c,'#ffc236'))
 ].map((s,i)=>'data:image/svg+xml,'+encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${i>=12&&i<=14?130:100} 100" preserveAspectRatio="none">${s}</svg>`))
})()
function art(id){return `<i class="art" data-icon="${id}" aria-hidden="true" style="background-image:url(&quot;${paperIcons[id]}&quot;)"></i>`}
async function loadRanks(game,play){
 const slot=document.querySelector('.ranks')
 if(!slot)return
 try{
  const data=await WinterProgress.game(game,play)
  if(!slot.isConnected)return
  slot.outerHTML=rankings(data)
  if(data.record)document.querySelector('.prize')?.prepend('개인 신기록! · ')
 }catch{slot.textContent='순위를 불러오지 못했어요.'}
}
function rankings(data){
 if(!data)return '<aside class="ranks">순위 불러오는 중…</aside>'
 const escapeName=name=>String(name).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
 const row=(r,label)=>`<div class="row ${label?'mine':''}"><b>${r?r.rank+'위':'—'}</b><span>${label||escapeName(r.name)}</span><b>${val(r?.value)}</b></div>`
 return `<aside class="ranks"><div class="tag">TOP 3 · 자유 플레이</div>
 ${data.top.map(r=>row(r)).join('')||'<p>아직 기록이 없어요.</p>'}${row(data.best,'내 최고')}
 ${phase==='result'?row(data.current,'이번 판'):''}</aside>`
}
function intro(i){
 return `<section class="summary"><div class="gameInfo">
  <div class="hero">${art([0,0,4,6,10][i])}</div>
  <h2>${names[i]}</h2><div class="limits">${limitSeconds()}초　·　${['','클릭 또는 드래그','마우스 드래그','방향키 또는 화면 버튼','마우스 회전'][i]}</div>
  <p>${tips[i]}</p></div>${rankings()}</section>

  <div class="actions">${i===1&&!parent.CampusTutorial&&!WinterProgress.tutorialDone?btn('첫 교환 튜토리얼','start(true)'):''}${primary('게임 시작','start()')}</div>`
}
function gameLayer(){
 return `<div class="hud"><span>${n===4?'<i class="thermo"></i>':art(11)}<b id="score" aria-label="${n===4?'해동률':'점수'}"></b></span><span>${art(15)}<b id="clock" aria-label="남은 시간">${limitSeconds().toFixed(1)}초</b></span></div>
 <div id="field"><div id="game"></div><div id="fx" aria-hidden="true"></div><div id="cover"><b>Ready</b></div></div>
 <div id="notice" role="status"></div>${btn('다시 시작','confirmRound("restart")','restart')}`
}
function show(html){
 const first=!modal.open
 modal.dataset.n=n
 modal.dataset.stage=phase
 if(first){
  modal.innerHTML=`<div class="skin" data-number="${n}"></div><div class="glass"></div>
  <div class="name">${names[n]}</div><div id="live"></div>
  <div id="knob" aria-hidden="true"></div><div id="lights" aria-hidden="true"><i></i><i></i><i></i></div>`
  modal.showModal()
  if(!reduceMotion){

   const dx=0,dy=20
   modal.animate([{transform:`translate(${dx}px,${dy}px) scale(.13)`,opacity:.2,filter:'brightness(1.5)'},{transform:'none',opacity:1,filter:'brightness(1)'}],{duration:300,easing:'cubic-bezier(.18,.82,.24,1)'})
  }
 }
 const close=phase==='result'?'':btn('닫기 ×','leave()','close')
 $('live').innerHTML=html+close
 if(phase==='ready'){pulse(0);pulse(1);pulse(2)}
 modal.scrollTop=0
}
const reduceMotion=window.matchMedia('(prefers-reduced-motion: reduce)').matches
function tween(node,frames,ms,delay=0,ease='ease-out'){
 if(!node||reduceMotion)return
 return node.animate(frames,{duration:ms,delay,easing:ease})
}
function pulse(idx){
 const node=$('lights').children[idx]
 tween(node,[{filter:'none'},{filter:'brightness(1.65)',offset:.2},{filter:'none'}],320)
}
function lever(d){
 const x=d===-1?-1:d===1?1:0,y=d===-8?-1:d===8?1:0
 tween($('knob'),[{transform:'none'},{transform:`translate(${x*16}%,${y*13}%)`,offset:.4},{transform:'none'}],165)
}


const limitSeconds=()=>[0,30,20,30,10][n]
function val(v,id=n){return v==null?'—':id===4?(v/100).toFixed(2)+'초':v.toLocaleString()+'점'}
function openGame(i){
 if(!(i>=1&&i<=4))return
 n=i;phase='intro'
 show(intro(i))
 loadRanks(i)
}

function closeGame(){
  abandon(g)
  const market=phase==='result'&&g?.tutorial;
  ask.close();modal.close();phase='map';g=null;
  parent.postMessage(market?'campus:market-guide':'campus:arcade-close',location.origin);
}
function leave(){
 if(['settle','saving','restarting'].includes(phase))return
 if(tutorialSession&&(closing||phase==='retry'))return
 if(play()&&closing)return closeGame()
 if(play())return confirmRound('exit')
 closeGame()
}
modal.oncancel=e=>{e.preventDefault();leave()}
function confirmRound(kind){
 if(!play()||!live()||g.awaitingFirst)return
 action=kind
 const timerHint=g.first?'아직 첫 교환 전이에요.':'남은 시간은 계속 흘러요.'
 ask.innerHTML='<h2>'+(kind==='exit'?'게임을 닫을까요?':'다시 시작할까요?')+'</h2><p>이번 판의 진행 상황은 사라져요.<br>'+timerHint+'</p><div class="actions">'+btn('취소','ask.close()')+primary('확인','accept()')+'</div>'

 ask.showModal()
}
async function accept(){
 if(!live())return
 ask.close()
 let again=action==='restart'
 if(tutorialSession){phase='ended';return tutorialSession.quit()}
 phase='restarting'
 await abandon(g)
 phase='ended'
 if(again)start();else closeGame()
}

let closing=false;
window.finishAtClose=()=>{
  if((!active()&&phase!=='saving')||g.first)return false;
  closing=true;
  ask.close();
  document.querySelector('.restart')?.setAttribute('disabled','');
  return true;
};
function start(tutorial=false){
 if(closing||parent.CampusClosing?.remaining()<=0)return;
 if(!['intro','result','ended'].includes(phase))return;
 ask.close();phase='ready'
 g={inputs:[],tutorial:tutorial&&n===1&&(!!tutorialSession||!WinterProgress.tutorialDone),score:0,begin:now()+2000,end:0,paused:0,lock:false,heat:0,turns:0,moves:0}
 show(gameLayer())
 document.querySelector('.restart').disabled=true
 if(g.tutorial&&!tutorialSession)beginRound()
}
function updateScore(){
 $('score').textContent=n===4?Math.floor(g.heat)+'%':String(g.score).padStart(6,'0')
}
function note(s){$('notice').textContent=s}
function cover(s){
 $('cover').innerHTML=s?'<b>'+s+'</b>':''
 if(s==='GO!'){pulse(2);$('game').classList.add('go')}
}

async function saveTutorial(){
 if(phase==='saving')return
 phase='saving'
 if($('cover'))cover('검증 중')
 else show('<div class="gameInfo"><h2>게임 결과 확인 중</h2></div>')
 try{
  const verified=await sendRound(g.campusPlay+'/finish',{inputs:g.inputs,value:g.score})
  phase='result'
  if(closing){
   show('<div class="gameInfo"><h2>게임 기록 저장 완료</h2></div>')
   parent.CampusClosing.arcadeFinished()
  }else tutorialSession.finish(verified.value)
 }catch(error){
  phase='retry'
  if(closing){
   show('<div class="gameInfo"><h2>게임 결과 확인 필요</h2></div>')
   parent.CampusClosing.arcadeFinished()
  }else if(error.status===422||error.status===409){
   tutorialSession.rejected(error.message)
  }else{
   show('<div class="gameInfo"><h2>게임 결과 확인 중</h2><p>같은 판의 결과를 다시 전송할 수 있어요.</p></div>'+
    '<div class="actions">'+primary('재시도','saveTutorial()')+btn('결과 확인','tutorialSession.checkResult()')+'</div>')
  }
 }
}
async function finish(heatTime){
 if(!active())return;
 ask.close();
 if(tutorialSession){
  if(g.campusPlay)return saveTutorial()
  phase='result';return tutorialSession.finish(g.score)
 }
 phase='saving';
 cover('검증 중')
 const success=heatTime!=null;
 const status=n!==4?'게임 종료':success?'해동 성공':'시간 만료';
 const score=n!==4?val(g.score):success?val(Math.floor(heatTime/10)):Math.floor(g.heat)+'%';
 const heater=n===4?$('game'):null;
 const round=g
 let verified
 try{
  verified=await sendRound(g.id+'/finish',{inputs:g.inputs,value:n===4?(success?Math.floor(heatTime/10):null):g.score})
 }catch(error){return roundError(round,error)}
 if(g!==round)return
 g.done=true
 phase='result'
 const result=WinterProgress.finish(n,verified,g.tutorial)
 if(result.paid && window.parent!==window)parent.postMessage({type:'campus:arcade-paid',balance:verified.wallet_balance},location.origin)
 const notice=verified.reward_status==='PENDING'?'지급 대기 중 · 자동으로 다시 처리해요':
   verified.reward_status==='EXCLUDED'?'테스트 계정은 자유 플레이 보상에서 제외돼요':
   verified.reward_status==='NONE'?'이번 판은 지급 조건을 충족하지 못했어요':'지급 상태를 확인할 수 없어요'
 const reward=g.tutorial?'튜토리얼 보상':`기본 ${result.base} + 보너스 ${result.bonus}`
 show(`<section class="summary"><div class="gameInfo">
   <div class="hero">${art(n===4&&!success?10:11)}</div>
   <h2>${status}</h2><div class="big">${score}</div>
 <div class="prize" role="status">${result.paid?`${reward}<br><strong>✦ +${result.base+result.bonus}조각</strong>`:notice}</div>
 </div>${rankings()}</section>
 <div class="actions">${g.tutorial?'':primary('재도전','start()')}${btn(g.tutorial?'기프트 마켓으로 돌아가기':'닫기','closeGame()')}</div>`);
 if(closing){
   document.querySelector('.actions').innerHTML=btn('닫고 퇴장하기','closeGame()');
   parent.CampusClosing.arcadeFinished();
 }
 if(heater)thaw(heater,success);
 loadRanks(n,g.id)
 if(verified.reward_status==='PENDING')retryPayment(round,verified.value)
}

async function retryPayment(round,value){
 for(const delay of [1500,4000,10000]){
  await new Promise(resolve=>setTimeout(resolve,delay))
  if(g!==round||phase!=='result')return
  try{
   const data=await sendRound(round.id+'/finish',{inputs:round.inputs,value})
   if(g!==round||phase!=='result')return
   if(data.reward_status==='PENDING')continue
   const reward=WinterProgress.finish(n,data,round.tutorial)
   const prize=document.querySelector('.prize')
   if(reward.paid){
    if(prize)prize.textContent='지급 완료 · +'+(reward.base+reward.bonus)+'조각'
    parent.postMessage({type:'campus:arcade-paid',balance:data.wallet_balance},location.origin)
   }else if(prize)prize.textContent=data.reward_status==='EXCLUDED'?'테스트 계정은 자유 플레이 보상에서 제외돼요':'지급 대상이 아니에요'
   return
  }catch{ /* Leave the pending notice visible. */ }
 }
}
function live(t=now()){
 if(!play())return false
 if(g.pauseStart)return true
 if(t>=g.end&&!(n===4&&t===g.end)){
  ask.close()
  if(n===1&&g.lock){$('clock').textContent='0.0초';phase='settle';note('마지막 연쇄 정산 중…')}
  else finish()
  return false
 }
 return true
}
function inputOK(){return play()&&!ask.open&&live()&&!g.lock}
function tick(){if(phase==='play'&&g.first)return;
 let t=now()
 if(phase==='ready'){
  if(t<g.begin){if(t>=g.begin-1000&&$('cover').textContent!=='GO!')cover('GO!');return}
  if(parent.CampusClosing?.remaining()<=0)return;
  beginRound();return
 }
 if(!live(t))return
 if(n===4)cool(t)
 let left=g.end-(g.pauseStart||t)
 $('clock').textContent=(Math.ceil(left/100)/10).toFixed(1)+'초'
 $('clock').classList.toggle('urgent',left<5000)
}
setInterval(tick,25)
document.addEventListener('keydown',e=>{
 if(e.altKey||e.metaKey||e.ctrlKey)return
 if(e.repeat){if(e.key.startsWith('Arrow')||e.key==='Enter'||e.key===' ')e.preventDefault();return}
 if(!modal.open){return}else if(n===3&&e.key.startsWith('Arrow')){
  e.preventDefault();if(inputOK())walk({ArrowLeft:-1,ArrowRight:1,ArrowDown:8,ArrowUp:-8}[e.key])

 }
})
if(location.hash==='#tutorial-01'){
 // The campus owns the round, the clock and settlement. Never credit WinterProgress here.
 window.CampusMatch01={
  prepare(){
   seed=crypto.getRandomValues(new Uint32Array(1))[0]
   const board=freshBoard()
   return {board:board.map(v=>ornaments.indexOf(v)).join(''),first:availablePair(board)}
  },
  mount(round,hooks){
   if(tutorialSession||typeof round.board!=='string'||!/^[0-5]{49}$/.test(round.board))throw Error('Invalid tutorial board')
   const board=Array.from(round.board,v=>ornaments[+v])
   if(Number.isInteger(round.seed)){
    // Advance the same generator through initial layout before any refill.
    seed=round.seed
    if(freshBoard().some((v,i)=>v!==board[i]))throw Error('Tutorial layout mismatch')
   }
   const pair=round.first
   if(matches(board).size||!Array.isArray(pair)||pair.length!==2||
      !pair.every(i=>Number.isInteger(i)&&i>=0&&i<49)||!adjacent(...pair,side))throw Error('Invalid first swap')
   const swapped=board.slice()
   swapCells(swapped,...pair)
   if(!matches(swapped).size)throw Error('First swap must score')
   tutorialSession=hooks
   n=1;phase='intro';start(true)
   // The campus already owns this round. Do not start another arcade session.
   g.first=pair;g.end=Infinity
   if(Number.isInteger(round.seed))g.campusPlay=round.id
   setupMatch(board);updateScore()
   phase='play';modal.dataset.stage='play';cover('')
   document.querySelector('.restart').hidden=true
   note('반짝이는 두 칸을 서로 바꿔 보세요. 첫 수집부터 30초예요!')
   return {
    acceptFirst(ms){
     if(!g.first)return
     const cells=g.first
     g.awaitingFirst=false;g.first=null;g.begin=now();g.end=g.begin+Math.max(0,ms)
     exchange(...cells,0)
    },
    syncTime(ms){g.end=now()+Math.max(0,ms)},
    requestExit(){if(!ask.open&&!g.awaitingFirst)leave()}
   }
  }
 }
}else openGame(n)

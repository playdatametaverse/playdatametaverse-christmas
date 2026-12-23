// Keep gameplay local. Only send the round boundary and the compact input trace.
let seed=0
function draw(size){
 seed=(Math.imul(seed,1664525)+1013904223)>>>0
 return Math.floor(seed*size/4294967296)
}
function requestId(){
 const bytes=crypto.getRandomValues(new Uint8Array(16))
 bytes[6]=(bytes[6]&15)|64
 bytes[8]=(bytes[8]&63)|128
 return Array.from(bytes,(v,i)=>([4,6,8,10].includes(i)?'-':'')+v.toString(16).padStart(2,'0')).join('')
}
async function sendRound(path,data={},keepalive=false){
 const csrf=document.cookie.match(/(?:^|; )campus_csrftoken=([^;]*)/)?.[1]||''
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),8000)
 try{
  const response=await fetch('/api/christmas/arcade/'+path+'/',{
   method:'POST',credentials:'same-origin',keepalive,signal:controller.signal,
   headers:{'Content-Type':'application/json','X-CSRFToken':decodeURIComponent(csrf)},
   body:JSON.stringify(data)
  })
  const result=await response.json()
  if(!response.ok)throw Object.assign(new Error(result.message||'게임 기록을 확인하지 못했어요.'),{status:response.status})
  return result
 }finally{clearTimeout(timer)}
}
function abandon(round){
 if(!round?.id||round.done)return
 round.done=true
 return sendRound(round.id+'/abort',{},true).catch(()=>{})
}
window.addEventListener('pagehide',()=>abandon(g))
function roundError(round,error){
 if(g!==round)return
 abandon(round)
 phase='ended'
 show('<div class="gameInfo"><h2>게임 확인</h2><p id="roundError"></p></div><div class="actions">'+primary('다시 시작','start()')+'</div>')
 $('roundError').textContent=error.message
 if(closing)parent.CampusClosing.arcadeFinished()
}
async function beginRound(){
 const round=g
 phase='connecting'
 cover('확인 중')
 try{
  const info=await sendRound('start',{game:n,tutorial:round.tutorial,request_uuid:requestId()})
  round.id=info.play
  if(round!==g)return abandon(round)
  seed=info.seed
  g.layout=info.layout
  ;[null,setupMatch,setupSort,setupDelivery,setupHeat][n]()
  updateScore()
  phase='play';modal.dataset.stage='play';cover('')
  g.begin=now();g.end=g.begin+limitSeconds()*1000
  if(g.tutorial){
   g.first=availablePair(g.board);g.end=Infinity
   document.querySelector('.restart').hidden=true
   note('반짝이는 두 칸을 서로 바꿔 보세요. 첫 수집부터 30초예요!')
   paintTiles()
  }else document.querySelector('.restart').disabled=false
 }catch(error){roundError(round,error)}
}
async function measureTutorial(i,j){
 const round=g
 g.lock=true
 try{
  await sendRound(g.id+'/measure')
  if(g!==round)return
  g.first=null;g.begin=now();g.end=g.begin+30000
  exchange(i,j,0)
 }catch(error){roundError(round,error)}
}

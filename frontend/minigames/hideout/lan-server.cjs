const http=require('node:http');
const fs=require('node:fs');
const {join,dirname}=require('node:path');
const {randomUUID,randomBytes,createHash,createHmac,timingSafeEqual}=require('node:crypto');
const {pointsFor,tier}=require('./rules.cjs');
const port=Number(process.env.HIDEOUT_PORT||14046),subnet=process.env.HIDEOUT_SUBNET||'192.168.0.';
const rankFile=process.env.HIDEOUT_RANK_FILE||join(__dirname,'../../..','local-data','hideout-ranks.json');
const rooms=new Map(),members=new Map();let profiles={};
try{profiles=JSON.parse(fs.readFileSync(rankFile,'utf8'));}catch(e){if(e.code!=='ENOENT')throw e;}
let saveQueue=Promise.resolve();
function saveRanks(){const data=JSON.stringify(profiles);const operation=saveQueue.then(async()=>{await fs.promises.mkdir(dirname(rankFile),{recursive:true});await fs.promises.writeFile(rankFile+'.tmp',data);await fs.promises.rename(rankFile+'.tmp',rankFile);});saveQueue=operation.catch(e=>console.error('Rank save failed:',e.message));return operation;}
const files=/^\/(?:index\.html|style\.css|avatars\.js|game\.js|lan\.js|rooms\.js|rank-badges\.js|assets\/(?:characters|winter|ranks)\/[a-zA-Z0-9_.-]+\.(?:png|webp|svg))$/;
const mime={html:'text/html; charset=utf-8',css:'text/css; charset=utf-8',js:'text/javascript; charset=utf-8',png:'image/png',webp:'image/webp',svg:'image/svg+xml'};
function reply(res,status,data={}){res.writeHead(status,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'});res.end(JSON.stringify(data));}
function signed(data){const payload=Buffer.from(JSON.stringify(data)).toString('base64url');return payload+'.'+createHmac('sha256',process.env.HIDEOUT_SHARED_SECRET).update(payload).digest('base64url');}
function verified(token,kind){try{if(!process.env.HIDEOUT_SHARED_SECRET)return null;const [payload,signature,...rest]=(token||'').split('.');if(rest.length)return null;const expected=createHmac('sha256',process.env.HIDEOUT_SHARED_SECRET).update(payload).digest(),actual=Buffer.from(signature,'base64url');if(actual.length!==expected.length||!timingSafeEqual(actual,expected))return null;const data=JSON.parse(Buffer.from(payload,'base64url'));if(data.kind!==kind||typeof data.sub!=='string'||!data.sub||data.sub.length>80||!Number.isFinite(data.exp)||data.exp<Date.now()/1000)return null;return data;}catch{return null;}}
function authenticatedAccount(req){
  const accountCookie=req.headers.cookie?.split(';').map(s=>s.trim()).find(s=>s.startsWith('hideout_account='))?.slice('hideout_account='.length);
  return verified(accountCookie,'account');
}
function identity(req,res){
  const account=authenticatedAccount(req);if(account){const key='account:'+account.sub;profiles[key]??={name:clean(account.name)||'참가자',account:true,points:0,matches:0,best:0,seekPoints:0,hidePoints:0};return key;}
  let token=req.headers.cookie?.split(';').map(s=>s.trim()).find(s=>s.startsWith('hideout_profile='))?.split('=')[1];
  if(!/^[a-f0-9]{64}$/.test(token||'')){token=randomBytes(32).toString('hex');res.setHeader('Set-Cookie',`hideout_profile=${token}; Path=/; HttpOnly; SameSite=Lax; Max-Age=31536000`);}
  const key=createHash('sha256').update(token).digest('hex');
  profiles[key]??={name:'손님 '+key.slice(0,4),points:0,matches:0,best:0,seekPoints:0,hidePoints:0};
  return key;
}
const hostId=r=>[...r.members.values()].find(m=>m.seat===0)?.id||r.members.keys().next().value;
function emit(m,type,data){if(m?.stream&&!m.stream.destroyed&&m.stream.writableLength<128000)m.stream.write('event: '+type+'\ndata: '+JSON.stringify(data)+'\n\n');}
function lobby(r){const slots=Array(5).fill(null),host=hostId(r);for(const m of r.members.values())slots[m.seat]={name:profiles[m.profile].name,ready:m.ready,rankTier:profiles[m.profile].account?tier(profiles[m.profile].points):null,rankPoints:profiles[m.profile].points};for(const m of r.members.values()){
  const swap=r.swap&&[r.swap.from,r.swap.to].includes(m.id)?{incoming:r.swap.to===m.id,name:profiles[r.members.get(r.swap.from===m.id?r.swap.to:r.swap.from)?.profile]?.name}:null;
  emit(m,'room',{roomId:r.id,name:r.name,slots,seat:m.seat,host:m.id===host,hasHost:Boolean(host),playing:r.playing,round:r.round,headStartRemainingMs:r.playing&&!r.finished?Math.max(0,r.started-Date.now()):0,swap,countdown:r.countdownAt?Math.max(0,Math.ceil((r.countdownAt-Date.now())/1000)):null,ranked:r.ranked});
}}
function cancelCountdown(r){clearTimeout(r.timer);r.timer=null;r.countdownAt=null;}
function start(r){if(r.playing||r.swap||!r.members.size||![...r.members.values()].every(m=>m.ready))return;cancelCountdown(r);r.playing=true;r.finished=false;r.endedAt=null;r.round++;r.started=Date.now()+3000;r.caught=new Map();r.captures=0;r.lastScore=0;r.ranked=r.members.size===5&&[...r.members.values()].every(m=>profiles[m.profile].account);r.participants=[...r.members.values()].map(m=>({profile:m.profile,seat:m.seat}));lobby(r);scores(r);}
function readyChanged(r){cancelCountdown(r);if(!r.playing&&!r.swap&&r.members.size&&![...r.members.values()].some(m=>m.seat===0)&&[...r.members.values()].every(m=>m.ready)){
 r.countdownAt=Date.now()+Number(process.env.HIDEOUT_COUNTDOWN_MS||3000);r.timer=setTimeout(()=>start(r),Math.max(0,r.countdownAt-Date.now()));
}lobby(r);}
function reset(r){cancelCountdown(r);r.playing=r.finished=false;r.ranked=false;for(const m of r.members.values())m.ready=false;lobby(r);}
function scoreRows(r,now=Date.now()){const elapsed=Math.min(90,Math.max(0,(now-r.started)/1000));return r.participants.map(p=>({seat:p.seat,name:profiles[p.profile].name,points:pointsFor(p.seat,r.captures,r.caught.get(p.seat)??elapsed),survivalSeconds:Math.floor(r.caught.get(p.seat)??elapsed)}));}
function scores(r,final=false){const rows=scoreRows(r,r.endedAt||Date.now());for(const m of r.members.values())emit(m,'score',{rows,final,ranked:r.ranked,round:r.round});}
async function finish(r,at){if(r.finished)return;r.finished=true;r.endedAt=at;
 if(r.ranked){const before=new Map(r.participants.map(p=>[p.profile,{...profiles[p.profile]}]));const rows=scoreRows(r,at);for(const p of r.participants){const row=rows.find(s=>s.seat===p.seat),profile=profiles[p.profile];profile.points+=row.points;profile.matches++;profile.best=Math.max(profile.best,row.points);profile[p.seat===0?'seekPoints':'hidePoints']+=row.points;}try{await saveRanks();}catch{for(const [id,previous]of before)profiles[id]=previous;r.ranked=false;}}
 scores(r,true);lobby(r);
}
function remove(m){const r=rooms.get(m.roomId);if(!r||!members.delete(m.id))return;const authority=hostId(r)===m.id;r.members.delete(m.id);if(r.swap&&[r.swap.from,r.swap.to].includes(m.id))r.swap=null;
 if(!r.members.size){cancelCountdown(r);rooms.delete(r.id);}else if(r.playing&&!r.finished){r.ranked=false;if(authority){for(const peer of r.members.values())emit(peer,'notice',{message:'진행 담당자가 나가 라운드를 중단했어요. 준비 후 다시 시작해 주세요.'});reset(r);}else lobby(r);}else readyChanged(r);
}
async function body(req){let size=0;const chunks=[];for await(const c of req){size+=c.length;if(size>32000)throw Error('요청이 너무 큽니다.');chunks.push(c);}return JSON.parse(Buffer.concat(chunks).toString());}
function clean(s,max=24){return typeof s==='string'?s.replace(/[\u0000-\u001f]/g,'').trim().slice(0,max):'';}
const restrictUntil = process.env.CHRISTMAS_RESTRICT_UNTIL?.trim();
const admissionDeadline = restrictUntil ? Date.parse(restrictUntil) : 0;
if (restrictUntil && (!/(Z|[+-]\d{2}:\d{2})$/.test(restrictUntil) || !Number.isFinite(admissionDeadline))) {
  throw new Error('CHRISTMAS_RESTRICT_UNTIL requires a valid timestamp with timezone');
}
function admissionDenied(res) {
  return reply(res,403,{code:'EVENT_RESTRICTED',message:'게임은 정식 운영 시작 후 이용할 수 있습니다.'});
}

const server=http.createServer(async(req,res)=>{
 const ip=req.socket.remoteAddress?.replace(/^::ffff:/,'');if(ip!=='127.0.0.1'&&!ip?.startsWith(subnet))return reply(res,403);
 const url=new URL(req.url,'http://localhost');
 if(req.method==='GET'&&url.pathname==='/lan/rooms')return reply(res,200,{rooms:[...rooms.values()].map(r=>({id:r.id,name:r.name,count:r.members.size,playing:r.playing&&!r.finished,finished:r.finished,bots:5-r.members.size}))});
 const limited = Date.now() < admissionDeadline;
 if (limited && url.pathname.startsWith('/lan/') && url.pathname !== '/lan/auth') {
   const account = authenticatedAccount(req);
   if (account?.eventUntil !== admissionDeadline) return admissionDenied(res);
 }
 if(req.method==='GET'&&url.pathname==='/lan/ranks'){const me=identity(req,res);return reply(res,200,{me:{...profiles[me],tier:tier(profiles[me].points)},rows:Object.values(profiles).filter(p=>p.matches>0).sort((a,b)=>b.points-a.points||b.best-a.best).slice(0,30).map(p=>({...p,tier:tier(p.points)}))});}
 if(req.method==='POST'&&url.pathname.startsWith('/lan/')){
  if(req.headers.origin!=='http://'+req.headers.host)return reply(res,403);
  try{
   const data=await body(req);
   if(url.pathname==='/lan/auth'){
    const ticket=verified(data.ticket,'ticket');if(!ticket||ticket.exp>Date.now()/1000+300)return reply(res,401,{message:'캠퍼스에서 게임을 다시 열어 주세요.'});
    if (limited && ticket.eventUntil !== admissionDeadline) return admissionDenied(res);
    const key='account:'+ticket.sub;profiles[key]??={points:0,matches:0,best:0,seekPoints:0,hidePoints:0};profiles[key].name=clean(ticket.name)||'참가자';profiles[key].account=true;
    res.setHeader('Set-Cookie',`hideout_account=${signed({kind:'account',sub:ticket.sub,name:profiles[key].name,eventUntil:ticket.eventUntil,exp:Math.floor(Date.now()/1000)+43200})}; Path=/; HttpOnly; SameSite=Lax; Max-Age=43200`);return reply(res,200);
   }
   const profile=identity(req,res);
   if(url.pathname==='/lan/profile'){if(profiles[profile].account)return reply(res,400,{message:'닉네임은 캠퍼스 계정 설정에서 바꿔 주세요.'});const name=clean(data.name);if(!name)return reply(res,400,{message:'닉네임을 입력해 주세요.'});profiles[profile].name=name;await saveRanks();return reply(res,200,{name});}
   if(url.pathname==='/lan/create'||url.pathname==='/lan/join'){
    if([...members.values()].some(m=>m.profile===profile))return reply(res,409,{message:'이미 다른 방에 접속 중이에요. 해당 방에서 먼저 나와 주세요.'});
    let r;if(url.pathname==='/lan/create'){
      if(rooms.size>=50)return reply(res,409,{message:'현재 방이 모두 사용 중이에요.'});
      r={id:randomUUID(),name:clean(data.name)||'성탄 숨바꼭질',members:new Map(),round:0,playing:false,finished:false,swap:null,ranked:false};rooms.set(r.id,r);
    }else r=rooms.get(data.roomId);
    if(!r)return reply(res,404,{message:'방이 없어졌어요. 목록을 새로고침해 주세요.'});
    if(r.playing||r.members.size>=5)return reply(res,409,{message:r.playing?'진행 중인 방이에요.':'방이 가득 찼어요.'});
    cancelCountdown(r);
    const preferred=data.role==='hide'?1:0,seat=[preferred,...[0,1,2,3,4].filter(x=>x!==preferred)].find(i=>![...r.members.values()].some(m=>m.seat===i));
    const m={id:randomUUID(),roomId:r.id,seat,profile,ready:false,stream:null};members.set(m.id,m);r.members.set(m.id,m);
    setTimeout(()=>{if(!m.stream)remove(m)},10000).unref();lobby(r);return reply(res,200,{id:m.id,roomId:r.id});
   }
   const m=members.get(data.id),r=m&&rooms.get(m.roomId);if(!m||!r||m.profile!==profile)return reply(res,401,{message:'방에 다시 입장해 주세요.'});
   if(url.pathname==='/lan/leave'){m.stream?.end();remove(m);return reply(res,200);}
   if(!m.stream)return reply(res,401,{message:'대기실 연결을 확인해 주세요.'});
   const type=data.type;
   if(type==='seat'&&!r.playing&&Number.isInteger(data.seat)&&data.seat>=0&&data.seat<5){
    if(m.seat===data.seat)return reply(res,200);if(r.swap)return reply(res,409,{message:'자리 교환 요청이 진행 중이에요.'});
    const other=[...r.members.values()].find(p=>p.seat===data.seat);if(other)r.swap={from:m.id,to:other.id};else{m.seat=data.seat;m.ready=false;}readyChanged(r);
   }else if(type==='swap'&&!r.playing&&r.swap&&(r.swap.to===m.id||(r.swap.from===m.id&&data.value===false))){const requester=members.get(r.swap.from);if(data.value===true&&requester&&r.swap.to===m.id){[m.seat,requester.seat]=[requester.seat,m.seat];m.ready=requester.ready=false;}r.swap=null;readyChanged(r);
   }else if(type==='ready'&&!r.playing){m.ready=!m.ready;readyChanged(r);
   }else if(type==='start'&&m.id===hostId(r)){start(r);
   }else if(type==='reset'&&r.playing&&(r.finished||m.id===hostId(r))){reset(r);
   }else if(type==='state'&&m.id===hostId(r)&&r.playing&&data.round===r.round&&data.state){
    const s=data.state;if(!Array.isArray(s.actors)||s.actors.length!==18||!['playing','ended'].includes(s.phase))return reply(res,400);
    const headStartRemainingMs=Math.max(0,r.started-Date.now());
    if(headStartRemainingMs>0&&(s.phase==='ended'||s.actors.some(a=>a.tagged)||s.shot||s.found>0||s.strikes!==3))return reply(res,409,{message:'숨는 준비 시간에는 타격할 수 없어요.'});
    const elapsed=Math.min(90,Math.max(0,(Date.now()-r.started)/1000));
    if(!r.finished){for(let seat=1;seat<=4;seat++){if(s.actors.some(a=>a.seat===seat&&a.tagged)&&!r.caught.has(seat))r.caught.set(seat,elapsed);}r.captures=r.caught.size;}
    if(s.phase==='ended'&&!r.finished){if(r.captures===4||s.strikes===0||elapsed>=90)await finish(r,Date.now());else return reply(res,400,{message:'종료 조건을 확인해 주세요.'});}
    for(const peer of r.members.values())if(peer!==m){const actors=s.actors.map(({seat,...actor})=>({...actor,mine:seat===peer.seat}));emit(peer,'state',{...s,actors,headStartRemainingMs,remaining:Math.max(0,Math.min(90,Math.ceil((r.started+90000-Date.now())/1000)))});}
    if(!r.finished&&Date.now()-r.lastScore>=1000){r.lastScore=Date.now();scores(r);}
   }else if(['input','fire','aim'].includes(type)&&r.playing&&!r.finished&&data.round===r.round&&((type==='input'&&m.seat>0)||(type!=='input'&&m.seat===0))){if(type!=='input'&&Date.now()<r.started)return reply(res,409,{message:'카운트다운이 끝난 후 수색해 주세요.'});emit(members.get(hostId(r)),'control',{type,seat:m.seat,value:data.value});}
   return reply(res,200);
  }catch(e){console.error('Hideout request failed:',e.message);return reply(res,400,{message:'요청을 처리하지 못했어요.'});}
 }
 if(req.method==='GET'&&url.pathname==='/lan/events'){
  const m=members.get(url.searchParams.get('id')),profile=identity(req,res);if(!m||m.stream||m.profile!==profile)return reply(res,401);
  const r=rooms.get(m.roomId);res.writeHead(200,{'Content-Type':'text/event-stream','Cache-Control':'no-store','X-Accel-Buffering':'no'});res.write(': connected\n\n');m.stream=res;lobby(r);
  const timer=setInterval(()=>{if(res.writableLength<128000)res.write(': keepalive\n\n');},15000);res.on('close',()=>{clearInterval(timer);remove(m)});return;
 }
 const pathname=url.pathname==='/'?'/index.html':url.pathname;if(req.method!=='GET'||!files.test(pathname))return reply(res,404);
 const file=join(__dirname,pathname.slice(1));try{const info=fs.statSync(file);if(!info.isFile())return reply(res,404);res.writeHead(200,{'Content-Type':mime[file.split('.').pop()],'Content-Length':info.size,'Cache-Control':pathname.startsWith('/assets/ranks/')?'public, max-age=31536000, immutable':'no-store'});fs.createReadStream(file).on('error',()=>res.destroy()).pipe(res);}catch{reply(res,404);}
});
server.listen(port,'0.0.0.0',()=>console.log('Christmas Hideout multi-room listening on port '+server.address().port));

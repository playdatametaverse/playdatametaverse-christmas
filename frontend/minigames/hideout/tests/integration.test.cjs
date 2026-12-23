async function waitForHunt(client){const room=await client.wait('room',r=>r.playing);await new Promise(resolve=>setTimeout(resolve,room.headStartRemainingMs+40));}
const {test,after}=require('node:test'),assert=require('node:assert/strict');
const {spawn}=require('node:child_process'),fs=require('node:fs'),path=require('node:path');
const {pointsFor,tier}=require('../rules.cjs');
const root=path.resolve(__dirname,'..');
const os=require('node:os');const tempDir=fs.mkdtempSync(path.join(os.tmpdir(),'christmas-hideout-'));const rankFile=path.join(tempDir,'ranks.json');let origin;
fs.mkdirSync(path.dirname(rankFile),{recursive:true});fs.rmSync(rankFile,{force:true});
let server;const streams=[];const secret='isolated-test-key';
async function launch(restrictUntil=''){server=spawn(process.execPath,[path.join(root,'lan-server.cjs')],{cwd:root,env:{...process.env,HIDEOUT_SHARED_SECRET:secret,HIDEOUT_PORT:'0',HIDEOUT_RANK_FILE:rankFile,HIDEOUT_COUNTDOWN_MS:'100',CHRISTMAS_RESTRICT_UNTIL:restrictUntil}});server.stderr.on('data',d=>process.stderr.write(d));await new Promise((resolve,reject)=>{server.stdout.once('data',data=>{const port=/port (\d+)/.exec(data.toString())?.[1];if(!port){reject(Error('Missing listening port'));return;}origin='http://127.0.0.1:'+port;resolve();});server.once('error',reject)});}
async function account(){const c=await client();const crypto=require('node:crypto');const payload=Buffer.from(JSON.stringify({kind:'ticket',sub:crypto.randomUUID(),name:'테스트 참가자',exp:Math.floor(Date.now()/1000)+120})).toString('base64url');const ticket=payload+'.'+crypto.createHmac('sha256',secret).update(payload).digest('base64url');const res=await fetch(origin+'/lan/auth',{method:'POST',headers:{Origin:origin,'Content-Type':'application/json'},body:JSON.stringify({ticket})});assert.equal(res.status,200);const cookie=res.headers.get('set-cookie').split(';')[0];c.cookie=cookie;c.post=async(endpoint,data={})=>{const response=await fetch(origin+endpoint,{method:'POST',headers:{Origin:origin,Cookie:cookie,'Content-Type':'application/json'},body:JSON.stringify(data)});return {status:response.status,...await response.json()};};const originalJoin=c.join;c.join=async function(create,data){return originalJoin.call(this,create,data)};return c;}
async function client(){const response=await fetch(origin+'/lan/ranks');let cookie=response.headers.get('set-cookie').split(';')[0];return {get cookie(){return cookie},set cookie(value){cookie=value},events:[],async post(endpoint,data={}){const response=await fetch(origin+endpoint,{method:'POST',headers:{Origin:origin,Cookie:cookie,'Content-Type':'application/json'},body:JSON.stringify(data)});return {status:response.status,...await response.json()};},async join(create,data){const result=await this.post(create?'/lan/create':'/lan/join',data);assert.equal(result.status,200);this.id=result.id;this.roomId=result.roomId;const controller=new AbortController();streams.push(controller);const response=await fetch(origin+'/lan/events?id='+this.id,{headers:{Cookie:cookie},signal:controller.signal});assert.equal(response.status,200);(async()=>{let buffer='';try{for await(const chunk of response.body){buffer+=Buffer.from(chunk).toString();let end;while((end=buffer.indexOf('\n\n'))>=0){const block=buffer.slice(0,end);buffer=buffer.slice(end+2);const type=/event: (.+)/.exec(block)?.[1],data=/data: (.+)/.exec(block)?.[1];if(type&&data)this.events.push({type,data:JSON.parse(data)});}}}catch{}})();await this.wait('room');return result;},async wait(type,predicate=()=>true){for(let i=0;i<100;i++){const event=this.events.findLast(e=>e.type===type&&predicate(e.data));if(event)return event.data;await new Promise(r=>setTimeout(r,20));}throw Error('Missing '+type);},async command(type,value){const room=await this.wait('room');return this.post('/lan/message',{id:this.id,type,round:room.round,...(type==='seat'?{seat:value}:type==='state'?{state:value}:{value})});},async leave(){return this.post('/lan/leave',{id:this.id});}};}
test('role scoring has equal caps and counts survival only until caught',()=>{assert.equal(pointsFor(0,0,90),0);assert.equal(pointsFor(0,2,0),200);assert.equal(pointsFor(0,4,0),400);assert.equal(pointsFor(1,0,45),180);assert.equal(pointsFor(1,0,90),400);assert.equal(pointsFor(1,0,300),400);assert.equal(tier(1000),'실버');});
test('isolated rooms, bot seeker auto-start, ranked persistence and duplicate protection',async()=>{
 await launch();assert.equal((await fetch(origin+'/lan/auth',{method:'POST',headers:{Origin:origin,'Content-Type':'application/json'},body:JSON.stringify({ticket:'invalid.signature'})})).status,401);const a=await client(),b=await client();await a.join(true,{name:'A',role:'hide'});await b.join(true,{name:'B'});assert.notEqual(a.roomId,b.roomId);
 await a.command('ready');const playing=await a.wait('room',r=>r.playing);assert.equal(playing.host,true);assert.equal(playing.slots[0],null);assert.equal((await b.wait('room')).playing,false);
 const invalid=await b.post('/lan/message',{id:a.id,type:'ready'});assert.equal(invalid.status,401);
 const actors=Array.from({length:18},(_,i)=>({x:100,y:100,seat:i<4?i+1:null,tagged:i<4,dir:'down',avatar:'male-1'}));
 const snapshot={phase:'ended',actors,found:4,strikes:3,remaining:89,sampleTime:100,bursts:[],piles:[],winner:true,reason:'test'};
 assert.equal((await a.command('state',snapshot)).status,409);await new Promise(resolve=>setTimeout(resolve,playing.headStartRemainingMs+40));
 await a.command('state',snapshot);let score=await a.wait('score',s=>s.final);assert.equal(score.ranked,false);assert.equal(score.rows[0].seat,1);
 await a.leave();await b.leave();
 const five=await Promise.all(Array.from({length:5},()=>account()));await five[0].join(true,{name:'Ranked'});for(const c of five.slice(1))await c.join(false,{roomId:five[0].roomId});
 const sixth=await client();assert.equal((await sixth.post('/lan/join',{roomId:five[0].roomId})).status,409);
 for(const c of five)await c.command('ready');await five[0].command('start');await five[0].wait('room',r=>r.playing);
 assert.equal((await five[0].command('fire',{x:720,y:400})).status,409);assert.equal((await five[0].command('state',snapshot)).status,409);await waitForHunt(five[0]);
 await five[0].command('state',snapshot);score=await five[0].wait('score',s=>s.final);assert.equal(score.ranked,true);assert.equal(score.rows.find(r=>r.seat===0).points,400);
 await five[0].command('state',snapshot);const ranks=await(await fetch(origin+'/lan/ranks',{headers:{Cookie:five[0].cookie}})).json();assert.equal(ranks.me.matches,1);assert.equal(ranks.me.points,400);
 await five[0].command('reset');for(const c of five)await c.command('ready');await five[0].command('start');await five[0].wait('room',r=>r.playing&&r.round===2);
 await five[4].leave();await waitForHunt(five[0]);await five[0].command('state',snapshot);score=await five[0].wait('score',s=>s.final&&s.round===2);assert.equal(score.ranked,false);
 for(const c of five.slice(0,4))await c.leave();
 await new Promise(r=>setTimeout(r,100));assert.equal(JSON.parse(fs.readFileSync(rankFile,'utf8'))[Object.keys(JSON.parse(fs.readFileSync(rankFile,'utf8'))).find(k=>JSON.parse(fs.readFileSync(rankFile,'utf8'))[k].points===400)].matches,1);
 const savedCookie=five[0].cookie;server.kill();await new Promise(r=>server.once('exit',r));await launch();const reloaded=await(await fetch(origin+'/lan/ranks',{headers:{Cookie:savedCookie}})).json();assert.equal(reloaded.me.points,400);assert.equal(reloaded.me.matches,1);
});
test('event window requires the matching signed admission on direct entry', async () => {
  if (server) {
    server.kill();
    await new Promise(resolve => server.once('exit', resolve));
  }
  const deadline = Date.now() + 60000;
  await launch(new Date(deadline).toISOString());
  const headers = {Origin: origin, 'Content-Type': 'application/json'};
  async function post(path, data, cookie) {
    return fetch(origin + path, {
      method: 'POST', headers: {...headers, ...(cookie ? {Cookie: cookie} : {})}, body: JSON.stringify(data),
    });
  }
  assert.equal((await post('/lan/create', {})).status, 403);
  const {createHmac} = require('node:crypto');
  function ticket(eventUntil) {
    const data = {kind: 'ticket', sub: 'test-account', name: 'Tester', exp: Math.floor(Date.now() / 1000) + 120, eventUntil};
    const payload = Buffer.from(JSON.stringify(data)).toString('base64url');
    return payload + '.' + createHmac('sha256', secret).update(payload).digest('base64url');
  }
  assert.equal((await post('/lan/auth', {ticket: ticket(null)})).status, 403);
  const auth = await post('/lan/auth', {ticket: ticket(deadline)});
  assert.equal(auth.status, 200);
  assert.equal((await post('/lan/create', {name: 'Allowed'}, auth.headers.get('set-cookie').split(';')[0])).status, 200);
});
after(()=>{for(const stream of streams)stream.abort();server?.kill();assert.equal(path.dirname(tempDir),os.tmpdir());assert.ok(path.basename(tempDir).startsWith('christmas-hideout-'));fs.rmSync(tempDir,{recursive:true,force:true});});

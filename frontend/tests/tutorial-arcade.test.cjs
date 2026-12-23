const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const source = path => fs.readFileSync(require.resolve('../dist/'+path),'utf8');
const flush = () => new Promise(resolve => setImmediate(resolve));

// Run the actual match and clock scripts with an isolated clock and no rendering.
function arcade(hash='#tutorial-01') {
  let now=0;
  const timers=[], nodes={};
  const element=()=>({
    dataset:{},classList:{add(){},toggle(){}},setAttribute(){},setPointerCapture(){},
    showModal(){this.open=true;},close(){this.open=false;},children:[],
    querySelectorAll(){return this.children;},
  });
  const get=id=>nodes[id]??=element();
  get('tiles').children=Array.from({length:49},element);
  get('lights').children=Array.from({length:3},element);
  const document={getElementById:get,querySelector:get,addEventListener(){}};
  const ctx=vm.createContext({document,location:{hash},Date:{now:()=>now},performance:{now:()=>now},
    crypto:require("node:crypto").webcrypto,addEventListener(){},
    setTimeout:fn=>timers.push(fn),setInterval(){},matchMedia:()=>({matches:true})});
  ctx.window=ctx.parent=ctx;
  const run=script=>vm.runInContext(script,ctx);
  const entry=source('arcade/index.html');
  for(const [,file] of entry.matchAll(/<script src="([^"]+)"/g)) run(source('arcade/'+file.split('?')[0]));
  run('swapMotion=burst=fallMotion=()=>{}');
  return {ctx,run,get,advance(ms){now+=ms;run('tick()');},
    drain(){for(let i=0;timers.length && i<100;i++) timers.shift()(); assert.equal(timers.length,0);}};
}

test('real game uses server-confirmed first swap, finishes after cascades, never awards demo points',async()=>{
  const frames=[];
  const host={append(frame){
    const child=arcade();
    frames.push(child);
    frame.contentWindow=child.ctx;
    assert.equal(frame.src,'arcade/index.html#tutorial-01');
    queueMicrotask(()=>frame.onload());
  }};
  const window={};
  const document={body:host,createElement:()=>({remove(){},focus(){}})};
  vm.runInNewContext(source('tutorial-arcade.js'),{document,window,setTimeout,clearTimeout,performance});
  const game=window.CampusTutorialGame01;
  const round=await game.prepare();
  const swaps=[],scores=[];
  const instance=game.mount(host,{round,remainingMs:null,
    firstSwap:cells=>swaps.push(Array.from(cells)),finish:score=>scores.push(score),failed:assert.fail});
  await flush();
  const frame=frames.at(-1);
  const [a,b]=round.first;
  const grid=frame.get('tiles');
  assert.equal(grid.children.filter(t=>!t.disabled).length,2);
  frame.run('exchange(0,48)');
  assert.equal(swaps.length,0);
  frame.advance(40000);
  grid.onpointerdown({target:{matches:()=>true,dataset:{i:a}},button:0,isPrimary:true,pointerId:1,clientX:0,clientY:0});
  grid.onpointerup({pointerId:1,clientX:b===a+1?24:0,clientY:b===a+7?24:0});
  assert.deepEqual(swaps,[[a,b]]);
  assert.equal(frame.run('g.score'),0);
  assert.equal(frame.run('g.end'),Infinity);
  instance.acceptFirst(30000);
  assert.equal(frame.run('g.end'),70000);
  frame.advance(30000);
  assert.deepEqual(scores,[]);
  frame.drain();
  assert.equal(scores.length,1);
  assert.ok(scores[0]>=300);
  assert.equal(frame.run('WinterProgress.tutorialDone'),false);
  instance.destroy();
});

test('confirmed quit is sent once before collection and never completes the round',()=>{
  const frame=arcade();
  const game=frame.ctx.CampusMatch01;
  let quits=0;
  const ui=game.mount(game.prepare(),{quit:()=>quits++,finish:assert.fail});
  ui.requestExit();
  assert.equal(frame.get('ask').open,true);
  assert.match(frame.get('ask').innerHTML,/아직 첫 교환 전/);
  frame.run('accept()');
  frame.advance(50000);
  assert.equal(quits,1);
});

test('server round retries the same input trace without opening another game',async()=>{
  const frame=arcade();
  const round=frame.run("seed=37;const layout=freshBoard();({id:'native',seed:37,board:layout.map(v=>ornaments.indexOf(v)).join(''),first:availablePair(layout)})");
  const calls=[],results=[];
  frame.ctx.sendRound=async (path,data)=>{
    calls.push([path,JSON.stringify(data)]);
    if(calls.length===1)throw Error('lost reply');
    return {status:'FINISHED',value:data.value};
  };
  const game=frame.ctx.CampusMatch01.mount(round,{finish:value=>results.push(value)});
  game.acceptFirst(30000);
  frame.drain();
  frame.advance(30000);
  await flush();
  assert.equal(frame.run('phase'),'retry');
  await frame.run('saveTutorial()');
  assert.equal(calls.length,2);
  assert.deepEqual(calls[0],calls[1]);
  assert.equal(calls[0][0],'native/finish');
  assert.deepEqual(JSON.parse(calls[0][1]).inputs,[[0,...round.first]]);
  assert.equal(results.length,1);
  assert.ok(results[0]>=300);
  assert.equal(frame.run('WinterProgress.tutorialDone'),false);
});

test('integrated free play hides the standalone tutorial entry',()=>{
  const frame=arcade('#1');
  frame.ctx.CampusTutorial={};
  assert.doesNotMatch(frame.run('intro(1)'),/첫 교환 튜토리얼/);
});

test('normal arcade continues to use its own game clock and result',async()=>{
  const frame=arcade('#1');
  assert.equal(frame.ctx.CampusMatch01,undefined);
  const calls=[];
  frame.ctx.sendRound=async (path,data)=>{
    calls.push(path);
    return path==='start'?{play:'normal',seed:11}:{value:data.value,achieved:false};
  };
  frame.run('start()');
  frame.advance(2000);
  await flush();
  assert.equal(frame.run('phase'),'play');
  frame.advance(30000);
  await flush();
  assert.deepEqual(calls,['start','normal/finish']);
  assert.equal(frame.run('phase'),'result');
});

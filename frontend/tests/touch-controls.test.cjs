const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const source = require('node:fs').readFileSync(require.resolve('../dist/touch-controls.js'),'utf8');

function setup(points=5,coarse=true,userAgent='Android',device={}){
  const events=()=>({addEventListener(name,fn){this[name]=fn;}});
  const window=events(),media={...events(),matches:coarse};
  window.matchMedia=()=>media;
  const document={...events(),documentElement:{classList:{toggle(){}}},getElementById:()=>({disabled:false})};
  vm.runInNewContext(source,{window,document,navigator:{maxTouchPoints:points,userAgent,...device}});
  function button(pad){
    return {dataset:{pad},classList:{add(){},remove(){}},closest(){return this;},setPointerCapture(){},
      querySelector(){return {style:{}};},getBoundingClientRect(){return {left:0,top:0,width:100,height:100};}};
  }
  const stick=button('stick'),use=button('use'),f=button('f'),z=button('z');
  const root={...events(),querySelector:s=>({'.touch-stick':stick,'.touch-use':use,'[data-pad="f"]':f,'[data-pad="chat"]':button('chat')})[s]};
  const held=new Set(),snow={press:k=>held.add(k),release:k=>held.delete(k),stop:()=>held.clear()};
  const pad=window.CampusTouch.create({root,snow,blocked:()=>false,send(){}});
  const press=(target,pointerId,clientX=50)=>root.pointerdown({target,pointerId,button:0,clientX,clientY:50,preventDefault(){}});
  pad.sync(false,null,'outside');
  return {root,window,pad,stick,use,f,z,press,held,snow};
}

test('터치 지원과 주 입력 방식이 모두 맞을 때만 조작 패드를 표시한다',()=>{
  assert.equal(setup(0,true).root.hidden,true);
  assert.equal(setup(5,false).root.hidden,true);
  assert.equal(setup(10,true,'Windows NT 10.0').root.hidden,true);
  assert.equal(setup(5,true,'iPhone').root.hidden,false);
  assert.equal(setup().root.hidden,false);
});

test('맥북은 트랙패드가 터치로 감지돼도 PC 모드를 유지한다',()=>{
  for(const coarse of [true,false]){
    assert.ok(setup(5,coarse,'Macintosh',{platform:'MacIntel'}).root.hidden);
  }
  assert.equal(setup(5,true,'Macintosh',{platform:'MacIntel',standalone:false}).root.hidden,false);
});

test('상호작용 대상과 눈더미 근처에서만 E가 보이고, 퇴장하면 F 입력이 풀린다',()=>{
  const {pad,use,f,press,held,snow}=setup();
  assert.ok(use.hidden && f.hidden);
  pad.sync(false,{action:'guide'},'outside');
  assert.equal(use.hidden,false);
  snow.nearPile=true;
  pad.sync(false,null,'packing');
  assert.ok(!use.hidden && !f.hidden);
  press(f,1);
  assert.ok(held.has('f'));
  snow.nearPile=false;
  pad.sync(false,null,'outside');
  assert.ok(use.hidden && f.hidden && !held.size);
});

test('이동과 발사를 따로 해제하고 화면 전환이나 일시 정지 시 모두 멈춘다',()=>{
  const {root,pad,window,stick,z,press,held}=setup();
  press(stick,1,52);
  assert.equal(pad.keys.size,0);
  root.pointermove({pointerId:1,clientX:61,clientY:39});
  assert.deepEqual([...pad.keys],['w','d']);
  press(z,2);
  root.pointermove({pointerId:1,clientX:80,clientY:50});
  assert.deepEqual([...pad.keys],['d','shift']);
  root.pointercancel({pointerId:2});
  assert.ok(!held.size && pad.keys.has('d'));
  press(z,3);
  window.orientationchange();
  assert.ok(!held.size && !pad.keys.size);
  press(z,4);
  pad.sync(true,null,'arena');
  assert.ok(root.hidden && !held.size);
});

test('브라우저에서 전체 화면을 거절해도 다시 시도하고 해제할 수 있다',async()=>{
  const elements={touchFullscreen:{addEventListener(name,fn){this[name]=fn;}},touchScreenHint:{},settingsDialog:{close(){}}};
  const document={
    getElementById:id=>elements[id],fullscreenEnabled:true,
    documentElement:{classList:{toggle(){}},async requestFullscreen(){throw Error('denied');}},
    addEventListener(name,fn){this[name]=fn;},
    async exitFullscreen(){this.fullscreenElement=null;this.fullscreenchange();}
  };
  const window={matchMedia:query=>({matches:query==='(pointer: coarse)',addEventListener(){}})};
  for(const userAgent of ['iPhone','iPad','Windows NT 10.0']){
    vm.runInNewContext(source,{window,document,navigator:{maxTouchPoints:5,userAgent}});
    assert.equal(elements.touchFullscreen.click,undefined);
  }
  vm.runInNewContext(source,{window,document,navigator:{maxTouchPoints:5,userAgent:'Android'}});
  const button=elements.touchFullscreen;
  await button.click();
  assert.equal(elements.touchScreenHint.hidden,false);
  document.documentElement.requestFullscreen=()=>{document.fullscreenElement=document.documentElement;document.fullscreenchange();};
  await button.click();
  assert.equal(button.textContent,'전체 화면 끄기');
  assert.equal(elements.touchScreenHint.hidden,true);
  await button.click();
  assert.equal(button.textContent,'전체 화면 켜기');
});

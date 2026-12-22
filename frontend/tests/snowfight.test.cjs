const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');

test('점프 중 발사한 눈은 본인과 상대 화면에서 발사 높이를 한 번만 반영한다',()=>{
  let now=360;
  const window={matchMedia:()=>({matches:false})};
  const document={getElementById:()=>({querySelectorAll:()=>[]})};
  for(const script of ['jump','snowfight']){
    vm.runInNewContext(fs.readFileSync(require.resolve('../dist/'+script+'.js'),'utf8'),
      {window,document,performance:{now:()=>now}});
  }
  for(const id of ['self','peer']){
    const actor={x:12,y:10,_campusJump:{started:0}};
    const presence={selfId:'self',peers:new Map([['peer',actor]])};
    const ui=window.CampusSnow.create({presence,player:id==='self'?actor:{}});
    const positions=[];
    const ctx=new Proxy({translate:(x,y)=>positions.push([x,y])},{get:(o,k)=>o[k]||(()=>{})});
    const draw=t=>ui.draw(ctx,t,(x,y)=>({x,y}),1.5,'campus');
    ui.receive({type:'snow_fire',id:'shot',actorId:id,floor:'campus',speed:400,x:10,y:10,dx:1,dy:0});
    draw(now);
    assert.deepEqual(positions,[[12,10],[0,-(15+52)*1.5]]);
    actor.x=500;
    delete actor._campusJump;
    draw(now+200);
    assert.deepEqual(positions.slice(-2),[[91,10],[0,-(15+26)*1.5]]);
    draw(now+400);
    assert.deepEqual(positions.slice(-2),[[170,10],[0,-15*1.5]]);
  }
});

test('재고 복구와 일시정지 해제 뒤에는 새 입력만 발사한다',()=>{
  const window={matchMedia:()=>({matches:false})};
  const sent=[],control={classList:{toggle(){}},style:{setProperty(){}},querySelector:()=>({})};
  const buttons=['z'].map(throwKey=>({...control,dataset:{throw:throwKey}}));
  const document={getElementById:()=>({...control,querySelectorAll:()=>buttons})};
  vm.runInNewContext(fs.readFileSync(require.resolve('../dist/snowfight.js'),'utf8'),{window,document});
  const ui=window.CampusSnow.create({presence:{connected:true},blocked:()=>false,
    notify(){},send:held=>sent.push([...held])});
  const sync=inventory=>ui.sync({arena:{zone:'arena'},main:{},snow:{inventory}});
  sync(null);ui.press('z');ui.press('f');
  sync({small:3});
  assert.deepEqual(sent,[]);
  ui.press('z');sync(null);sync({small:2});
  ui.press('f');ui.pause();
  assert.deepEqual(sent,[['z'],[],['f'],[]]);
  assert.equal(ui.held.size,0);
});

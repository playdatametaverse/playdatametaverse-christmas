const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
function preview(){
  const window={};
  vm.runInNewContext(fs.readFileSync(require.resolve('../dist/winter-progress.js'),'utf8'),{window,parent:window});
  return window.WinterProgress;
}
test('서버 지급 확정 금액만 표시하고 미확정 보상은 합산하지 않는다',()=>{
  const p=preview();
  const result=p.finish(1,{value:14000,reward_status:'PAID',reward_base:100,reward_bonus:0},true);
  assert.equal(result.base,100);assert.equal(result.bonus,0);assert.equal(p.tutorialDone,true);
  for(const status of ['PENDING','EXCLUDED','NONE',undefined]){
    const r=p.finish(2,{value:30,reward_status:status,reward_base:70,reward_bonus:50});
    assert.equal(r.paid,false);assert.equal(r.base+r.bonus,0);
  }
  assert.equal(p.finish(1,{value:14000}).current,undefined);
});
test('순위는 게임과 학습 API 응답만 사용한다',async()=>{
  const window={}, requests=[];
  const fetch=async url=>{requests.push(url);return {ok:true,json:()=>({top:[]})};};
  vm.runInNewContext(fs.readFileSync(require.resolve('../dist/winter-progress.js'),'utf8'),{window,parent:window,fetch,URLSearchParams});
  await window.WinterProgress.game(2,'abc');
  await window.WinterProgress.study('sql','advanced');
  assert.deepEqual(requests,['/api/christmas/rankings/?game=2&play=abc','/api/christmas/rankings/?subject=sql&level=advanced']);
});

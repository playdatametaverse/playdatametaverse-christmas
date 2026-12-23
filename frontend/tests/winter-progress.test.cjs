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
  assert.equal(p.finish(1,{value:14000}).current.rank,1);
  assert.equal(p.finish(1,{value:13000}).current.rank,2);
  assert.equal(p.finish(4,{value:null}).current,undefined);
});
test('학습 순위는 완료된 정답을 하루 한 번 반영한다',()=>{
  const p=preview();
  const questions=[{question_id:1,outcome:'retry_correct'},{question_id:2,outcome:'incorrect'}];
  assert.equal(p.study('sql','advanced').mine.value,0);
  assert.equal(p.completedStudy('sql','advanced',questions).mine.value,1);
  assert.equal(p.completedStudy('sql','advanced',questions).mine.value,1);
  assert.equal(p.study('sql','beginner').mine.value,0);
  assert.equal(p.study('python','advanced').mine.value,0);
});

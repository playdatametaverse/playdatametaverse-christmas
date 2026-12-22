const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
function preview(){
  const window={};
  vm.runInNewContext(fs.readFileSync(require.resolve('../dist/winter-progress.js'),'utf8'),{window,parent:window});
  return window.WinterProgress;
}
test('게임별 성과와 구간 보너스는 각 판에 한 번만 계산한다',()=>{
  const p=preview();
  for(const [game,thresholds] of [[1,[5000,7000,9000,11000,13000]],[2,[12,16,20,24,28]],[3,[600,900,1200,1500,1800]]]){
    thresholds.forEach((score,i)=>{
      assert.equal(p.finish(game,score-1,true).bonus,i*10);
      assert.equal(p.finish(game,score,true).bonus,(i+1)*10);
    });
  }
  assert.equal(p.finish(2,0,true).base,70);
  assert.equal(p.finish(2,0,false).base,0);
  assert.equal(p.finish(4,500,true).bonus,10);
  assert.equal(p.finish(4,501,true).bonus,0);
  const failed=p.finish(4,null,false);
  assert.equal(failed.current,undefined);
  assert.equal(failed.best.value,500);
  assert.equal(failed.base,0);
});
test('튜토리얼은 일반 보너스를 합산하지 않고, 동점은 공동 순위다',()=>{
  const p=preview();
  const r=p.finish(1,14000,true,true);
  assert.equal(r.balance,100);assert.equal(p.tutorialDone,true);
  assert.equal(p.finish(1,14000,true).current.rank,1);
  assert.equal(p.finish(1,13000,true).current.rank,2);
});
test('학습 순위는 완료된 정답을 하루 한 번 반영하며 시연 잔액은 변경하지 않는다',()=>{
  const p=preview();
  const questions=[{question_id:1,outcome:'retry_correct'},{question_id:2,outcome:'incorrect'}];
  assert.equal(p.study('sql','advanced').mine.value,0);
  assert.equal(p.completedStudy('sql','advanced',questions).mine.value,1);
  assert.equal(p.completedStudy('sql','advanced',questions).mine.value,1);
  assert.equal(p.study('sql','beginner').mine.value,0);
  assert.equal(p.study('python','advanced').mine.value,0);
  assert.equal(p.finish(2,0,false).balance,0);
});

// Preview adapter. Shared by the campus and its same-origin arcade frame only.
// No writes to official wallets or production rankings.
(() => {
  if (parent !== window && parent.WinterProgress) {
    window.WinterProgress = parent.WinterProgress;
    return;
  }
  const names = ['눈송이','루돌프','솔방울','별사탕','코코아','겨울밤','전나무','눈꽃','오로라','산타'];
  const examples = [[],[12400,9200,9200,5400],[25,18,12,10],[1700,1200,900,500],[455,517,632,804]];
  const games = examples.map(scores=>scores.map((value,i)=>({name:names[i],value})));
  const studies = new Map(), solved = new Set();
  let tutorialDone=false;
  function rank(rows,ascending=false) {
    const sorted=[...rows].sort((a,b)=>ascending?a.value-b.value:b.value-a.value);
    let rank=0;
    return sorted.map((row,i)=>{
      if(!i || row.value!==sorted[i-1].value)rank++;
      return {...row,rank};
    });
  }
  function game(id,current) {
    const rows=rank(games[id],id===4);
    return {top:rows.slice(0,3),best:rows.find(r=>r.mine),current:rows.find(r=>r.token===current && current)};
  }
  function finish(id,verified,tutorial=false) {
    const {value,reward_status:status}=verified;
    const token=Symbol();
    const before=game(id).best;
    if(value!==null) games[id].push({name:'나',value,mine:true,token});
    const result=game(id,token);
    const paid=status==='PAID';
    const base=paid?verified.reward_base:0, bonus=paid?verified.reward_bonus:0;
    if(tutorial && (paid||status==='PENDING'))tutorialDone=true;
    return {...result,base,bonus,paid,record:!!result.current && (!before || result.best.token===token)};
  }
  function study(subject,level) {
    const key=subject+'/'+level;
    if(!studies.has(key)) studies.set(key,names.map((name,i)=>({name,value:[42,35,35,29,23,21,17,13,10,5][i]})));
    const rows=rank(studies.get(key));
    return {top:rows.slice(0,10),mine:rows.find(r=>r.mine)||{name:'나',rank:'—',value:0}};
  }
  // Preview ranking only. Real point settlement belongs to the learning server.
  function completedStudy(subject,level,questions) {
    const date=new Date(Date.now()+9*3600000).toISOString().slice(0,10);
    let count=0;
    for(const q of questions){
      const key=[date,subject,q.question_id].join('/');
      if(!solved.has(key) && ['first_try_correct','retry_correct'].includes(q.outcome)){
        solved.add(key);
        count++;
      }
    }
    if(count){
      study(subject,level);
      const list=studies.get(subject+'/'+level);
      const old=list.findIndex(r=>r.mine);
      const value=count+(old<0?0:list.splice(old,1)[0].value);
      list.push({name:'나',value,mine:true});
    }
    return study(subject,level);
  }
  window.WinterProgress={game,finish,study,completedStudy,get tutorialDone(){return tutorialDone;}};
})();

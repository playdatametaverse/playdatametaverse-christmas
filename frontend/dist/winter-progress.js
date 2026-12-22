// Preview adapter. Shared by the campus and its same-origin arcade frame only.
// No writes to official wallets or production rankings.
(() => {
  if (parent !== window && parent.WinterProgress) {
    window.WinterProgress = parent.WinterProgress;
    return;
  }
  const names = ['눈송이','루돌프','솔방울','별사탕','코코아','겨울밤','전나무','눈꽃','오로라','산타'];
  const examples = [[],[12400,9200,9200,5400],[25,18,12,10],[1700,1200,900,500],[455,517,632,804]];
  const goals = [[],[5000,7000,9000,11000,13000],[12,16,20,24,28],[600,900,1200,1500,1800]];
  const games = examples.map(scores=>scores.map((value,i)=>({name:names[i],value})));
  const studies = new Map(), solved = new Set(), pending = new Set();
  const rates = {beginner:10, intermediate:20, advanced:30};
  let balance=0, tutorialDone=false;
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
  function finish(id,value,achieved,tutorial=false) {
    const token=Symbol();
    const before=game(id).best;
    if(value!==null) games[id].push({name:'나',value,mine:true,token});
    const result=game(id,token);
    const base=!achieved?0:tutorial?100:id===4?10:70;
    const bonus=!base||tutorial?0:id===4?(value<=500?10:0):goals[id].filter(v=>value>=v).length*10;
    if(tutorial && achieved)tutorialDone=true;
    balance+=base+bonus;
    return {...result,base,bonus,balance,record:!!result.current && (!before || result.best.token===token)};
  }
  function study(subject,level) {
    const key=subject+'/'+level;
    if(!studies.has(key)) studies.set(key,names.map((name,i)=>({name,value:[42,35,35,29,23,21,17,13,10,5][i]})));
    const rows=rank(studies.get(key));
    return {top:rows.slice(0,10),mine:rows.find(r=>r.mine)||{name:'나',rank:'—',value:0}};
  }
  function answer(subject,level,id) {
    const date=new Date(Date.now()+9*3600000).toISOString().slice(0,10);
    const key=[date,subject,id].join('/');
    const fresh=id!=null&&!solved.has(key)&&!pending.has(key);
    if(fresh)pending.add(key);
    return {points:fresh?rates[level]:0,total:pending.size*rates[level]};
  }
  function settle(subject,level) {
    const count=pending.size;
    if(count){
      study(subject,level);
      const list=studies.get(subject+'/'+level);
      const old=list.findIndex(r=>r.mine);
      const value=count+(old<0?0:list.splice(old,1)[0].value);
      list.push({name:'나',value,mine:true});
      pending.forEach(k=>solved.add(k));pending.clear();
      balance+=count*rates[level];
    }
    return {...study(subject,level),points:count?(count*rates[level]):0,balance};
  }
  window.WinterProgress={game,finish,study,answer,settle,get tutorialDone(){return tutorialDone;}};
})();

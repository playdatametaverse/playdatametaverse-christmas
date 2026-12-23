(() => {
  if (parent !== window && parent.WinterProgress) {
    window.WinterProgress = parent.WinterProgress;
    return;
  }
  let tutorialDone=false;
  async function rankings(params){
    const response=await fetch('/api/christmas/rankings/?'+new URLSearchParams(params),{cache:'no-store'});
    if(!response.ok)throw new Error('순위 조회 실패');
    return response.json();
  }
  function finish(id,verified,tutorial=false){
    const paid=verified.reward_status==='PAID';
    if(tutorial && (paid||verified.reward_status==='PENDING'))tutorialDone=true;
    return {paid,base:paid?verified.reward_base:0,bonus:paid?verified.reward_bonus:0};
  }
  window.WinterProgress={
    finish,
    game:(game,play)=>rankings(play?{game,play}:{game}),
    study:(subject,level)=>rankings({subject,level}),
    get tutorialDone(){return tutorialDone;}
  };
})();

const ROUND_SECONDS=90;
const tier=points=>points>=10000?'다이아':points>=6000?'플래티넘':points>=3000?'골드':points>=1000?'실버':'브론즈';
function pointsFor(seat,captures,aliveSeconds){
  if(seat===0)return Math.min(4,captures)*100;
  const seconds=Math.max(0,Math.min(ROUND_SECONDS,aliveSeconds));
  return Math.floor(seconds*4)+(seconds>=ROUND_SECONDS?40:0);
}
module.exports={ROUND_SECONDS,tier,pointsFor};

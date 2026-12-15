/* Small Christmas accents for the existing 3-second transfer canvas. */
(() => {
  'use strict';
  function decorate(g,{elapsed=0,reduced=false}){
    g.save();g.lineCap='round';
    g.beginPath();g.moveTo(62,35);g.bezierCurveTo(210,65,410,0,578,32);g.strokeStyle='#245c3b';g.lineWidth=9;g.stroke();g.strokeStyle='#4b8655';g.lineWidth=3;g.stroke();
    for(let i=0;i<19;i++){const x=65+i*28,y=32+Math.sin(i*.33)*9;g.fillStyle=i%5===0?'#df5c66':'#ffe8b0';g.shadowColor='#ffbf59';g.shadowBlur=reduced?0:7;g.beginPath();g.arc(x,y+5,2.6,0,Math.PI*2);g.fill();}g.shadowBlur=0;
    for(const [x,y,scale]of [[49,252,.8],[590,252,.75]]){
      g.save();g.translate(x,y);g.scale(scale,scale);g.fillStyle='#9b703f';g.fillRect(-4,-20,8,30);
      for(let tier=0;tier<3;tier++){const yy=-20-tier*25,w=34-tier*7;g.beginPath();g.moveTo(0,yy-46);g.lineTo(-w,yy);g.quadraticCurveTo(0,yy+13,w,yy);g.closePath();g.fillStyle=['#175e3e','#267348','#3e8b57'][tier];g.fill();g.strokeStyle='#e7f2df';g.lineWidth=3;g.beginPath();g.moveTo(-w*.65,yy+1);g.quadraticCurveTo(0,yy+8,w*.65,yy+1);g.stroke();}
      g.fillStyle='#ffe4a0';g.beginPath();for(let j=0;j<10;j++){const a=j*Math.PI/5-Math.PI/2,r=j%2?4:9;j?g.lineTo(Math.cos(a)*r,-117+Math.sin(a)*r):g.moveTo(Math.cos(a)*r,-117+Math.sin(a)*r);}g.closePath();g.fill();
      g.fillStyle='#b52e43';g.fillRect(-22,3,25,19);g.fillStyle='#e6c576';g.fillRect(-12,3,5,19);g.restore();
    }
    const sec=reduced?0:elapsed/1000;
    for(let i=0;i<23;i++){const x=30+(i*71.3)%580,y=20+(i*39+sec*(8+i%4*3))%280;g.fillStyle=i%2?'#effaff80':'#ffeac266';g.beginPath();g.arc(x,y,1+i%2*.6,0,Math.PI*2);g.fill();}
    g.restore();
  }
  window.CampusChristmasTransfer={decorate};
})();

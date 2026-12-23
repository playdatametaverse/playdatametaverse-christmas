(() => {
 'use strict';
 const images={};for(const key of ['suhyeon','yebin','yeongseok','songhee','huiae','jeonghun']){const im=images[key]=new Image();im.onload=()=>window.dispatchEvent(new CustomEvent('campus-seasonal-assets-ready',{detail:{}}));im.src='assets/seasonal/christmas/painted/manager-'+key+'-santa-v1.webp';}
 // Bake the desk once with the map's own wall and floor projection.
 function paintCounter(o,{g,p},base){
  const cx=o.x+o.w/2, cy=o.y+o.h/2;
  const point=(x,y,h)=>p(cx+x,cy+y,base+h);
  const gold='#efb959', light='#fff1ab', dark='#522519';
  g.save();
  g.lineJoin='round';
  g.lineCap='round';
  function path(points,fill,stroke,width=.7){
    g.beginPath();
    points.forEach(({x,y},i)=>i?g.lineTo(x,y):g.moveTo(x,y));
    if(fill){g.closePath();g.fillStyle=fill;g.fill();}
    if(stroke){g.lineWidth=width;g.strokeStyle=stroke;g.stroke();}
  }
  function box(x,y,w,d,z,h,top,front,side,edge=dark){
    const a=point(x,y,z+h),b=point(x+w,y,z+h);
    const c=point(x+w,y+d,z+h),e=point(x,y+d,z+h);
    path([e,c,point(x+w,y+d,z),point(x,y+d,z)],front,edge);
    path([c,b,point(x+w,y,z),point(x+w,y+d,z)],side,edge);
    path([a,b,c,e],top,edge);
  }
  function dot(q,r,color,ratio=1){
    g.beginPath();g.ellipse(q.x,q.y,r,r*ratio,0,0,Math.PI*2);g.fillStyle=color;g.fill();
  }
  const offset=(q,x,y)=>({x:q.x+x,y:q.y+y});
  function jewel(q,r){
    dot(q,r,'#9b4c12');dot(offset(q,0,-.4),r*.86,gold);dot(offset(q,-r*.25,-r*.4),r*.42,light);
  }
  // Recessed panels, brass rails and corner posts.
  box(-51,-18,104,40,0,1,'#37151c42','#37151c30','#37151c30',null);
  box(-50,-18,100,36,0,4,'#a16030','#632d1c','#411d14');
  box(-49,-17,98,34,4,29,'#71311e','#862331','#571623');
  for(const h of [5,30]){
    path([point(-49,17,h),point(49,17,h),point(49,-17,h)],null,gold,1.6);
  }
  for(const [x,w] of [[-42,37],[5,37]]){
    path([point(x,17,9),point(x+w,17,9),point(x+w,17,26),point(x,17,26)],'#6b1424','#e6a651');
  }
  path([point(49,10,9),point(49,-10,9),point(49,-10,26),point(49,10,26)],'#491923','#c48d50');
  for(const [x,y] of [[-50,13],[44,-19],[44,13]]){
    box(x,y,6,6,3,30,'#dda25a','#b76033','#713318');
    for(const z of [4,28])box(x-.5,y-.5,7,7,z,2,light,gold,'#be752b');
    path([point(x+3,y+6,9),point(x+3,y+6,26)],null,gold,1.2);
  }
  // Evergreen swags, warm lights and a central velvet bow.
  for(let i=0;i<=40;i++){
    const q=point(-44+2.2*i,19,30-8*Math.abs(Math.sin(Math.PI*i/20)));
    dot(q,2.7,'#063923');dot(offset(q,-.5,-1.2),1.8,i%2?'#1c6537':'#388348');
    if(i%3===0)jewel(q,1.5);
    if(i%5===2)dot(offset(q,0,1),1.5,'#e62636');
  }
  const bow=point(0,20,24);
  for(const s of [-1,1]){
    const at=(x,y)=>offset(bow,s*x,y+s*x*.58);
    path([bow,at(7,12),at(4,10),at(1,14)],'#be1626','#781021');
    path([bow,at(9,-6),at(10,4),at(6,4)],'#d72438','#721322');
    path([bow,at(8,-4)],null,'#ff8465',1);
  }
  jewel(bow,3.3);
  // Wide polished top projects on the same two axes as the wall.
  box(-55,-23,110,46,33,4,'#b46a3c','#813e22','#632719');
  path([point(-55,23,36),point(55,23,36),point(55,-23,36)],null,gold,1.5);
  box(-52,-20,104,40,37,.6,'#844126',gold,gold,gold);
  box(-12,-12,38,25,38,.8,'#124d3e','#103529','#0d362d',gold);
  // Open visitor book and brass pen.
  for(const x of [-8,6]){
    box(x,-9,14,19,39,1.7,'#fff1cd','#deb077','#ca9153','#b57b44');
    for(let j=0;j<4;j++)path([point(x+3,-5+j*3,41),point(x+11,-5+j*3,41)],null,'#ad8264',.55);
  }
  path([point(19,-6,42),point(13,7,42)],null,'#422128',1.7);
  path([point(13,7,42),point(12,9,42)],null,gold,1.4);
  const bell=point(39,3,39);
  dot(bell,7,dark,.5);dot(offset(bell,0,-1),6.4,gold,.46);
  jewel(offset(bell,0,-4),4.8);jewel(offset(bell,0,-9),1.6);
  const tree=point(-37,0,39);
  dot(tree,11,'#39140966',.53);
  box(-42,-5,10,10,39,6,'#995126','#b32b27','#732027',gold);
  for(let i=0;i<3;i++){
    const r=12-i*2.5,y=-7-i*7;
    const at=(dx,dy)=>offset(tree,dx,y+dy);
    path([at(0,-15),at(r,0),at(r*.6,0),at(r*.33,3),at(0,2),at(-r*.45,4),at(-r*.55,1),at(-r,0)],i===2?'#34804a':'#125236','#092e23');
    for(let j=-1;j<=1;j++){
      const q=at(j*r*.6,j===0?0:-2);
      if((i+j)%2)jewel(q,1.6);else dot(q,1.7,'#e62831');
    }
  }
  path(Array.from({length:10},(_,i)=>{
    const r=i%2?2.3:5,a=i*Math.PI/5;
    return offset(tree,r*Math.sin(a),-36-r*Math.cos(a));
  }),light,gold);
  g.restore();
 }
 const original=window.CampusSeasonal.paint;window.CampusSeasonal.paint=function(o,a,z=0){
  if(o.type!=='winter-manager'&&o.type!=='winter-info-desk')return original(o,a,z);
  if(o.type==='winter-info-desk'){paintCounter(o,a,z);return true;}
  const {g,p}=a,q=p(o.x+o.w/2,o.y+o.h/2,z),im=images[o.sprite];
  if(!im?.complete||!im.naturalWidth)return true;
  const h=64,w=im.naturalWidth*h/im.naturalHeight;g.save();g.drawImage(im,q.x-w/2,q.y-h,w,h);
  if(o.type==='winter-manager'){g.font='600 10px sans-serif';g.textAlign='center';const width=g.measureText(o.name).width+12;g.fillStyle='#fff7e6';g.fillRect(q.x-width/2,q.y-81,width,16);g.fillStyle='#56363e';g.fillText(o.name,q.x,q.y-69);}g.restore();return true;
 };
})();

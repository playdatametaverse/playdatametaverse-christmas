// Canvas artwork adapted from the supplied Christmas map prototype.
(()=>{
'use strict';
const cabinetArt=Array.from({length:5},(_,i)=>{
 const image=new Image();
 image.onload=()=>window.dispatchEvent(new CustomEvent('campus-seasonal-assets-ready',{detail:{}}));
 image.src='arcade/cabinets/0'+(i+1)+'.png';
 return image;
});
// Keep the two portrait openings level while the plinth follows the room wall.
const slope=.58;
const portrait=x=>`translate(${x} 22.4) matrix(1 ${slope} 0 1 0 0)`;
const facePath='M-6.25 0 C-6.25-7.1 6.25-7.1 6.25 0 Q6.25 4.1 0 4.1 Q-6.25 4.1-6.25 0Z';
const portraits=[21,59];
const cutouts=portraits.map(x=>`<path transform="${portrait(x)}" d="${facePath}" fill="black"/>`).join('');
// Use the same opening for the SVG mask and the front-facing portrait.
window.WinterPhoto={
 offsets:portraits.map(x=>x-40),
 faceY:x=>22.4-53-slope*x,
 facePath
};
const bulbs=Array.from({length:13},(_,i)=>`<use href="#bulb" x="${7+i*5.5}" y="${6+2*Math.sin(i*Math.PI/6)**2}"/>`).join('');
const boardArt=new Image();
boardArt.onload=()=>window.dispatchEvent(new CustomEvent('campus-seasonal-assets-ready',{detail:{}}));
boardArt.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="640" height="528" viewBox="0 -12 80 66">
<defs>
 <mask id="holes" maskUnits="userSpaceOnUse" x="0" y="-12" width="80" height="66"><rect y="-12" width="80" height="66" fill="white"/>${cutouts}</mask>
 <linearGradient id="fir" x2="0" y2="1"><stop stop-color="#092a36"/><stop offset=".65" stop-color="#14635c"/><stop offset="1" stop-color="#092f36"/></linearGradient>
 <linearGradient id="gold" x2=".3" y2="1"><stop stop-color="#fff7aa"/><stop offset=".45" stop-color="#ffcb63"/><stop offset="1" stop-color="#cd712c"/></linearGradient>
 <linearGradient id="fur" x2="0" y2="1"><stop stop-color="#fffdf1"/><stop offset=".6" stop-color="#ffefcf"/><stop offset="1" stop-color="#d9b18d"/></linearGradient>
 <linearGradient id="red" x2=".4" y2="1"><stop stop-color="#ff6253"/><stop offset=".55" stop-color="#dc233e"/><stop offset="1" stop-color="#901535"/></linearGradient>
 <linearGradient id="deer" x2="0" y2="1"><stop stop-color="#f5b363"/><stop offset="1" stop-color="#a64f25"/></linearGradient>
 <radialGradient id="glow"><stop stop-color="#fffec1"/><stop offset="1" stop-color="#ffb529" stop-opacity="0"/></radialGradient>
 <g id="bulb" stroke="none"><circle r="3" fill="url(#glow)"/><circle r=".9" fill="#fff8ac"/></g>
 <path id="star" d="M0-3Q.45-.5 2.4 0Q.45.5 0 3Q-.45.5-2.4 0Q-.45-.5 0-3" fill="#ffde83" stroke="none"/>
 <g id="holly" stroke="#1e4936" stroke-width=".5"><path fill="#47a061" d="M0 0L-6-1L-4-2L-5-4L-2-3L-1-5ZM0 0L5-1L4-2L5-4L2-3L1-4Z"/><circle r="1.6" fill="#e83631"/><circle cx="2" cy="-.2" r="1.2" fill="#fd6156"/></g>
 <clipPath id="inside"><rect x="2" y="-12" width="76" height="60"/></clipPath>
 <path id="twig" d="M5-7Q13-10 11-19M8-9L7-15M11-13Q15-13 16-17"/>
 <g id="antler" fill="none"><use href="#twig" stroke="#482522" stroke-width="3.6"/><use href="#twig" stroke="#bb7339" stroke-width="2"/><use href="#twig" transform="translate(-.3 -.4)" stroke="#ffcd83" stroke-width=".55"/></g>
 <path id="rim" d="M-7 0a7 6 0 1 0 14 0a7 6 0 1 0-14 0" fill="#522d29" stroke="#804126" stroke-width=".7"/>
</defs>
<g mask="url(#holes)" stroke-linejoin="round" stroke-linecap="round" stroke="#492327" stroke-width=".9">
 <rect x="1" y="1" width="78" height="50" rx="5" fill="#6e3823"/>
 <rect x="2" y="0" width="76" height="50" rx="5" fill="url(#gold)"/>
 <rect x="4" y="2" width="72" height="46" rx="4" fill="url(#fir)" stroke="#824324"/>
 <path d="M3 6Q2 0 8 0H72Q78 0 77 6L73 4Q70 8 67 4H45Q41 7 39 4H14Q12 7 10 4Z" fill="#fff8ed" stroke="#b8d7d5" stroke-width=".5"/>
 <path d="M6 6Q22 11 40 6Q56 11 74 6" fill="none" stroke="#aa7345" stroke-width=".55"/>
 ${bulbs}
 <use href="#star" x="6.5" y="27"/><use href="#star" x="39" y="15"/><use href="#star" x="72" y="40"/>
 <g clip-path="url(#inside)">
 <g transform="${portrait(21)}">
  <path fill="url(#red)" d="M-14 19Q-14 6 0 6Q11 5 13 14L13 34H-14Z"/>
  <path fill="#49202a" d="M-13 14L12 17V21L-13 18Z"/>
  <rect x="-3" y="15" width="6" height="5" rx=".9" fill="url(#gold)"/><rect x="-1.5" y="16.5" width="3" height="2" fill="#552c22" stroke="none"/>
  <path fill="url(#fur)" d="M-9-5Q-14-2-11 2Q-14 7-9 8Q-10 12-5 12Q-4 15 0 15Q4 15 5 12Q10 12 9 8Q14 7 11 2Q14-3 9-5Z"/>
  <path fill="#fffdf1" stroke="none" d="M-10 4Q-6 6 0 4Q6 6 10 4Q10 8 7 8Q6 11 3 10Q0 15-3 10Q-6 11-7 8Q-10 8-10 4"/>
  <use href="#rim"/>
  <path fill="url(#red)" d="M-10-6Q-9-16 1-18Q12-20 15-9L8-11L10-6Z"/>
  <path d="M-7-11Q-5-15 2-16" stroke="#ff9981" stroke-width="1.3" fill="none"/>
  <circle cx="14" cy="-8.5" r="3.2" fill="url(#fur)"/>
  <path fill="url(#fur)" d="M-10-5Q-14-8-10-10Q0-13 10-10Q14-8 10-5Q0-7-10-5Z"/>
  <use href="#holly" transform="translate(-7 -8) scale(.8)"/>
  <path d="M-6 5Q-4 3 0 5Q4 3 6 5Q4 9 0 6Q-4 9-6 5" fill="#fff8e7" stroke="#cb9064" stroke-width=".55"/>
 </g>
 <g transform="${portrait(59)}">
  <path d="M-12 18Q-12 7 0 6Q12 7 12 19V34H-12Z" fill="url(#deer)"/>
  <ellipse cy="20" rx="7" ry="8" fill="#ffda98"/>
  <use href="#antler"/><use href="#antler" transform="scale(-1 1)"/>
  <path fill="url(#deer)" d="M-9-5Q-16-10-17-6Q-16 0-10 0C-11 14 11 14 10 0Q16 0 17-6Q16-10 9-5Q0-14-9-5Z"/>
  <path fill="#ffb598" stroke="none" d="M-15-6Q-11-6-10-2Q-14-2-15-6M15-6Q11-6 10-2Q14-2 15-6"/>
  <path fill="#ffe0ad" d="M-7 4Q0-1 7 4Q8 10 0 10Q-8 10-7 4Z" stroke="none"/>
  <use href="#rim"/>
  <ellipse cy="6.95" rx="3.5" ry="2.65" fill="url(#red)"/><ellipse cx="-1" cy="6.3" rx="1" ry=".55" fill="#ffddd2" stroke="none"/>
  <path fill="url(#red)" d="M4 11L12 20L7 23L1 12Z"/>
  <path d="M-9 9Q0 12 9 9Q13 11 10 14Q0 17-10 14Q-13 11-9 9Z" fill="url(#red)"/>
  <path d="M-7 10L-6 14M7 10L6 14M7 18L10 16" stroke="#ffb870" stroke-width="1"/>
  <circle cy="15" r="3" fill="url(#gold)"/><path d="M-1 16H1M0 16V18" stroke-width=".7"/>
  <use href="#holly" transform="translate(8 -7) scale(.72)"/>
 </g>
 </g>
 <path d="M2 46Q9 42 14 46Q19 43 27 46H48Q55 42 60 46Q65 43 77 46V51H2Z" fill="#fffaea" stroke="#744531"/>
 <path d="M2 48H78V51H2Z" fill="#1d4d41" stroke="#eeb75c"/>
 <use href="#holly" transform="translate(40 47) scale(1.35)"/>
 <use href="#star" x="40" y="33"/><use href="#star" x="35" y="26"/>
</g></svg>`);
function cabinet(ctx,index){
 const img=cabinetArt[index];
 if(!img?.naturalWidth)return;
 ctx.drawImage(img,-71,-82,110,110);
 if(index>=4)return;
 ctx.save();
 ctx.translate(-39,-42);
 ctx.rotate(-Math.atan(.58));
 ctx.fillStyle='#102037';ctx.strokeStyle='#ffe6a3';ctx.lineWidth=.65;
 ctx.beginPath();ctx.roundRect(-6.5,-4.5,13,9,2);ctx.fill();ctx.stroke();
 ctx.fillStyle='#fff5d2';ctx.textAlign='center';ctx.textBaseline='middle';
 ctx.font='bold 7px monospace';ctx.fillText(String(index+1).padStart(2,'0'),0,.3);
 ctx.restore();
}
function school(c,project,o){

 const z=1
 function point(x,y,h=0){let p=project(x,y);return [p.x,p.y-h*z]}
 function poly(fill,...v){c.beginPath();for(let q of v)c.lineTo(...q);c.closePath();c.fillStyle=fill;c.fill()}
 function tile(x,y,w,h,up,color){poly(color,point(x,y,up),point(x+w,y,up),point(x+w,y+h,up),point(x,y+h,up))}
 function box(x,y,w,h,up,height,col,a='#965039',b='#643536'){
 let f=(i,j,k)=>point(x+i*w,y+j*h,up+k*height)
 poly(a,f(0,1,0),f(0,1,1),f(1,1,1),f(1,1,0));poly(b,f(1,0,0),f(1,0,1),f(1,1,1),f(1,1,0));tile(x,y,w,h,up+height,col)
 }
 function desk(x,y,bench){
 const timber=c.createLinearGradient(...point(x,y,0),...point(x+40,y+55,0))
 timber.addColorStop(0,'#bd6934');timber.addColorStop(.54,'#e29951');timber.addColorStop(1,'#ae582f')
 tile(x-2,y-1,48,67,0,'#08272065')
 for(let i of [3,34])for(let j of [4,50])box(x+i,y+j,5,5,0,20,'#654430')
 box(x,y,42,60,10,10,'#ddac64','#954529','#692c1c');box(x+1,y+1,40,58,12,2,'#d99e51','#e6b45c','#bb793e');box(x-1,y-1,44,62,19,4,'#e8af65','#e3a049','#b16f37')
 tile(x+2,y+2,38,56,23,timber)
 for(let j=0;j<6;j++)tile(x+4,y+6+9*j,35,.8,23,'#7b361e60')
 tile(x+6,y+6,30,48,23,'#f2c070');tile(x+7,y+7,28,46,23,'#14453d')
 for(let i of [0,1]){tile(x+12,y+15+16*i,20,15,24,'#082321');tile(x+11,y+14+16*i,19,15,24,'#fff2c9');for(let j=0;j<3;j++)tile(x+15+j*4,y+16+16*i,1,11,25,'#be9768')}
 box(x+3,y+46,9,9,23,7,'#ffda6c','#d64b40','#a73a33')
 box(x+8,y+6,9,19,23,3,'#efa144','#bc4236','#82261f')
 tile(x+11,y+6,2,19,26,'#ffe397')
 if(bench){
 for(let k=0;k<3;k++)box(x+3,y+3,13,17,26+k*3,3,['#294755','#b84430','#266052'][k],'#f7e2b8','#8c4722')
 return
 }
 box(x+50,y+18,23,24,0,9,'#833938')
 box(x+49,y+17,25,26,9,4,'#cb4e42','#ffba65')
 tile(x+52,y+19,19,22,13,'#982a34')
 box(x+70,y+17,4,26,12,13,'#ffd689','#ae5231','#803625')
 box(x+69,y+16,6,28,24,2,'#f5ce87','#cf8e49','#cb8144')
 }

 desk(o.x,o.y,o.bench);
}
const snowman={x:235,y:628};
window.paintArena=function(c,project,part){
 if(part==='snowman'){
 const p=project(snowman.x,snowman.y);
 c.save();c.translate(p.x,p.y);
 const oval=(x,y,w,h,f)=>{c.fillStyle=f;c.beginPath();c.ellipse(x,y,w,h,0,0,7);c.fill()}
 const path=(color,w,...a)=>{c.lineCap='round';c.lineJoin='round';c.strokeStyle=color;c.lineWidth=w;c.beginPath();for(let q of a)c.lineTo(...q);c.stroke()}
 function snow(x,y,r){
 let g=c.createRadialGradient(x-6,y-9,2,x,y,r)
 g.addColorStop(0,'#fff');g.addColorStop(.6,'#eefaff');g.addColorStop(.94,'#bedbea');g.addColorStop(1,'#89abc7');oval(x,y,r,r*.95,g)}
 oval(2,0,29,8,'#47779955')
 for(let d of [-1,1]){path('#733e21',3,[d*14,-30],[d*31,-39],[d*39,-51]);path('#733e21',2,[d*33,-42],[d*44,-43])}
 snow(0,-21,24);snow(0,-54,18)
 for(let x of [-8,5]){oval(x,-56,1.8,2.4,'#1f3042');oval(x+.4,-57,.56,.7,'white')}
 for(let x of [-13,11])oval(x,-51,3,1.9,'#f39c93')
 path('#d96c22',3,[-3,-52],[-11,-50]);path('#ffad31',1.8,[-3,-53],[-13,-50])
 for(let x=-2;x<=2;x++)oval(x*3-1,-45-x*x*.6,.92,.92,'#24304a')
 for(let y of [-26,-17,-8])oval(-2,y,2.4,2.3,'#233447')
 path('#ac192a',8,[10,-38],[12,-27],[17,-21]);path('#e74039',8,[-15,-39],[-5,-36],[6,-36],[16,-39])
 path('#fbd67e',2,[12,-23],[17,-27])
 c.rotate(.085);oval(-4,-67,22,4,'#172539')
 c.fillStyle='#1c3541';c.fillRect(-18,-85,28,18);oval(-4,-85,14,3,'#3a5160')
 c.fillStyle='#b51d30';c.fillRect(-18,-74,28,6);oval(-4,-86,13,2.2,'#effbff')
 oval(8,-76,6,2.4,'#288353');oval(7,-74,2.8,2.8,'#ffbf48');c.restore();return;
}

 c.save();
 const at=(x,y,h=0)=>{let p=project(x,y);return [p.x,p.y-h]}
 const rect=(x,y,w,h,f)=>{c.fillStyle=f;c.fillRect(x,y,w,h)}
 function line(col,width,...v){c.strokeStyle=col;c.lineWidth=width;c.beginPath();v.forEach(p=>c.lineTo(...p));c.stroke()}
 function plane(fn){c.save();c.transform(.707107,.410122,-.707107,.410122,project(0,0).x,project(0,0).y);fn();c.restore()}
 function ellipse(x,y,w,h,f){c.fillStyle=f;c.beginPath();c.ellipse(x,y,w,h,0,0,7);c.fill()}
 let seed=19;function rnd(){seed=seed*16807%2147483647;return seed/2147483647}
 if(part==='ground'){
 plane(()=>{
 c.save();c.beginPath();c.rect(36,42,750,898);c.rect(36,939,438,181);c.clip()
 function patch(x,y,rx,ry){
 c.save();c.translate(x,y)
 const contour=()=>{c.beginPath();for(let j=0;j<120;j++){
 let t=j*Math.PI/60,k=1+.13*Math.sin(5*t)+.07*Math.sin(9*t+.3)+.04*Math.cos(16*t)
 c.lineTo(rx*k*Math.cos(t),ry*k*Math.sin(t))}c.closePath()}
 c.translate(2,2);contour();c.fillStyle='#99bcd2';c.fill();c.translate(-2,-2)
 let g=c.createRadialGradient(-rx*.18,-ry*.15,0,0,0,rx*1.16)
 g.addColorStop(0,'#fff');g.addColorStop(.72,'#edf8ff');g.addColorStop(1,'#c0dced')
 contour();c.fillStyle=g;c.fill()
 for(let i=0;i<100;i++){
 let t=rnd()*6.28,k=.75+rnd()*.66,r=.45+rnd()**4*2.6
 ellipse(rx*Math.cos(t)*k,ry*Math.sin(t)*k,r,r,'#f3fbffdc')}
 c.restore()
 }
 for(let a of [[93,115,45,47],[66,174,18,48],[401,113,43,37],[429,183,22,52],[95,1030,47,52],[63,968,19,66],[162,1068,61,18],[393,1038,55,39],[430,980,22,51],[726,163,41,29],[748,585,26,33],[665,607,63,16],[537,904,32,24],[snowman.x,snowman.y,66,58],[284,655,30,24],[180,609,24,23]])patch(...a);c.restore()

 for(let i=0;i<14;i++)rect(585.5,643+i*10,199,10,i%2?'#b4744b':'#c5895b')
 rect(606,665,110,83,'#9f3637');rect(610,669,102,75,'#f0b871');rect(613,672,96,69,'#bf4639')
 for(let i=0;i<3;i++)rect(575+i*5,695,5,56,['#ffbe55','#ff7526','#ffb338'][i])
 rect(780,401,23,152,'#b6e5fb')
 for(let j=410;j<554;j+=20)for(let i=0;i<6;i++){
 c.save();c.translate(792,j);c.rotate(i*Math.PI/3);line('#1b7ac5',1.8,[0,0],[9,0]);line('#1b7ac5',1.2,[3,-3],[6,0],[3,3]);c.restore()}
 })

 }
 function drift(x,y,w,h){
 const [u,v]=at(x+w*.5,y+h*.5)
 ellipse(u,v+4,w*.56,h*.6,'#5580ab41')
 for(let j=0;j<3;j++)for(let i=0;i<=7;i++){
 let t=i/7,[a,b]=at(x+10+(w-20)*t,y+10+j*(h-20)/2),r=10+Math.sin(t*Math.PI)*5+rnd()*7
 let g=c.createRadialGradient(a-4,b-r,1,a,b-r*.55,r*1.22)
 g.addColorStop(0,'white');g.addColorStop(.5,'#e4f6ff');g.addColorStop(1,'#8fb7d6')
 ellipse(a,b-r*.52,r*1.22,r*.92,g)
 }}
 function board(x,y,w,h,text,size,angle){
 c.save();c.translate(x,y);c.transform(1,angle,0,1,0,0)
 rect(-w/2,-h/2,w,h,'#613824');rect(3-w/2,3-h/2,w-6,h-6,'#ebbd68');rect(5-w/2,5-h/2,w-10,h-10,'#054830')
 c.fillStyle='#ffe19a';c.textAlign='center';c.font='bold '+size+'px Georgia,serif';c.fillText(text,0,size*.34);c.restore()}

 if(part==='sign'){
 board(...at(247,44,83),290,48,'✦   SNOWBALL ARENA   ✦',18,.58)





 }else if(part==='fire'){
 let [x,y]=at(715,669),g=c.createRadialGradient(x,y,2,x,y,54);g.addColorStop(0,'#ffc14e');g.addColorStop(1,'#ffa02800');ellipse(x,y,54,34,g)
 rect(x-16,y-32,32,32,'#46292a');rect(x-14,y-30,28,27,'#bd4532');rect(x-12,y-24,24,16,'#571e20')
 for(let i=-9;i<=9;i+=6)rect(x+i,y-22,3,12,'#ffc447')
 rect(x-18,y-33,36,5,'#36343a')
 for(let i of [-6,0,6]){
 c.fillStyle=i?'#ff7737':'#ffd268';c.beginPath();c.moveTo(x+i-4,y-9);c.quadraticCurveTo(x+i-7,y-13,x+i+2,y-(i?18:22));c.quadraticCurveTo(x+i+6,y-13,x+i+3,y-9);c.fill()}
 rect(x-19,y-4,38,5,'#382729')

 }else if(part==='pile'){
 for(let y of [823,853,883,910])drift(732,y,38,24)
 let x,y
 ;[x,y]=at(708,854);line('#734323',4,[x,y],[x+13,y-41]);line('#de332b',5,[x+8,y-42],[x+18,y-39]);rect(x-7,y-11,14,13,'#da3022')
 c.save();c.translate(x+20,y+5);c.fillStyle='#922522';c.beginPath();c.moveTo(-10,-17);c.lineTo(10,-17);c.lineTo(7,0);c.lineTo(-7,0);c.fill();rect(-6,-15,3,13,'#eb5d40');ellipse(0,-17,11,4,'#bc372c');ellipse(0,-18,9,3,'#f0fbff');c.beginPath();c.arc(0,-17,9,0,Math.PI);c.strokeStyle='#ffc267';c.lineWidth=1.6;c.stroke();c.restore()

 }
 c.restore()
};
// Local coordinates in the footprint, with z measured upward from the floor.
function deliveryProps(c,project,o){
 const {x,y,w,h,type}=o;
 const pt=(u,v,z=0)=>{const q=project(x+u,y+v);return [q.x,q.y-z]};
 const brown='#51282a',gold='#f4ba50',cream='#fff0c2';
 const pine=['#439a81','#176253','#113f44'],berry=['#fd7361','#ca3242','#80263a'];
 const oak=['#e4a365','#98532e','#703b2b'],honey=['#ffe094','#e4a249','#bb6333'];
 c.save();c.lineJoin='round';c.lineCap='round';
 function face(fill,points,edge=brown,width=.65){
   c.beginPath();for(const p of points)c.lineTo(...pt(...p));c.closePath();
   c.fillStyle=fill;c.fill();
   if(edge){c.strokeStyle=edge;c.lineWidth=width;c.stroke()}
 }
 function box(u,v,z,a,b,d,col,edge=brown){
   const U=u+a,V=v+b,Z=z+d;
   face(col[1],[[u,V,z],[U,V,z],[U,V,Z],[u,V,Z]],edge);
   face(col[2],[[U,v,z],[U,V,z],[U,V,Z],[U,v,Z]],edge);
   face(col[0],[[u,v,Z],[U,v,Z],[U,V,Z],[u,V,Z]],edge);
 }
 function dot(u,v,z,r,fill,edge=brown){
   c.beginPath();c.arc(...pt(u,v,z),r,0,Math.PI*2);c.fillStyle=fill;c.fill();
   if(edge){c.strokeStyle=edge;c.lineWidth=.52;c.stroke()}
 }
 function bow(u,v,z,color){
   c.save();c.translate(...pt(u,v,z));
   for(const sign of [1,-1]){
     c.save();c.scale(sign,1);
     c.fillStyle=color;c.strokeStyle=brown;c.lineWidth=.56;c.beginPath();
     c.moveTo(0,0);c.bezierCurveTo(4,-6,7,-1,4,.3);c.lineTo(1,.6);c.lineTo(3,3);c.lineTo(.8,2.5);c.closePath();c.fill();c.stroke();c.restore();
   }
   c.restore();dot(u,v,z,1.1,cream);
 }
 function parcel(u,v,z,a,b,d,col,ribbon=cream){
   box(u,v,z,a,b,d,col);box(u-.45,v-.45,z+d-2,a+.9,b+.9,2.2,col);
   const U=u+a/2,V=v+b/2,Z=z+d+.25;
   const X=u+a+.35,Y=v+b+.35;
   face(ribbon,[[U-1,v,Z],[U+1,v,Z],[U+1,Y,Z],[U-1,Y,Z]],null);
   face(ribbon,[[u,V-1,Z],[X,V-1,Z],[X,V+1,Z],[u,V+1,Z]],null);
   face(ribbon,[[U-1,Y,z],[U+1,Y,z],[U+1,Y,Z],[U-1,Y,Z]],null);
   face(ribbon,[[X,V-1,z],[X,V+1,z],[X,V+1,Z],[X,V-1,Z]],null);
   bow(U,V,Z+.6,ribbon);
 }
 function pockets(){
   parcel(1,1,0,19,18,16,pine);parcel(2,2,16.6,15,14,12,berry,gold);
   parcel(17,13,0,17,17,14,honey,'#b32137');parcel(0,21,0,12,10,8,berry);
 }
 face('#3f22343d',[[0,1],[w,0],[w+3,h+1],[2,h+4]],null);
 if(type==='winter-packing'){
   for(const u of [2,w-7])for(const v of [2,h-6])box(u,v,0,5,4,16,oak);
   box(1,1,6,w-2,h-2,2,oak);
   for(let i=0;i<4;i++)box(6+i*16,h-12,8,14,10,5,i%2?pine:berry);
   box(0,0,14,w,h,3,oak);
   box(-1,-1,17,w+2,h+2,1,honey);
   for(let i=0;i<3;i++)box(-1,i*9-1,18,w+2,8.95,1,oak,'#97542c');
   box(0,h,13,w,1,3,pine);
   for(let i=4;i<w;i+=7)dot(i,h+1,14.4,1,i%2?cream:gold);
   parcel(3,3,19,18,16,13,berry,gold);
   parcel(16,13,19,12,11,8,pine);
   // Cutting mat, handwritten manifests and a red wax seal.
   box(30,3,19,32,20,.5,pine);
   box(32,5,19.6,13,16,.6,[cream,gold,gold]);
   for(let i=0;i<4;i++)box(34,8+2*i,20.3,8-i%3,.62,.1,[brown,brown,brown],null);
   dot(42,18,20.5,1.6,'#bc2034');
   box(47,5,19.6,13,8,2,[cream,gold,gold]);
   face('#ffe2af',[[47,5,21.7],[60,5,21.7],[53,11,21.7]],'#b47744',.4);
   box(48,17,20,10,1.3,.8,honey);
   for(let i=0;i<3;i++){
     const u=68+i*5;
     box(u,3,19,4,15,4,[berry,pine,honey][i]);
     box(u,9,19,4,2,4.2,[cream,cream,cream],null);
   }
   parcel(67,15,19,11,10,7,honey,'#a82138');
 }else if(type==='winter-parcels'){
   pockets();
 }else if(type==='winter-sleigh'){
   // Both runners and side panels follow the same projected axis.
   function side(v,front){
     c.save();c.translate(...pt(0,v));c.transform(.7071,.41012,0,1,0,0);
     const path=(data,fill,edge,line)=>{
       const p=new Path2D(data);
       if(fill){c.fillStyle=fill;c.fill(p)}
       if(edge){c.strokeStyle=edge;c.lineWidth=line;c.stroke(p)}
     };
     const runner='M9 -12C-1 -21 -5 -2 10 -2H92M24 -2L31 -15M75 -2L68 -15';
     path(runner,null,brown,4.8);path(runner,null,gold,3);path(runner,null,cream,.8);
     const panel='M18 -11Q19 -24 6 -28C-2 -34 12 -41 19 -32C32 -17 58 -18 68 -35Q75 -49 91 -44Q83 -39 86 -29Q90 -17 78 -11Z';
     path(panel,front?'#b01938':'#71192c',brown,4);
     path(panel,null,gold,2.4);
     path('M12 -33Q43 -7 70 -34Q76 -42 87 -43',null,cream,1.3);
     path('M25 -16Q51 -12 79 -17L80 -31Q60 -14 25 -16Z','#e23942');
     for(const u of [32,50,68]){
       c.save();c.translate(u,u===68?-22:-17);c.scale(1.25,1);
       path('M0 -4L1 -1L4 0L1 1L0 4L-1 1L-4 0L-1 -1Z',cream);c.restore();
     }
     c.restore();
   }
   side(3,false);
   box(17,4,11,62,h-7,5,oak);
   box(69,4,15,11,h-7,20,berry);
   box(55,5,16,17,h-9,5,pine);
   box(76,4,35,6,h-7,3,honey);
   parcel(26,7,16,18,14,13,pine);parcel(38,18,16,14,13,10,honey,'#c52137');
   side(h-3,true);
   bow(80,h-2,39,'#238364');
   dot(10,h-3,34,2.6,gold);dot(9,h-3,35,1,cream,null);
 }else if(type==='winter-stop'){
   box(11,1,0,11,11,3,pine);
   box(14,4,3,5,5,43,oak);
   box(13,3,36,7,7,2,honey);
   c.save();c.translate(...pt(16,6,46));
   c.shadowColor='#ffb727';c.shadowBlur=18;
   c.fillStyle='#ffdf78';c.fillRect(-4,-8,8,10);c.shadowBlur=0;
   c.strokeStyle='#29463c';c.lineWidth=1;c.strokeRect(-4,-8,8,10);c.strokeRect(-.3,-8,.6,10);
   c.restore();
   box(10,0,54,13,13,2,pine);box(12,2,56,9,9,2,pine);dot(16,6,59,1.8,gold);
   box(2,10,24,27,3,10,pine);bow(15,14,30,'#f33d40');
   for(const u of [1,14]){
     box(u,17,0,10,16,5,berry);box(u,17,5,10,9,8,berry);
     box(u-1,16,12,12,11,3,[cream,'#ffdcab','#d7af83']);
     box(u+1,18,15,8,7,.3,[brown,brown,brown]);
     box(u,28,5,10,4,1,[cream,cream,cream]);
   }
 }
 c.restore();
}

window.paintWinterFixture=(o,c,project)=>{
 if(o.id?.startsWith('delivery-')){deliveryProps(c,project,o);return true;}
 const {x,y,w,h,type}=o;
 if(type==='arena-fixture'){window.paintArena(c,project,o.part);return true;}
 if(type==='winter-desk'){school(c,project,o);return true;}
 const a=project(type==='winter-arcade'?x+w:x+w/2,y+h/2);
 c.save();c.translate(a.x,a.y);
 switch(type){
 case 'winter-arcade':cabinet(c,o.index);break;
 case 'winter-photo':
 if(boardArt.naturalWidth){
   c.transform(1,-slope,0,1,0,0);
   c.fillStyle='#46271538';
   c.fillRect(-38,-1,76,4);
   for(const x of [-34,29]){
     c.fillStyle='#623821';c.fillRect(x,-6,6,7);
     c.fillStyle='#e6b865';c.fillRect(x,-3,6,1);
   }
   c.drawImage(boardArt,-40,-65,80,66);
 }
 break;
 default:c.restore();return false;
 }
 c.restore();return true;
};
})();

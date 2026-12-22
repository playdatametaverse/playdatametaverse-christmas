// Canvas artwork adapted from the supplied Christmas map prototype.
(()=>{
'use strict';
const cabSize={width:62,depth:56,height:36},cabinetArt=[];
const boardArt=new Image();
boardArt.onload=()=>window.dispatchEvent(new CustomEvent('campus-seasonal-assets-ready',{detail:{}}));
boardArt.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="640" height="432" viewBox="0 0 80 54">
<defs><mask id="holes"><rect width="80" height="54" fill="white"/><ellipse cx="21" cy="23.5" rx="6.5" ry="6.5"/><ellipse cx="59" cy="23.5" rx="6.5" ry="6.5"/></mask></defs>
<g mask="url(#holes)" stroke-linejoin="round" stroke-linecap="round" stroke="#573125" stroke-width="1.2">
<path fill="#215447" d="M2 52V36Q3 30 11 31L35 31Q40 26 46 31H69Q78 30 78 37V52Z"/>
<path fill="#da2e3b" d="M6 48Q7 31 21 31Q37 31 36 48Z"/><path fill="#312328" d="M7 43H35V46H7Z"/><path fill="#ffd052" d="M18 42H24V47H18Z"/>
<path fill="#fff3db" d="M9 21Q2 28 9 32Q7 37 15 37L21 41L27 37Q34 37 33 32Q40 28 33 21Z"/>
<circle cx="21" cy="25" r="9" fill="#ad6d44"/>
<path d="M10 16Q16 1 30 6Q36 7 37 14L30 11L31 16Z" fill="#da2433"/>
<g fill="#fff7da"><rect x="8" y="13" width="26" height="5" rx="2.5"/><circle cx="36" cy="14" r="3"/></g>
<path fill="none" stroke-width="3" d="M54 17L47 10L48 4M47 10L43 7M51 13L52 7M64 17L71 10L70 4M71 10L75 7M67 13L66 7"/>
<path fill="#b86a32" d="M45 50Q46 32 59 32Q72 32 73 50Z"/><path fill="#f5cb88" d="M52 49Q53 38 59 38Q65 38 66 49Z"/>
<path fill="#bf753b" d="M48 22Q39 22 40 15Q46 14 50 18Q59 10 68 18Q73 14 78 15Q78 22 70 22C76 40 42 40 48 22Z"/>
<ellipse cx="59" cy="25" rx="8" ry="8.4" fill="#774227"/>
<rect x="48" y="35" width="22" height="4" rx="2" fill="#d92d3f"/><circle cx="59" cy="40" r="2.5" fill="#ffd262"/>
<ellipse cx="59" cy="33" rx="4" ry="2.8" fill="#fa3641"/><circle cx="58" cy="32" r="1" stroke="none" fill="white"/>
<path fill="#174136" stroke="#e9bf6c" d="M2 48H78V52H2Z"/>
<path fill="#ffdb76" stroke="none" d="M40 33L42 39L47 40L42 42L40 47L38 42L33 40L38 39Z"/>
</g></svg>`);
function cabinet(ctx,index){
 const {width,depth,height}=cabSize
 if(!cabinetArt[index]){
 const art=document.createElement('canvas');art.width=440;art.height=440
 const c=art.getContext('2d')
 c.scale(4,4);c.translate(71,82)
 const [main,light,dark,icon]=[['#c62743','#ff7781','#721931','🔔'],['#008575','#59ecc1','#064942','🎁'],['#225ac0','#78bfff','#173878','🦌'],['#0289ac','#89f5ff','#07536a','❄'],['#8740b3','#e1a0fb','#4a256d','🎨']][index]
 const ink='#162235',shell='#fff8e4',k=Math.SQRT1_2,t=.58*k,a=width/2
 function P(u,d,h){return [(u+d-depth)*k,(d-depth-u)*t-h]}
 function shape(fill,v,edge=ink,line=.65){c.beginPath();for(let p of v)c.lineTo(...P(...p));c.closePath();c.fillStyle=fill;c.fill();if(edge){c.strokeStyle=edge;c.lineWidth=line;c.stroke()}}
 function face(color,u,w,d,h,D,H,edge=ink){shape(color,[[u,d,h],[u+w,d,h],[u+w,D,H],[u,D,H]],edge)}
 function plane(d,h,drop,fn){c.save();c.transform(k,-t,k,t+drop,...P(0,d,h));fn();c.restore()}
 function circle(x,y,r,color){c.beginPath();c.arc(x,y,r,0,Math.PI*2);c.fillStyle=color;c.fill()}
 function box(x,y,w,h,r,col){c.beginPath();c.roundRect(x,y,w,h,r);c.fillStyle=col;c.fill()}
 function grad(x,y,X,Y,...colors){let g=c.createLinearGradient(x,y,X,Y);colors.forEach((v,i)=>g.addColorStop(i/(colors.length-1),v));return g}
 c.lineJoin='round'
 face('#13263240',-a-1,width+3,1,0,depth+3,0,null)
 // Short solid pedestal, curved shoulders and a slanted screen.
 shape(dark,[[-a,0,0],[-a,0,height-2],[-a,3,height],[-a,12,height],[-a,34,15],[-a,54,14],[-a,56,10],[-a,48,8],[-a,48,0]])
 shape(main,[[-a,2,3],[-a,2,33],[-a,10,34],[-a,32,14],[-a,45,11],[-a,45,3]],null)
 shape(light,[[-a,4,31],[-a,10,31],[-a,28,14],[-a,16,17]],null)
 face(dark,-a,width,48,10,48,0)
 face(main,-a+2,width-4,48,9,48,2,null)
 face(ink,-6,12,48,9,48,2,null)
 face('#ffcf63',-3,6,48,7,48,5,null)
 face(light,-a,width,0,height,10,height)
 face(main,-a,width,10,height,13,height-1)
 face(shell,-a,width,13,height-1,34,15)
 plane(13,height-1,(height-16)/21,()=>{
 box(-30,0,60,21,2,main);box(-26.7,.7,53.4,19.4,2,shell)
 box(-24,1,48,19,2,ink);box(-22,2,44,16.8,1.5,grad(0,2,0,19,'#091830',dark))
 for(let u of [-28.4,28.4])for(let i=0;i<4;i++)box(u-.65,7+2*i,1.3,1,.5,ink)
 if(index===4){
  box(-22,2,44,16.8,1.5,grad(0,2,0,19,'#161c26','#030609'))
  c.save();c.translate(0,10.6);c.scale(1,.51);c.rotate(.085)
  box(-16, -9,34,21,.6,'#000b')
  box(-17,-10.5,34,21,.5,grad(0,-10,0,11,'#fffef4','#ffefce'))
  for(const side of [-1,1]){
   c.save();c.translate(side*15,-9);c.rotate(side*.58)
   box(-5,-2.1,10,4.2,.25,'#edcc8de6');c.restore()
  }
  c.fillStyle=c.strokeStyle='#b61620';c.textAlign='center';c.textBaseline='middle'
  c.font='900 10px "Apple SD Gothic Neo","Malgun Gothic",sans-serif'
  c.lineWidth=.45;c.strokeText('수리중',0,1,31);c.fillText('수리중',0,1,31)
  c.restore();return
 }
 for(let i=1;i<14;i++)circle(i*13%40-20,i*7%15+3,.34,'#fffbd0')
 c.fillStyle='#ffffff20';c.beginPath();c.moveTo(-21,3);c.lineTo(4,3);c.lineTo(-21,10);c.fill()
 })
 if(index!==4){
 c.save();c.translate(...P(0,23,25));c.transform(1,-.44,0,1,0,0);c.textAlign='center';c.textBaseline='middle'
 c.font='900 11px Arial';c.fillStyle='white';c.fillText('0'+(index+1),-6,0)
 c.font='10px system-ui';c.fillText(icon,8,0);c.restore()
 }
 // Full width control deck with raised stick and buttons.
 face(dark,-a,width,56,14,56,10)
 face(light,-a,width,56,14,56,12,null)
 plane(34,15,1/22,()=>{
 box(-a,0,width,22,2.5,ink);box(-a+.8,.6,width-1.6,20.6,2,main)
 box(-a+2,1.6,width-4,18.5,2,shell);box(-26,3,52,14.8,2,'#deded5')
 circle(-14,10,5,ink);circle(-14,10,3.7,main)
 for(let i=0;i<3;i++){let x=5+i*7,y=11-Math.sin(i*1.4)*2;circle(x,y,3.3,ink);circle(x,y-.6,2.65,[main,'#ffc147',main][i]);circle(x-.6,y-1.4,.85,'#fff7cf')}
 })
 let [x,y]=P(-14,44,14.5);c.fillStyle=ink;c.fillRect(x-1.2,y-6,2.4,6);circle(x,y-7,3.3,ink);circle(x,y-7.4,2.7,'#ee3855');circle(x-.7,y-8.5,.9,'#ffe3ba')
 cabinetArt[index]=art
 }
 ctx.drawImage(cabinetArt[index],-71,-82,110,110)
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
window.paintWinterFixture=(o,c,project)=>{
 const {x,y,w,h,type}=o;
 if(type==='arena-fixture'){window.paintArena(c,project,o.part);return true;}
 if(type==='winter-desk'){school(c,project,o);return true;}
 const a=project(type==='winter-arcade'?x+w:x+w/2,y+h/2);
 c.save();c.translate(a.x,a.y);
 switch(type){
 case 'winter-arcade':cabinet(c,o.index);break;
 case 'winter-target':{

 c.transform(.7071,.4101,0,1,0,0)
 c.fillStyle='#543529';c.fillRect(-13,-3,26,4);c.fillRect(-3,-25,6,25)
 c.fillStyle='#c18d48';c.fillRect(-2,-19,1.5,17)
 function dot(x,y,r,col){c.fillStyle=col;c.beginPath();c.arc(x,y,r,0,7);c.fill()}
 for(let [r,col] of [[19.5,'#643928'],[18.6,'#e9b858'],[17.8,'#194535'],[15.7,'#fff2ce'],[15,'#c52738'],[12,'#fff5e0'],[9,'#c52738'],[6,'#fff5e0'],[3,'#cb2539']])dot(0,-23,r,col)
 for(let i=0;i<22;i++){let a=i*Math.PI/11;c.shadowBlur=4;c.shadowColor='#ffd25c';dot(Math.sin(a)*16.9,-23+Math.cos(a)*16.9,.87,'#fff2a4')}
 break;}
 case 'winter-lift':{

 c.transform(.7071,.4101,0,1,0,0)
 const box=(x,y,w,h,k)=>{c.fillStyle=k;c.fillRect(x,y,w,h)}
 box(-38,-63,76,64,'#392a26');box(-36,-62,72,62,'#d3a452');box(-34,-60,68,60,'#173e38')
 box(-28,-50,56,50,'#0c2322')
 for(let x of [-26,1]){let g=c.createLinearGradient(x,0,x+25,0);g.addColorStop(0,'#946f4b');g.addColorStop(.42,'#ffedc3');g.addColorStop(1,'#b5936b');box(x,-48,25,47,g);box(x+3,-45,19,41,'#65452d44')}
 box(-12,-59,24,8,'#111b21');c.fillStyle='#ffd076';c.font='bold 7px monospace';c.textAlign='center';c.fillText('18',0,-52.5)
 box(28,-31,6,12,'#e5bd77');box(28.5,-29,5,8,'#102621')
 c.strokeStyle='#ffdb85';c.lineWidth=.85;c.beginPath();c.moveTo(31,-28);c.lineTo(31,-22.8);c.moveTo(29.3,-25);c.lineTo(31,-22.8);c.lineTo(32.7,-25);c.stroke()
 break;}
 case 'winter-photo':
 if(boardArt.naturalWidth)c.drawImage(boardArt,-40,-53,80,54);
 break;
 default:c.restore();return false;
 }
 c.restore();return true;
};
})();

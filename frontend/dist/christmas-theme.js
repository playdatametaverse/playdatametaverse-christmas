/* Christmas scenery uses the existing cached sprite/depth pipeline. */
(() => {
  'use strict';
  if (window.CAMPUS_SEASON !== 'christmas' || !window.CampusSeasonal) return;
  const seasonal=window.CampusSeasonal, reduced=matchMedia('(prefers-reduced-motion: reduce)');
  let readyTimer;const readyKeys=new Set();
  const requiredArt=new Set(Object.values(window.CampusWorlds||{}).flatMap(w=>w.objects||[]).filter(o=>o.seasonalArt||o.christmasArt).map(o=>o.christmasArt||`${o.seasonalArt}-1`));
  document.documentElement.dataset.visualTheme='christmas';
  const kinds=['hero','pedestal','flowerbox','workbench','stall','cafe','gate','refill-chest','gifts','snowman','hall-sign','sleigh','lantern','wreath','reindeer','candle','snowglobe','parcels','poinsettia','toytrain','firebasket'];
  for(const kind of kinds)for(let variant=1;variant<=4;variant++){
    const key=`${kind}-${variant}`;if(!requiredArt.has(key))continue;const image=new Image();image.decoding='async';
    image.onload=()=>{readyKeys.add(key);clearTimeout(readyTimer);readyTimer=setTimeout(()=>{const keys=[...readyKeys];readyKeys.clear();window.dispatchEvent(new CustomEvent('campus-seasonal-assets-ready',{detail:{keys}}));},60);};
    image.src=key==='hero-1' ? 'assets/seasonal/christmas/painted/wish-tree-v1.webp'
      : `assets/seasonal/christmas/${key}.svg?v=20261108-snow5`;
    seasonal.art[key]=image;
    if(variant===1)seasonal.art[kind]=image;
  }
  const paintedArt={"hideout-booth-v1":"assets/seasonal/christmas/painted/hideout-booth-v1.webp","workbench-painted-v1":"assets/seasonal/christmas/painted/workbench-painted-v1.webp","stall-painted-v1":"assets/seasonal/christmas/painted/stall-painted-v1.webp","cafe-painted-v1":"assets/seasonal/christmas/painted/cafe-painted-v1.webp","reindeer-painted-v1":"assets/seasonal/christmas/painted/reindeer-painted-v1.webp","gate-painted-v1":"assets/seasonal/christmas/painted/gate-painted-v1.webp","wall-garland-v1":"assets/seasonal/christmas/painted/wall-garland-v1.webp"};
  for(const [key,url]of Object.entries(paintedArt)){
    if(!requiredArt.has(key))continue;const image=new Image();image.decoding='async';
    image.onload=()=>{readyKeys.add(key);clearTimeout(readyTimer);readyTimer=setTimeout(()=>{const keys=[...readyKeys];readyKeys.clear();window.dispatchEvent(new CustomEvent('campus-seasonal-assets-ready',{detail:{keys}}));},60);};
    image.src=url;seasonal.art[key]=image;
  }
  // Called only while a prop is baked into its sprite, never in the frame loop.
  function paintArtLight(o,{g,p},base){
    const q=p(o.x+o.w/2,o.y+o.h/2,base),s=Math.min((o.artWidth||100)/480,(o.artHeight||125)/600),key=o.christmasArt||o.seasonalArt||'',origin=q.y-(o.artHeight||125)*(o.artAnchor??.92);
    const glow=(x,y,r,color,alpha)=>{const gradient=g.createRadialGradient(x,y,0,x,y,r);gradient.addColorStop(0,`rgba(${color},${alpha})`);gradient.addColorStop(.25,`rgba(${color},${alpha*.3})`);gradient.addColorStop(1,`rgba(${color},0)`);g.fillStyle=gradient;g.beginPath();g.arc(x,y,r,0,Math.PI*2);g.fill();};
    g.save();
    if(key==='hero-1'){
      // Star and letter lights are baked into the sprite, following its actual aspect ratio.
      const h=o.artHeight,w=h*608/810;
      glow(q.x+w*.018,origin+h*.078,39,'255,213,108',.65);
      for(const [x,y] of [[.31,.37],[.56,.28],[.75,.44],[.49,.51],[.23,.61],[.82,.64],[.53,.70]]){
        glow(q.x+(x-.5)*w,origin+y*h,17,'255,216,136',.33);
      }
    }else if(key.startsWith('hero')||key.startsWith('pedestal')){
      const ts=key.startsWith('hero')?.96:.72,cy=key.startsWith('hero')?482:493;
      for(let tier=0;tier<4;tier++){const yy=-45-tier*73,ww=127-tier*23,n=7-tier;for(let j=0;j<n;j++){const xx=-ww*.7+j*ww*1.4/(n-1),y=yy-17+18*(1-(xx/ww)**2);glow(q.x+xx*ts*s,origin+(cy+y*ts)*s,9*s+3,'255,203,113',.48);}}
      glow(q.x,origin+(cy-414*ts)*s,32*s,'255,213,124',.65);
    }else if(key.startsWith('stall')||key.startsWith('cafe')){
      for(let j=0;j<7;j++)glow(q.x+(-146+j*29.5)*s,origin+(318+j*14.7)*s,15*s,'255,204,118',.45);
    }else if(['candle','firebasket','snowglobe'].some(kind=>key.startsWith(kind)))glow(q.x,q.y-95*s,60*s,'255,192,106',.25);
    g.restore();
  }
  const wishLights=[[.518,.078,13],[.34,.34,5],[.7,.39,5],[.23,.52,4],[.49,.6,6],[.82,.59,5],[.33,.75,4],[.63,.77,5]];
  seasonal.drawWishLights=function(g,o,q,t){
    if(reduced.matches||!seasonal.art['hero-1']?.naturalWidth)return;
    const h=o.artHeight,w=h*608/810;
    g.save();
    g.translate(q.x-w/2,q.y-h*o.artAnchor);
    g.fillStyle='#fffad8';
    for(const [x,y,r] of wishLights){
      const pulse=Math.max(0,Math.sin(t*.0024+x*37+y*19));
      if(!pulse)continue;
      const size=r*pulse,px=w*x,py=h*y;
      g.globalAlpha=.9*pulse;
      g.beginPath();
      g.moveTo(px,py-size*1.4);
      for(const [dx,dy] of [[1,0],[0,1.4],[-1,0],[0,-1.4]]){
        g.quadraticCurveTo(px,py,px+size*dx,py+size*dy);
      }
      g.fill();
    }
    g.restore();
  };
  const originalPaint=seasonal.paint;
  seasonal.paint=function(object,context,base=0){
    if(object.type==='christmas-wall-garland'){
      const image=seasonal.art[object.christmasArt];if(!image?.complete||!image.naturalWidth)return true;
      const {g,p}=context,alongY=object.axis==='y',span=alongY?object.h:object.w;
      const a=p(object.x,object.y,(object.mountTopZ??base+object.mountHeight)),b=p(object.x+(alongY?0:span),object.y+(alongY?span:0),(object.mountTopZ??base+object.mountHeight));
      const [sx,sy,ex,ey]=[4,192,2169,539];
      g.save();g.imageSmoothingEnabled=true;g.imageSmoothingQuality='high';g.translate(a.x,a.y);
      g.transform((b.x-a.x)/span,(b.y-a.y)/span,0,1,0,0);
      g.drawImage(image,sx,sy,ex-sx,ey-sy,0,0,span,object.decorationHeight);g.restore();return true;
    }
    if(object.christmasArt && seasonal.art[object.christmasArt]){const painted=originalPaint({...object,seasonalArt:object.christmasArt},context,base);if(!object.paintedArt)paintArtLight(object,context,base);return painted;}
    if(object.type==='winter-ribbon-lamp'){
      const {g,p,box}=context,{x,y,w,h}=object;
      box(x-3,y-3,w+6,h+6,base,7,'#e7f4ed','#8fb4a8','#537d72');
      box(x+4,y+4,4,4,base+7,88,'#186638','#0c482b','#072f22');
      const q=p(x+w/2,y+h/2,base+110);g.save();
      g.shadowColor='#ffbc4a';g.shadowBlur=35;g.fillStyle='#fff0bc';g.fillRect(q.x-8,q.y-13,16,23);g.shadowBlur=0;
      g.strokeStyle='#2b564d';g.lineWidth=2.5;g.strokeRect(q.x-9,q.y-14,18,25);
      g.beginPath();g.moveTo(q.x-13,q.y-15);g.lineTo(q.x,q.y-25);g.lineTo(q.x+13,q.y-15);g.closePath();g.fillStyle='#edf8f3';g.fill();g.stroke();
      g.fillStyle='#e52b3e';g.beginPath();g.moveTo(q.x,q.y+24);g.lineTo(q.x-9,q.y+17);g.lineTo(q.x-9,q.y+30);g.lineTo(q.x+9,q.y+17);g.lineTo(q.x+9,q.y+30);g.closePath();g.fill();g.restore();return true;
    }
    return originalPaint(object,context,base);
  };
  const originalFloor=seasonal.paintFloor;
  seasonal.paintFloor=function(data,context){
    originalFloor(data,context);
    const {g,p,plane,line}=context,zAt=(x,y)=>(data.elevationAt?.(x,y)||0)+1.5;
    // Snow stays on the surface: clipped, deterministic banks along room edges.
    const floors=(data.surfaces||data.rooms).filter(r=>!r.stair);
    g.save();
    for(const r of floors){
      const z=r.z||0,corners=[[r.x,r.y],[r.x+r.w,r.y],[r.x+r.w,r.y+r.h],[r.x,r.y+r.h]].map(([x,y])=>p(x,y,z+1));
      g.save();g.beginPath();corners.forEach((q,i)=>i?g.lineTo(q.x,q.y):g.moveTo(q.x,q.y));g.closePath();g.clip();
      const roof=data.id==='rooftop';if(!roof){g.restore();continue;}
      for(const edge of [0,1,2,3]){const length=edge%2?r.h:r.w;for(let d=0;d<length;d+=37){
        const x=edge===1?r.x+r.w:edge===3?r.x:r.x+d,y=edge===0?r.y:edge===2?r.y+r.h:r.y+d;
        const q=p(x,y,z+2);g.fillStyle=roof?'#effbff':'#d9edf2';g.beginPath();g.ellipse(q.x,q.y,15+8*Math.sin(d*.07)**2,5+4*Math.cos(d*.09)**2,0,0,Math.PI*2);g.fill();
      }}g.restore();
    }
    // Crimson rugs get evergreen and gold borders; green rugs get crimson trim.
    for(const r of data.objects.filter(o=>o.type==='rug'&&o.w>90)){
      const border=['#a20e29','#8c263c'].includes(r.color)?'#086035':'#bf1935',z=zAt(r.x,r.y)+.3;
      for(const [inset,width,color]of [[4,9,border],[16,1.6,'#edc66c'],[21,.7,'#edc66c88']]){
        plane(r.x+inset,r.y+inset,r.w-inset*2,width,z,color,null);
        plane(r.x+inset,r.y+r.h-inset-width,r.w-inset*2,width,z,color,null);
        plane(r.x+inset,r.y+inset,width,r.h-inset*2,z,color,null);
        plane(r.x+r.w-inset-width,r.y+inset,width,r.h-inset*2,z,color,null);
      }
    }
    for(const r of data.objects.filter(o=>o.type==='rug'&&o.w>90&&o.h>90)){
      const z=zAt(r.x,r.y)+.6;g.save();
      for(let y=r.y+27;y<r.y+r.h-25;y+=7)line(p(r.x+25,y,z),p(r.x+r.w-25,y,z),'#f0d3a309',.6);
      for(let y=r.y+50;y<r.y+r.h-35;y+=85)for(let x=r.x+50;x<r.x+r.w-35;x+=85){const q=p(x,y,z);g.strokeStyle='#e0bf7450';g.lineWidth=.8;g.beginPath();g.moveTo(q.x-3,q.y);g.lineTo(q.x+3,q.y);g.moveTo(q.x,q.y-3);g.lineTo(q.x,q.y+3);g.stroke();}g.restore();
    }
    // Broad warm pools are baked once, leaving avatar and prop colors legible.
    for(const o of data.objects.filter(o=>o.type==='winter-ribbon-lamp'||['hero','stall','cafe'].includes(o.seasonalArt))){
      const x=o.x+o.w/2,y=o.y+o.h/2,q=p(x,y,zAt(x,y)),r=o.seasonalArt==='hero'?140:90;
      g.save();g.translate(q.x,q.y);g.scale(1,.55);const glow=g.createRadialGradient(0,0,0,0,0,r);glow.addColorStop(0,'#ffc96a66');glow.addColorStop(.45,'#ffc15a26');glow.addColorStop(1,'#ffb43c00');g.fillStyle=glow;g.beginPath();g.arc(0,0,r,0,Math.PI*2);g.fill();g.restore();
    }
    // Fine icy star crystals rather than a uniform floor filter.
    if(data.id==='rooftop')for(let i=0;i<140;i++){const x=90+(i*179.37)%2250,y=100+(i*93.17)%1580,q=p(x,y,zAt(x,y));g.strokeStyle='#ffffff80';g.lineWidth=.8;g.beginPath();g.moveTo(q.x-2,q.y);g.lineTo(q.x+2,q.y);g.moveTo(q.x,q.y-2);g.lineTo(q.x,q.y+2);g.stroke();}
    g.restore();
  };
  // Original 190-flake snowfall, updated with each scene frame.
  // No fetch, sockets or timers; only the existing map render loop calls this.
  let snowEnabled=true;
  try{snowEnabled=localStorage.getItem('campus-christmas-snow')!=='off';}catch{}
  const snowStats={updates:0,flakes:0,width:0,height:0};
  function syncSnowControls(){
    const control=document.getElementById('settingSnow'),toggle=document.getElementById('snowToggle');
    if(control){control.checked=snowEnabled;const state=control.closest('.setting-row')?.querySelector('.setting-state');if(state)state.textContent=snowEnabled?'켬':'끔';}
    if(toggle){toggle.setAttribute('aria-pressed',String(snowEnabled));toggle.textContent=snowEnabled?'눈 켜짐':'눈 꺼짐';}
  }
  function setSnowEnabled(value){snowEnabled=Boolean(value);try{localStorage.setItem('campus-christmas-snow',snowEnabled?'on':'off');}catch{}syncSnowControls();}
  const control=document.getElementById('settingSnow'),toggle=document.getElementById('snowToggle');
  control?.addEventListener('change',()=>setSnowEnabled(control.checked));toggle?.addEventListener('click',()=>setSnowEnabled(!snowEnabled));syncSnowControls();
  seasonal.snow={setEnabled:setSnowEnabled,get enabled(){return snowEnabled;},get stats(){return {...snowStats};}};
  seasonal.drawAtmosphere=function(g,{projection:P,data,t=0}){
    if(!data||!snowEnabled||reduced.matches||document.visibilityState==='hidden')return;
    const sec=t/1000;g.save();
    for(let i=0;i<190;i++){
      const speed=13+(i%5)*7,span=P.height+160;
      const x=(i*137.37+Math.sin(sec*.35+i)*20)%(P.width+160)-80;
      const y=((i*79.7+sec*speed)%span+span)%span-40;
      g.globalAlpha=.3+(i%4)*.16;g.fillStyle='#f3fbff';g.beginPath();g.arc(x,y,1.1+(i%4)*.65,0,Math.PI*2);g.fill();
    }
    snowStats.updates++;snowStats.flakes=190;snowStats.width=P.width;snowStats.height=P.height;g.restore();
  };
})();

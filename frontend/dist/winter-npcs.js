(() => {
 'use strict';
 const images={};for(const key of ['suhyeon','yebin','yeongseok','songhee','huiae','jeonghun']){const im=images[key]=new Image();im.onload=()=>window.dispatchEvent(new CustomEvent('campus-seasonal-assets-ready',{detail:{}}));im.src='assets/seasonal/christmas/painted/manager-'+key+'-santa-v1.webp';}
 const desk=images.desk=new Image();desk.onload=()=>window.dispatchEvent(new CustomEvent('campus-seasonal-assets-ready',{detail:{}}));desk.src='assets/seasonal/christmas/painted/information-desk-v1.webp';
 const original=window.CampusSeasonal.paint;window.CampusSeasonal.paint=function(o,a,z=0){
  if(o.type!=='winter-manager'&&o.type!=='winter-info-desk')return original(o,a,z);
  const {g,p}=a,q=p(o.x+o.w/2,o.y+o.h/2,z),im=images[o.type==='winter-manager'?o.sprite:'desk'];if(!im?.complete||!im.naturalWidth)return true;
  const h=o.type==='winter-manager'?64:100,w=im.naturalWidth*h/im.naturalHeight;g.save();g.drawImage(im,q.x-w/2,q.y-h,w,h);
  if(o.type==='winter-manager'){g.font='600 10px sans-serif';g.textAlign='center';const width=g.measureText(o.name).width+12;g.fillStyle='#fff7e6';g.fillRect(q.x-width/2,q.y-81,width,16);g.fillStyle='#56363e';g.fillText(o.name,q.x,q.y-69);}g.restore();return true;
 };
})();

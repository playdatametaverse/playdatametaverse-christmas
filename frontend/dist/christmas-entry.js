/* Illustrated post-login entry screen. Progress follows decoded asset completion. */
(() => {
  'use strict';
  const screen=document.getElementById('christmasEntry');if(!screen)return;
  const get=id=>document.getElementById(id),meter=get('entryProgress'),fill=get('entryProgressFill'),status=get('entryStatus'),counter=get('entryCounter'),retry=get('entryRetry');
  let workspace=document.querySelector('.workspace');const preview=screen.dataset.preview==='true';
  let active=true,finished=false;const failures=[];
  if(workspace)workspace.inert=true;document.addEventListener('DOMContentLoaded',()=>{workspace=document.querySelector('.workspace');if(workspace)workspace.inert=active;},{once:true});
  const variant=preview?new URLSearchParams(location.search).get('variant'):'village';
  const scene=['gathering','village','portal'].includes(variant)?variant:'village';
  const backdrop=get('entryArtwork');backdrop.src=`assets/seasonal/christmas/entry/arrival-${scene}-v1.webp`;
  function update(value,copy,done,total){const percent=Math.max(0,Math.min(100,Math.round(value)));meter.setAttribute('aria-valuenow',String(percent));fill.style.width=percent+'%';counter.textContent=percent+'%';status.textContent=copy;if(total)meter.setAttribute('aria-valuetext',`${copy} · ${done}/${total}`);}
  function imageReady(src){return new Promise((resolve,reject)=>{const image=new Image();image.decoding='async';const timer=setTimeout(()=>{image.onload=image.onerror=null;reject(new Error('image_timeout'));},20000);image.onload=async()=>{try{if(image.decode)await image.decode();clearTimeout(timer);resolve(image);}catch(error){clearTimeout(timer);reject(error);}};image.onerror=()=>{clearTimeout(timer);reject(new Error('image_unavailable'));};image.src=src;});}
  function fail(error){if(!active)return;screen.dataset.state='error';status.textContent='그림을 불러오지 못했어요. 연결을 확인하고 다시 시도해 주세요.';retry.hidden=false;console.error('Campus entry could not finish',error);}
  retry.addEventListener('click',()=>location.reload());
  const paintReady=Promise.race([backdrop.decode().catch(()=>{}),new Promise(resolve=>setTimeout(resolve,1800))]).then(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
  const assetsReady=(async()=>{
    const response=await fetch('christmas-entry-assets.json?v=20261108-santa7');if(!response.ok)throw Error('manifest_unavailable');
    const manifest=await response.json(),assets=manifest.assets,total=assets.reduce((n,a)=>n+a.bytes,0);let next=0,bytes=0,done=0;
    update(0,'크리스마스 마을을 준비하고 있어요',0,assets.length);
    await Promise.all(Array.from({length:6},async()=>{while(next<assets.length){const asset=assets[next++];try{await imageReady(asset.url);bytes+=asset.bytes;done++;update(total?bytes/total*92:92,asset.category==='character'?'친구들이 겨울옷을 챙기고 있어요':'마을에 반짝이는 장식을 걸고 있어요',done,assets.length);}catch(error){failures.push(asset.url);}}}));
    if(failures.length)throw new Error(`${failures.length} entry assets failed`);
    update(94,'마을 문을 열고 있어요',assets.length,assets.length);
    return manifest;
  })();
  assetsReady.catch(fail);
  async function finish(){
    if(finished)return;await assetsReady;await paintReady;await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    update(100,'반가워요! 크리스마스 마을에 도착했어요');
    if(preview&&new URLSearchParams(location.search).get('hold')==='1'){get('entryContinue').hidden=false;await new Promise(resolve=>get('entryContinue').addEventListener('click',resolve,{once:true}));}
    finished=true;screen.dataset.state='leaving';
    await new Promise(resolve=>setTimeout(resolve,matchMedia('(prefers-reduced-motion: reduce)').matches?0:350));
    active=false;screen.setAttribute('aria-busy','false');screen.hidden=true;if(workspace)workspace.inert=false;
    window.dispatchEvent(new Event('campus:entry-ready'));document.getElementById('mapCanvas')?.focus({preventScroll:true});
  }
  const optimizedImages={"assets/characters/female-1-idle-v1.png":"assets/entry-optimized/female-1-idle-v1-1369e1bd8c2e.webp","assets/characters/female-1-walk-v5.png":"assets/entry-optimized/female-1-walk-v5-05932e90cd00.webp","assets/characters/female-2-idle-v1.png":"assets/entry-optimized/female-2-idle-v1-c15728a66b3d.webp","assets/characters/female-2-walk-v5.png":"assets/entry-optimized/female-2-walk-v5-9ad90c77fbd6.webp","assets/characters/male-1-idle-v1.png":"assets/entry-optimized/male-1-idle-v1-c308f5b516b7.webp","assets/characters/male-1-walk-v5.png":"assets/entry-optimized/male-1-walk-v5-a364e634babc.webp","assets/characters/male-2-idle-v1.png":"assets/entry-optimized/male-2-idle-v1-61772bccd5ad.webp","assets/characters/male-2-walk-v5.png":"assets/entry-optimized/male-2-walk-v5-d27e6f75e04c.webp","assets/characters/manager-huiae-idle-v1.png":"assets/entry-optimized/manager-huiae-idle-v1-74a47663e79d.webp","assets/characters/manager-jeonghun-idle-v1.png":"assets/entry-optimized/manager-jeonghun-idle-v1-0b1dc84e3889.webp","assets/characters/manager-songhee-idle-v1.png":"assets/entry-optimized/manager-songhee-idle-v1-c6168a8d8751.webp","assets/characters/manager-suhyeon-idle-v1.png":"assets/entry-optimized/manager-suhyeon-idle-v1-778a36324333.webp","assets/characters/manager-yebin-idle-v1.png":"assets/entry-optimized/manager-yebin-idle-v1-5cda59a18f04.webp","assets/characters/manager-yeongseok-idle-v1.png":"assets/entry-optimized/manager-yeongseok-idle-v1-b59747d7d9ef.webp"};
  const config=JSON.parse(document.getElementById('campusPresenceConfig')?.textContent||'{}');
  function image(img,url){img.decoding='async';img.src=optimizedImages[url]||url;return Promise.resolve(img);}
  async function prepare(){await paintReady;await assetsReady;}
  async function completeWhenConnected(){
    const deadline=Date.now()+30000;
    while(!window.CampusApp?.presence.connected){
      if(Date.now()>deadline)throw Error('서버 연결을 확인하지 못했어요. 다시 시도해 주세요.');
      await new Promise(resolve=>setTimeout(resolve,100));
    }
    return finish();
  }
  window.CampusEntry={assetsReady,paintReady,finish,fail,image,prepare,completeWhenConnected,ensureFloor:()=>assetsReady,
    get active(){return active;},get blocking(){return active;},get avatar(){return config.avatar;}};
})();

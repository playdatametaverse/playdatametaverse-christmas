(() => {
 'use strict';const get=id=>document.getElementById(id),dialog=get('campusGuideDialog');if(!dialog)return;
 const config=JSON.parse(get('campusViewConfig')?.textContent||'{}');let index=0,pending=config.guidePending===true;
 const key=action=>window.CampusKeyboard.label(action);
 const steps=[
 {title:'메리 크리스마스!',text:'눈 내리는 크리스마스 캠퍼스에 오신 걸 환영해요. 18층을 자유롭게 둘러보세요.',items:[()=>`${['up','left','down','right'].map(key).join(' · ')}로 이동하고 ${key('run')}로 달려요.`,()=>`${key('jump')}로 점프하고 ${key('interact')} 키로 가까운 시설과 상호작용해요.`,'Enter로 채팅, Tab으로 사이드 메뉴를 열고 닫아요.'],image:'assets/seasonal/christmas/entry/kkuwang-santa-v1.webp'},
 {title:'캠퍼스의 다른 공간도 이용해요',text:'18층에서 교실과 게시판을 찾아보세요.',items:[()=>`학생 책상에서 ${key('interact')} 키로 문제 유형을 골라요.`,'칠판에서 과목별 학습 순위를 확인해요.','게시판에서 공지사항을 읽을 수 있어요.'],image:'assets/seasonal/christmas/entry/kkuwang-santa-v1.webp'}];
 function show(){const s=steps[index];get('campusGuideCategory').textContent='크리스마스 캠퍼스 안내';get('campusGuideTitle').textContent=s.title;get('campusGuideText').textContent=s.text;get('campusGuideCounter').textContent=(index+1)+' / '+steps.length;
 get('campusGuideItems').replaceChildren(...s.items.map(text=>{const li=document.createElement('li');li.textContent=typeof text==='function'?text():text;return li}));get('campusGuideKeys').replaceChildren();const image=get('campusGuideImage');image.src=s.image;image.alt=s.title;image.hidden=false;get('campusGuideImageError').hidden=true;get('campusGuideEnlarge').hidden=true;get('campusGuideBack').disabled=index===0;get('campusGuideNext').textContent=index===steps.length-1?'캠퍼스 시작하기':'다음';}
 async function complete(){if(pending&&config.guideCompleteUrl){try{const token=document.cookie.split(';').map(v=>v.trim()).find(v=>v.startsWith('csrftoken='))?.slice(10);const response=await fetch(config.guideCompleteUrl,{method:'POST',headers:{'X-CSRFToken':decodeURIComponent(token||'')},credentials:'same-origin'});if(response.ok)pending=false;}catch{}}dialog.close();}
 function open(){index=0;show();if(!dialog.open)dialog.showModal();}
 get('campusGuideSkip').onclick=()=>dialog.close();get('campusGuideBack').onclick=()=>{index=Math.max(0,index-1);show();};get('campusGuideNext').onclick=()=>{if(index===steps.length-1)complete();else{index++;show();}};
 addEventListener('campus:ready',()=>{if(pending)open();},{once:true});window.CampusGuide={open,get pending(){return pending},get blocking(){return dialog.open}};
})();

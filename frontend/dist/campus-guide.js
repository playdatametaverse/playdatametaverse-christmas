(() => {
 'use strict';const get=id=>document.getElementById(id),dialog=get('campusGuideDialog');if(!dialog)return;
 const config=JSON.parse(get('campusViewConfig')?.textContent||'{}');let index=0,pending=config.guidePending===true;
 const steps=[
 {title:'메리 크리스마스!',text:'눈 내리는 크리스마스 캠퍼스에 오신 걸 환영해요. 18층을 자유롭게 둘러보세요.',items:['WASD 또는 방향키로 이동하고 Shift로 달려요.','Space로 점프하고 E로 가까운 시설과 상호작용해요.','Enter로 채팅, Tab으로 사이드 메뉴를 열고 닫아요.'],image:'assets/seasonal/christmas/entry/kkuwang-santa-v1.webp'},
 {title:'캠퍼스의 다른 공간도 이용해요',text:'학습교실, 게시판, 공지사항과 빠른 이동을 이용할 수 있어요.',items:['복도에서 Python·SQL·CS 교실로 걸어 들어가요. 회의실에서는 산타와 루돌프 입간판 뒤에 서 보세요.','게시판 공지와 새 알림은 오른쪽 아래 종 모양 아이콘에서 확인해요.','강의 시간 이용 제한은 안내 메시지를 따라 주세요.'],image:'assets/seasonal/christmas/entry/kkuwang-santa-v1.webp'}];
 function show(){const s=steps[index];get('campusGuideCategory').textContent='크리스마스 캠퍼스 안내';get('campusGuideTitle').textContent=s.title;get('campusGuideText').textContent=s.text;get('campusGuideCounter').textContent=(index+1)+' / '+steps.length;
 get('campusGuideItems').replaceChildren(...s.items.map(text=>{const li=document.createElement('li');li.textContent=text;return li}));get('campusGuideKeys').replaceChildren();const image=get('campusGuideImage');image.src=s.image;image.alt=s.title;image.hidden=false;get('campusGuideImageError').hidden=true;get('campusGuideEnlarge').hidden=true;get('campusGuideBack').disabled=index===0;get('campusGuideNext').textContent=index===steps.length-1?'캠퍼스 시작하기':'다음';}
 async function complete(){if(pending&&config.guideCompleteUrl){try{const token=document.cookie.split(';').map(v=>v.trim()).find(v=>v.startsWith('csrftoken='))?.slice(10);const response=await fetch(config.guideCompleteUrl,{method:'POST',headers:{'X-CSRFToken':decodeURIComponent(token||'')},credentials:'same-origin'});if(response.ok)pending=false;}catch{}}dialog.close();}
 function open(){index=0;show();if(!dialog.open)dialog.showModal();}
 get('campusGuideSkip').onclick=()=>dialog.close();get('campusGuideBack').onclick=()=>{index=Math.max(0,index-1);show();};get('campusGuideNext').onclick=()=>{if(index===steps.length-1)complete();else{index++;show();}};
 addEventListener('campus:ready',()=>{if(pending)open();},{once:true});window.CampusGuide={open,get pending(){return pending},get blocking(){return dialog.open}};
})();

(() => {
 'use strict';const get=id=>document.getElementById(id),dialog=get('campusGuideDialog');if(!dialog)return;
 const config=JSON.parse(get('campusViewConfig')?.textContent||'{}');let index=0,pending=config.guidePending===true;
 const steps=[
 {title:'메리 크리스마스!',text:'눈 내리는 크리스마스 캠퍼스에 오신 걸 환영해요. 18층과 옥상을 자유롭게 둘러보세요.',items:['WASD 또는 방향키로 이동하고 Shift로 달려요.','Space로 점프하고 E로 가까운 시설과 상호작용해요.','Enter로 채팅, Tab으로 사이드 메뉴를 열고 닫아요.'],image:'assets/seasonal/christmas/entry/kkuwang-santa-v1.webp'},
 {title:'함께 숨은 손님을 찾아요',text:'옥상 계단 근처 썰매 대포에 다가가 E키를 누르면 숨바꼭질 대기실이 열려요.',items:['방을 만들거나 친구들의 방에 입장해요.','술래 1명과 숨는 팀 4명이 플레이하고 빈자리는 연습봇이 채워요.','서로 다른 팀은 각자의 방에서 동시에 플레이할 수 있어요.'],image:'assets/seasonal/christmas/painted/hideout-booth-v1.webp'},
 {title:'3초 동안 먼저 숨어요',text:'시작 직후 술래는 3·2·1 카운트다운을 보고, 숨는 팀은 먼저 움직일 수 있어요.',items:['숨는 팀은 주민들처럼 움직이며 90초 동안 버텨요.','술래는 마우스로 조준하고 클릭해 숨은 손님을 찾아요.','로비의 랭크 메뉴에서 점수와 티어 규칙을 확인하세요.'],image:'assets/seasonal/christmas/painted/hideout-booth-v1.webp'},
 {title:'캠퍼스의 다른 공간도 이용해요',text:'학습교실, 게시판, 공지사항과 빠른 이동을 이용할 수 있어요.',items:['학습교실 포탈에서 Python·SQL·CS 공간에 들어가요.','게시판 공지와 새 알림은 오른쪽 아래 종 모양 아이콘에서 확인해요.','강의 시간 이용 제한은 안내 메시지를 따라 주세요.'],image:'assets/seasonal/christmas/entry/kkuwang-santa-v1.webp'}];
 function show(){const s=steps[index];get('campusGuideCategory').textContent='크리스마스 캠퍼스 안내';get('campusGuideTitle').textContent=s.title;get('campusGuideText').textContent=s.text;get('campusGuideCounter').textContent=(index+1)+' / '+steps.length;
 get('campusGuideItems').replaceChildren(...s.items.map(text=>{const li=document.createElement('li');li.textContent=text;return li}));get('campusGuideKeys').replaceChildren();const image=get('campusGuideImage');image.src=s.image;image.alt=s.title;image.hidden=false;get('campusGuideImageError').hidden=true;get('campusGuideEnlarge').hidden=true;get('campusGuideBack').disabled=index===0;get('campusGuideNext').textContent=index===steps.length-1?'캠퍼스 시작하기':'다음';}
 async function complete(){if(pending&&config.guideCompleteUrl){try{const token=document.cookie.split(';').map(v=>v.trim()).find(v=>v.startsWith('csrftoken='))?.slice(10);const response=await fetch(config.guideCompleteUrl,{method:'POST',headers:{'X-CSRFToken':decodeURIComponent(token||'')},credentials:'same-origin'});if(response.ok)pending=false;}catch{}}dialog.close();}
 function open(){index=0;show();if(!dialog.open)dialog.showModal();}
 get('campusGuideSkip').onclick=()=>dialog.close();get('campusGuideBack').onclick=()=>{index=Math.max(0,index-1);show();};get('campusGuideNext').onclick=()=>{if(index===steps.length-1)complete();else{index++;show();}};
 addEventListener('campus:ready',()=>{if(pending)open();},{once:true});window.CampusGuide={open,get pending(){return pending},get blocking(){return dialog.open}};
})();

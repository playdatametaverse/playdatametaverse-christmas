(() => {
 const lan=window.HideoutLan;if(!lan)return;
 const $=id=>document.getElementById(id);
 const browser=document.createElement('section');browser.id='room-browser';browser.className='room-browser';browser.inert=true;
 browser.innerHTML=`<div class="room-art"><p class="eyebrow">CHRISTMAS · PARTY FINDER</p><h1>성탄 광장의<br>숨은 손님</h1><p>나만의 방을 만들거나 친구들의 방에 입장하세요.</p><p class="rank-rules">술래 · 발견 1명 100점<br>생존 · 1초 4점 + 90초 완주 40점<br><strong>역할별 최대 400점</strong><br>5인 전원 사람일 때 누적 랭크 반영<br>봇이 포함되면 연습 경기</p></div>
 <div class="room-menu"><div class="room-heading"><h2>함께할 방 찾기</h2><button id="rank-open">시즌 랭크</button></div>
 <form id="profile-form"><label>내 닉네임 <input id="profile-name" maxlength="24" placeholder="닉네임을 입력하세요" required></label><button>저장</button><span id="my-rank"></span></form>
 <form id="room-create"><input id="room-name" maxlength="24" placeholder="방 이름을 입력하세요" required><select id="room-role" aria-label="시작 역할"><option value="seek">술래로 시작</option><option value="hide">숨는 팀으로 시작</option></select><button class="primary">방 만들기</button></form>
 <p id="room-message" role="status">방 목록을 불러오고 있어요.</p><div id="room-list"></div><button id="room-refresh">목록 새로고침</button></div>`;
 document.querySelector('main').prepend(browser);
 const tools=document.createElement('div');tools.className='room-tools';tools.innerHTML='<span id="current-room"></span><button id="room-leave">방 나가기</button><button id="lobby-rank">랭크</button>';document.querySelector('.hero-title').append(tools);
 const dialog=document.createElement('dialog');dialog.className='rank-dialog';dialog.innerHTML='<header><h2>성탄 시즌 랭크</h2><button id="rank-close">닫기 ×</button></header><p>누적 점수 기준 · 브론즈 0 / 실버 1,000 / 골드 3,000 / 플래티넘 6,000 / 다이아 10,000</p><div id="rank-list"></div><p class="rank-footnote">메타버스 계정에 기록됩니다. 로그인한 서로 다른 계정 5명의 경기만 반영되며 중도 퇴장 경기는 제외합니다.</p>';document.body.append(dialog);
 let busy=false;
 function message(text){$('room-message').textContent=text;}
 async function refresh(){if(browser.hidden)return;try{const res=await fetch('/lan/rooms'),data=await res.json();$('room-list').replaceChildren();for(const r of data.rooms){const row=document.createElement('article'),text=document.createElement('span'),button=document.createElement('button');text.textContent=`${r.name} · ${r.count}/5명 · ${r.playing?'게임 중':r.finished?'결과 확인 중':'대기 중'}`;button.textContent='입장';button.disabled=r.playing||r.finished||r.count===5;button.onclick=()=>enter(false,{roomId:r.id});row.append(text,button);$('room-list').append(row);}message(data.rooms.length?'원하는 방을 선택하세요.':'아직 방이 없어요. 첫 번째 방을 만들어 보세요.');}catch{message('방 목록을 불러오지 못했어요. 새로고침해 주세요.');}}
 async function enter(create,data){if(busy)return;busy=true;try{await lan.enter(create,data);}catch(e){message(e.message);}finally{busy=false;}}
 async function ranks(open=false){try{const data=await(await fetch('/lan/ranks')).json();$('profile-name').value=data.me.name;$('profile-name').readOnly=Boolean(data.me.account);$('profile-form').querySelector('button').disabled=Boolean(data.me.account);$('my-rank').textContent=`${data.me.account?'캠퍼스 계정':'게스트 · 연습 전용'} · ${data.me.tier} · ${data.me.points.toLocaleString()}점`;$('rank-list').replaceChildren();data.rows.forEach((r,i)=>{const row=document.createElement('p');row.textContent=`${i+1}. ${r.name} · ${r.tier} · ${r.points.toLocaleString()}점 · ${r.matches}판 · 최고 ${r.best}점`;$('rank-list').append(row);});if(!data.rows.length)$('rank-list').textContent='아직 랭크 기록이 없어요. 친구 5명과 첫 경기를 시작하세요.';if(open)dialog.showModal();}catch{message('랭크를 불러오지 못했어요.');}}
 lan.onBrowse=text=>{browser.inert=false;browser.hidden=false;$('lobby').hidden=true;$('game-board').hidden=true;refresh();ranks();if(text)message(text);};
 document.addEventListener('hideout:joined',()=>{browser.hidden=true;$('lobby').hidden=false;$('game-board').hidden=true;});
 $('profile-form').onsubmit=async e=>{e.preventDefault();try{await lan.profile($('profile-name').value);message('닉네임을 저장했어요.');}catch(error){message(error.message);}};
 $('room-create').onsubmit=e=>{e.preventDefault();enter(true,{name:$('room-name').value,role:$('room-role').value});};
 $('room-refresh').onclick=refresh;$('rank-open').onclick=$('lobby-rank').onclick=()=>ranks(true);$('rank-close').onclick=()=>dialog.close();$('room-leave').onclick=()=>lan.leave();
 setInterval(refresh,5000);
})();

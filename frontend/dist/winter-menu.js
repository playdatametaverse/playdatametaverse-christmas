(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const menu = $('winterMenu'), toggle = $('winterToggle'), list = $('winterList');
  const panel = $('winterPanel'), page = $('winterPage'), tabs = panel.querySelector('[role=tablist]');
  const form = $('campusLogoutForm');
  const guides = [
    ['공통 조작법', [
      ['이동', '방향키 또는 [up] [left] [down] [right] 로 이동해요. [run] 를 함께 누르면 2배 속도로 달려요.'],
      ['상호작용', '대상 가까이에서 [interact] 를 눌러요. [jump] 는 점프, [guard] 는 방어예요.'],
      ['눈덩이', '[smallSnow] 로 작은 눈덩이를 던져요. 눈싸움장에서는 [bigSnow] 로 큰 눈덩이도 굴려요. 두 키는 0.5초의 발사 간격을 공유해요.'],
      ['화면과 설정', '상단에서 보유 수량을 확인하고 ☰에서 설명과 문의하기를 열어요. Esc로 키를 변경하고 Tab으로 사이드 메뉴를 여닫아요.']
    ]],
    ['미니게임', [
      ['직원실', '01~04번 게임기 앞에서 [interact] 를 눌러 게임을 열어요. 05번은 수리 중이에요.'],
      ['한 판 끝까지', '게임별 조작법을 확인하고 시작해요. 중간에 나가면 보상을 받을 수 없어요.'],
      ['기록', '결과 화면에서 기록을 확인해요. 정산된 보상은 보유 조각에 더해져요.']
    ]],
    ['소원트리', [
      ['시그니처 홀', '트리 앞에서 [interact] 를 누르고 소원을 작성해요.'],
      ['쪽지 등록', '등록에 성공하면 쪽지 한 장을 사용해요. 쪽지가 부족하면 기프트 마켓에서 구매하세요.'],
      ['다른 소원 읽기', '첫 소원을 등록하면 다른 사람의 공개 쪽지도 읽을 수 있어요.']
    ]],
    ['기프트 마켓', [
      ['조각 모으기', '미니게임이나 학습 세트를 마치고 받은 조각으로 매대에서 상품을 구매해요.'],
      ['소원 쪽지', '100조각에 1장씩 구매해요. 최대 100장까지 보유하고 소원트리에 사용해요.'],
      ['큰 눈덩이', '1개는 12조각, 5개는 50조각에 구매해요. 최대 25개까지 보유하고 눈싸움장에서 [bigSnow] 로 굴려요.']
    ]],
    ['학습교실', [
      ['과목 선택', '원하는 과목의 책상 가까이에서 [interact] 를 누르고 객관식 또는 주관식을 선택해요.'],
      ['세트 완료', '한 세트는 최대 10문제예요. 남은 문제가 10개보다 적으면 남은 문제를 모두 풀어야 정산돼요.'],
      ['보상과 순위', '세트를 마치면 결과와 보상을 확인해요. 과목별 순위는 교실 칠판에서 확인해요.']
    ]],
    ['눈싸움', [
      ['입장', '5~7 통합 강의실에서 송희 매니저님의 안내를 확인해요. 입장하기를 선택하고 이동키를 다시 눌러 파란 선을 넘어요.'],
      ['눈 뭉치는 방', '[interact] 로 4초 동안 작은 눈덩이 100개를 만들어요. [smallSnow] 로 던지고 [bigSnow] 로 큰 눈덩이를 굴려요.'],
      ['몸 녹이는 방', '쌓인 피해를 줄이는 곳이에요. 밖에서는 [guard] 로 정면 공격을 막아요.'],
      ['결빙과 보호', '얼어붙으면 5초 뒤 자동으로 풀리고 2초 동안 보호받아요. 설명을 읽는 중에도 시간과 피격 판정은 계속돼요.']
    ]]
  ];
  function select(index) {
    Array.from(tabs.children).forEach((tab,i) => {
      tab.setAttribute('aria-selected',String(index===i));
      tab.tabIndex = index===i ? 0 : -1;
    });
    page.setAttribute('aria-labelledby',tabs.children[index].id);
    page.replaceChildren();
    for (const [title, text] of guides[index][1]) {
      const row = document.createElement('div'), label = document.createElement('strong');
      label.textContent = title;
      row.append(label);
      for (const part of text.split(/(\[\w+\])/)) {
        if (!part.startsWith('[')) { row.append(part); continue; }
        const key = document.createElement('kbd');
        key.dataset.keyAction = part.slice(1,-1);
        key.textContent = window.CampusKeyboard.label(key.dataset.keyAction);
        row.append(key);
      }
      page.append(row);
    }
    page.scrollTop = 0;
  }
  guides.forEach(([name], i) => {
    const tab = document.createElement('button');
    tab.type='button';
    tab.id='winterTab'+i;
    tab.textContent=name;
    tab.setAttribute('role','tab');
    tab.setAttribute('aria-controls',page.id);
    tab.onclick=()=>select(i);
    tab.onkeydown=e=>{
      const next={ArrowRight:(i+1)%guides.length,ArrowLeft:(i+guides.length-1)%guides.length,Home:0,End:guides.length-1}[e.key];
      if (!Number.isInteger(next)) return;
      e.preventDefault();
      tabs.children[next].focus();
      select(next);
    };
    tabs.append(tab);
  });
  function expand(open) {
    list.hidden=!open;
    toggle.setAttribute('aria-expanded',String(open));
  }
  window.WinterMenu={
    setState(blocked,tree){
      toggle.disabled=blocked;
      menu.hidden=tree;
      if(blocked)expand(false);
    }
  };
  const titles={help:'이벤트 이용 안내',contact:'문의하기',logout:'로그아웃할까?'};
  function openPanel(view) {
    expand(false);
    if(panel.open) return;
    $('winterTitle').textContent=titles[view];
    for(const section of panel.querySelectorAll('[data-view]')) section.hidden=section.dataset.view!==view;
    if(view==='help') select(0);
    panel.dispatchEvent(new Event('winter-open'));
    panel.showModal();
    if(view==='logout') panel.querySelector('[data-view=logout] [data-dismiss]').focus();
  }
  toggle.onclick=event=>{
    expand(list.hidden);
    if(event.detail) $('mapCanvas').focus({preventScroll:true});
    else if(!list.hidden) list.querySelector('button').focus();
  };
  list.onclick=e=>{
    const action=e.target.closest('[data-page]');
    if(action) openPanel(action.dataset.page);
  };
  document.addEventListener('pointerdown',e=>{if(!list.hidden&&!menu.contains(e.target))expand(false);},true);
  document.addEventListener('keydown',e=>{
    if(!list.hidden&&e.key==='Escape'){
      e.preventDefault();e.stopPropagation();expand(false);toggle.focus();
    }
  },true);
  menu.addEventListener('keydown',e=>{
    if(e.key==='Enter'||e.key===' ')e.stopPropagation();
  });
  for(const button of panel.querySelectorAll('[data-dismiss]')) button.onclick=()=>panel.close();
  panel.onclose=()=>{if(!document.querySelector('dialog[open]'))$('mapCanvas').focus({preventScroll:true});};
  // Manual logout from the sidebar uses the same confirmation as the menu.
  form?.addEventListener('submit',e=>{
    if(!e.submitter)return;
    e.preventDefault();e.stopImmediatePropagation();
    openPanel('logout');
  },true);
  $('winterConfirm').onclick=()=>{
    panel.close();
    form.requestSubmit();
  };
})();

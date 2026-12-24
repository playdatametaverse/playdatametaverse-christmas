const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function writer() {
  const elements = new Map();
  function get(id) {
    if (!elements.has(id)) elements.set(id, Object.assign(new EventTarget(), {value: '', style: {}}));
    return elements.get(id);
  }
  const document = Object.assign(new EventTarget(), {
    cookie: '', getElementById: get, querySelectorAll: () => [], fonts: {ready: Promise.resolve()}
  });
  const draft = {};
  const parent = {CampusWishTree: {blocking: true, draft}};
  // 작성 폼만 검사하므로 트리 배경 로딩과 마감 타이머는 실행하지 않는다.
  const context = {
    window: new EventTarget(), parent, document, setInterval() {},
    layout: null, loadArt: () => new Promise(() => {})
  };
  vm.runInNewContext(fs.readFileSync(require.resolve('../dist/wish-tree.js'), 'utf8'), context);
  const text = get('text'), nick = get('nickname');
  function input(field, value, isComposing = false) {
    field.value = value;
    field.oninput({isComposing});
  }
  return {text, nick, input, draft, context, get, rewardAmount:context.rewardAmount, len: get('len'), send: get('send')};
}

test('이전 HTML에 진행 표시나 숫자 요소가 없어도 소원트리 갱신을 막지 않는다', () => {
  const {context, get} = writer();
  for (const missing of [['questProgress', 'questRatio'], ['questProgress'], ['questRatio']]) {
    context.document.getElementById = id => missing.includes(id) ? null : get(id);
    for (const count of [null, 1, 5]) {
      assert.doesNotThrow(() => context.updateQuestProgress(count));
      if (!missing.includes('questProgress')) assert.equal(get('questProgress').hidden, true);
    }
  }
});

test('메인퀘스트는 서버에서 확인한 0~4장만 표시하고 5장 이상 또는 집계 누락 시 숨긴다', () => {
  const {context, get} = writer();
  for (const n of [0, 1, 2, 3, 4, 4]) {
    context.updateQuestProgress(n);
    assert.equal(get('questProgress').hidden, false);
    assert.equal(get('questRatio').textContent, '('+n+'/5)');
  }
  for (const n of [5, 6, undefined, null, -1, 1.5, '2']) {
    context.updateQuestProgress(n);
    assert.equal(get('questProgress').hidden, true);
    assert.equal(get('questRatio').textContent, '');
  }
});

test('등록 결과 복구 시 잔량은 맵으로 전달하고 트리에는 결과와 지급량만 표시한다', async () => {
  const {context, get} = writer();
  const wallet = {note_count:3, shard_balance:90};
  const lines = [];
  let updated;
  context.load = async () => {};
  context.api = async () => ({wallet, items:[
    {status:'DONE', first_registration:true, reward_status:'DONE', reward_snowballs:20},
    {status:'FAILED', message:'등록 마감'}
  ]});
  context.parent.CampusWishTree.wallet = value => { updated=value; };
  context.document.createElement = () => ({});
  get('preview').replaceChildren = () => {};
  get('preview').append = line => lines.push(line.textContent);
  get('recovery').showModal = () => {};
  get('recoveryInfo').textContent = '이전 재시도 안내';
  await context.reconnectTree();
  assert.equal(updated, wallet);
  assert.equal(get('recoveryInfo').textContent, '');
  assert.deepEqual(lines, ['첫 등록 완료 · 100조각 · 작은 눈덩이 20개', '등록 실패 · 등록 마감']);
});

test('소원트리 완료 보상은 0개도 표시하고 미확정 수량은 숨긴다', () => {
  const {rewardAmount} = writer();
  for (const qty of [0, 20, 50]) {
    assert.equal(rewardAmount({reward_status:'DONE', reward_snowballs:qty}),
      '100조각 · 작은 눈덩이 '+qty+'개');
  }
  for (const status of ['PENDING', 'FAILED', 'NONE']) {
    assert.equal(rewardAmount({reward_status:status, reward_snowballs:50}), '');
  }
  assert.equal(rewardAmount({reward_status:'DONE'}), '');
});

test('Korean IME updates the wish count before Enter and on composition end without another input', () => {
  const {text, input, len, draft, send} = writer();
  for (const [value, count] of [['ㅎ', 1], ['한', 1], ['한글', 2]]) {
    input(text, value, true);
    assert.equal(len.textContent, count+' / 50');
  }
  text.value = '한글날';
  text.dispatchEvent(new Event('compositionend'));
  assert.equal(len.textContent, '3 / 50');
  assert.equal(draft.body, '한글날');
  assert.equal(send.disabled, false);
  input(text, '   ', true);
  text.dispatchEvent(new Event('compositionend'));
  assert.equal(len.textContent, '0 / 50');
  assert.equal(send.disabled, true);
});

test('wish count keeps grapheme limits and handles IME cancellation at 50', () => {
  const {text, input, len, send} = writer();
  const limit = '🎄'.repeat(48)+'한글';
  input(text, ' '+limit+' ');
  assert.equal(len.textContent, '50 / 50');
  assert.equal(send.disabled, false);
  input(text, limit+'ㄱ', true);
  assert.equal(len.textContent, '51 / 50');
  assert.equal(send.disabled, true);
  text.value = limit;
  text.dispatchEvent(new Event('compositionend'));
  assert.equal(len.textContent, '50 / 50');
  assert.equal(send.disabled, false);
});

test('nickname truncation waits for composition end and does not change the body count', () => {
  const {text, nick, input, draft, len} = writer();
  input(text, '소원');
  input(nick, '가나다라마바사', true);
  assert.equal(nick.value, '가나다라마바사');
  nick.dispatchEvent(new Event('compositionend'));
  assert.equal(nick.value, '가나다라마바');
  assert.equal(draft.nickname, nick.value);
  assert.equal(len.textContent, '2 / 50');
});

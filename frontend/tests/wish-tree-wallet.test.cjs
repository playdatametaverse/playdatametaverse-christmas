const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

test('only a confirmed wish reward refreshes the point wallet and snow inventory', () => {
  const window = new EventTarget();
  const commands = [];
  window.CampusApp = {presence:{command:async action => commands.push(action)}};
  const document = {currentScript: {src: 'https://example.test/wish-entry.js', dataset: {}}};
  vm.runInNewContext(fs.readFileSync(require.resolve('../dist/wish-entry.js'), 'utf8'),
    {window, document, URL, CustomEvent});

  const balances = [], items = [];
  let refreshes = 0;
  window.addEventListener('campus:inventory', () => refreshes++);
  window.addEventListener('campus:wallet', event => balances.push(event.detail.balance));
  window.addEventListener('wish-tree:wallet', event => items.push(event.detail.note_count));
  for (const state of [undefined, 'NONE', 'PENDING', 'FAILED']) {
    window.CampusWishTree.wallet({note_count: 1, shard_balance: 0}, state);
  }
  assert.deepEqual(balances, []);
  assert.deepEqual(commands, []);
  assert.equal(refreshes, 0);
  window.CampusWishTree.wallet({note_count: 0, shard_balance: 100}, 'DONE', true);
  window.CampusWishTree.wallet({note_count: 0, shard_balance: 100}, 'NONE', true);
  assert.equal(refreshes, 2);
  assert.deepEqual(balances, [100]);
  assert.deepEqual(commands, ['snow_inventory']);
  assert.deepEqual(items, [1, 1, 1, 1, 0, 0]);
});

test('resume refreshes availability and retries only the outstanding snow lookup', async () => {
  const window = new EventTarget();
  const document = {currentScript:{src:'https://example.test/wish-entry.js', dataset:{}}};
  const commands = [];
  let checks = 0;
  window.fetch = async () => {
    checks++;
    return {ok:true, json:async () => ({enabled:true})};
  };
  window.CampusApp = {presence:{command:async action => {
    commands.push(action);
    if (commands.length === 1) throw new Error('offline');
  }}};
  function freeze(blocking) {
    window.CampusFreeze = {blocking};
    window.dispatchEvent(new CustomEvent('campus:freeze', {detail:{blocking}}));
  }
  vm.runInNewContext(fs.readFileSync(require.resolve('../dist/wish-entry.js'), 'utf8'),
    {window, document, URL, CustomEvent, AbortSignal, clearInterval});
  await new Promise(resolve => setImmediate(resolve));
  freeze(true);
  window.CampusWishTree.open({open:false});
  assert.equal(window.CampusWishTree.blocking, false);
  window.CampusWishTree.wallet({shard_balance:100}, 'DONE');
  assert.deepEqual(commands, []);
  freeze(false);
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(checks, 2);
  assert.deepEqual(commands, ['snow_inventory']);
  window.dispatchEvent(new Event('online'));
  freeze(true);
  freeze(false);
  assert.deepEqual(commands, ['snow_inventory', 'snow_inventory']);
  freeze(true);
  window.CampusWishTree.wallet({shard_balance:100}, 'DONE');
  window.dispatchEvent(new Event('wish-tree:session-end'));
  freeze(false);
  assert.equal(commands.length, 2);
});

test('a missing gateway or offline check never opens the map dialog, guests get the login prompt', async () => {
  for (const mode of ['disabled', 'offline', 'guest']) {
    const window = new EventTarget();
    const alerts = [];
    let requests = 0;
    window.alert = message => alerts.push(message);
    window.fetch = async url => {
      requests++;
      assert.equal(url, '/api/christmas/wish-tree/availability/');
      if (mode === 'offline') throw new Error('offline');
      return {ok:true, json:async () => ({enabled:false})};
    };
    const document = {cookie:'', currentScript: {src:'https://example.test/wish-entry.js',
      dataset: {authenticated:String(mode !== 'guest')}}};
    vm.runInNewContext(fs.readFileSync(require.resolve('../dist/wish-entry.js'), 'utf8'),
      {window, document, URL, AbortSignal, clearInterval});
    await new Promise(resolve => setImmediate(resolve));
    await window.CampusWishTree.open({open:false});
    assert.equal(window.CampusWishTree.blocking, false);
    assert.match(alerts[0], mode === 'guest' ? /로그인/ : /이용할 수 없어요/);
    assert.equal(requests > 0, mode !== 'guest');
  }
});

test('개방 후 첫 입력으로 진입하고 조회 중 중복 입력과 정지·세션 종료를 처리한다', async () => {
  for (const mode of ['open', 'repeat', 'pause', 'logout', 'sessionChange', 'otherDialog', 'moved']) {
    const window = new EventTarget();
    const alerts = [];
    const response = enabled => ({ok:true, json:async () => ({enabled})});
    const check = Promise.withResolvers();
    let calls = 0, opened = 0;
    window.fetch = async () => ++calls === 1 ? response(false) : check.promise;
    window.alert = msg => alerts.push(msg);
    const document = {
      cookie:'', currentScript:{src:'https://example.test/wish-entry.js', dataset:{}},
      createElement:() => ({style:{}, focus(){}})
    };
    const dialog = {
      open:false, childNodes:[], getAttribute(){}, removeAttribute(){}, setAttribute(){},
      replaceChildren(){}, addEventListener(){}, showModal(){this.open=true; opened++;}
    };
    vm.runInNewContext(fs.readFileSync(require.resolve('../dist/wish-entry.js'), 'utf8'),
      {window, document, URL, AbortSignal, clearInterval, setInterval(){}});
    await new Promise(resolve => setImmediate(resolve));
    const first = window.CampusWishTree.open(dialog);
    const second = mode === 'repeat' ? window.CampusWishTree.open(dialog) : null;
    if (mode === 'pause') window.dispatchEvent(new CustomEvent('campus:freeze',{detail:{blocking:true}}));
    if (mode === 'logout') window.dispatchEvent(new Event('wish-tree:session-end'));
    if (mode === 'sessionChange') document.cookie='campus_csrftoken=changed';
    if (mode === 'otherDialog') dialog.open=true;
    if (mode === 'moved') window.CampusApp={data:{id:'class'}};
    check.resolve(response(true));
    await Promise.all([first, second]);
    assert.equal(calls, 2);
    assert.deepEqual(alerts, []);
    assert.equal(opened, mode === 'open' || mode === 'repeat' ? 1 : 0, mode);
  }
});

test('소원트리 재진입 시 HTML 주소만 갱신하고 맵에 보관한 초안은 유지한다', async () => {
  const window = new EventTarget();
  window.fetch = async () => ({ok:true, json:async () => ({enabled:true})});
  const document = {
    cookie:'', currentScript:{src:'https://example.test/static/campus/wish-entry.js?v=build', dataset:{}},
    createElement:() => ({style:{}, focus(){}})
  };
  const dialog = Object.assign(new EventTarget(), {
    childNodes:[], getAttribute(){return null;}, removeAttribute(){}, setAttribute(){},
    replaceChildren(frame){this.frame=frame;}, showModal(){this.open=true;}, close(){this.open=false;}
  });
  let now = 1000;
  vm.runInNewContext(fs.readFileSync(require.resolve('../dist/wish-entry.js'), 'utf8'),
    {window, document, URL, AbortSignal, clearInterval, setInterval(){}, Date:{now:()=>now}});
  await new Promise(resolve => setImmediate(resolve));
  const tree = window.CampusWishTree;
  await tree.open(dialog);
  const first = new URL(dialog.frame.src);
  tree.draft.body = '새해 소원';
  tree.close();
  now += 1000;
  await tree.open(dialog);
  const second = new URL(dialog.frame.src);
  assert.equal(second.origin + second.pathname, 'https://example.test/static/campus/wish-tree.html');
  assert.notEqual(second.search, first.search);
  assert.equal(tree.draft.body, '새해 소원');
  tree.close();
});

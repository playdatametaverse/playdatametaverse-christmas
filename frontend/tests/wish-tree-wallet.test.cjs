const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

test('only a confirmed wish reward refreshes the campus point wallet', () => {
  const window = new EventTarget();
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
  assert.equal(refreshes, 0);
  window.CampusWishTree.wallet({note_count: 0, shard_balance: 100}, 'DONE', true);
  window.CampusWishTree.wallet({note_count: 0, shard_balance: 100}, 'NONE', true);
  assert.equal(refreshes, 2);
  assert.deepEqual(balances, [100]);
  assert.deepEqual(items, [1, 1, 1, 1, 0, 0]);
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
    const document = {currentScript: {src:'https://example.test/wish-entry.js',
      dataset: {authenticated:String(mode !== 'guest')}}};
    vm.runInNewContext(fs.readFileSync(require.resolve('../dist/wish-entry.js'), 'utf8'),
      {window, document, URL, AbortSignal, clearInterval});
    await new Promise(resolve => setImmediate(resolve));
    window.CampusWishTree.open({open:false});
    assert.equal(window.CampusWishTree.blocking, false);
    assert.match(alerts[0], mode === 'guest' ? /로그인/ : /이용할 수 없어요/);
    assert.equal(requests > 0, mode !== 'guest');
  }
});

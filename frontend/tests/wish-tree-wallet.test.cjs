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
  window.addEventListener('campus:wallet', event => balances.push(event.detail.balance));
  window.addEventListener('wish-tree:wallet', event => items.push(event.detail.note_count));
  for (const state of [undefined, 'NONE', 'PENDING', 'FAILED']) {
    window.CampusWishTree.wallet({note_count: 1, shard_balance: 0}, state);
  }
  assert.deepEqual(balances, []);
  window.CampusWishTree.wallet({note_count: 0, shard_balance: 100}, 'DONE');
  assert.deepEqual(balances, [100]);
  assert.deepEqual(items, [1, 1, 1, 1, 0]);
});

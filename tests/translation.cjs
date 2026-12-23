// Exercise the extension without a browser, network request or real page data.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function extension() {
  const tabs = [];
  const menus = [];
  let install;
  let click;
  const chrome = {
    runtime: {onInstalled: {addListener(fn) { install = fn; }}},
    contextMenus: {
      removeAll(done) { menus.length = 0; done(); },
      create(item) { menus.push(item); },
      onClicked: {addListener(fn) { click = fn; }},
    },
    tabs: {create({url}) { tabs.push(new URL(url)); }},
  };
  vm.runInNewContext(fs.readFileSync(require.resolve('../extension/translate.js'), 'utf8'), {chrome, URL});
  install();
  return {tabs, menus, click};
}

test('registration and unsupported pages open no tabs', () => {
  const {tabs, menus, click} = extension();
  assert.deepEqual(menus.map(item => item.title), ['翻译此页', '翻译选中文字']);
  for (const pageUrl of ['file:///tmp/notes', 'chrome://settings', 'data:text/plain,hi']) {
    click({menuItemId: 'page', pageUrl});
  }
  click({menuItemId: 'page', pageUrl: 'https://example.org/', frameUrl: 'file:///tmp/notes'});
  click({menuItemId: 'selection', pageUrl: 'https://example.org/', selectionText: ' '});
  assert.equal(tabs.length, 0);
});

test('page translation omits credentials and fragment', () => {
  const {tabs, click} = extension();
  click({menuItemId: 'page', pageUrl: 'https://user:pass@example.org/page?a=1&b=2#private'});
  assert.equal(tabs.length, 1);
  assert.equal(tabs[0].origin + tabs[0].pathname, 'https://translate.google.com/translate');
  assert.equal(tabs[0].searchParams.get('u'), 'https://example.org/page?a=1&b=2');
  assert.equal(tabs[0].searchParams.get('tl'), 'zh-CN');
});

test('selection translation sends only the selected text and translation options', () => {
  const {tabs, click} = extension();
  const selectionText = '中文 & C++ #1';
  click({menuItemId: 'selection', pageUrl: 'https://example.org/private', selectionText});
  assert.equal(tabs.length, 1);
  assert.equal(tabs[0].origin, 'https://translate.google.com');
  assert.deepEqual(Object.fromEntries(tabs[0].searchParams), {
    sl: 'auto', tl: 'zh-CN', text: selectionText, op: 'translate'
  });
});

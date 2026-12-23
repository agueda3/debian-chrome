// Exercise clipboard consent without a browser, a VNC server or a real clipboard.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {setImmediate: settle} = require('node:timers/promises');

const script = fs.readFileSync(require.resolve('../web/client.js'), 'utf8').replace(/^import .*$/gm, '');

function target() {
  const listeners = {};
  return {
    hidden: true,
    addEventListener(type, fn) { (listeners[type] ??= []).push(fn); },
    emit(type, event = {}) {
      for (const fn of listeners[type] ?? []) fn(event);
      this['on' + type]?.(event);
    },
    querySelectorAll() { return []; },
    setAttribute() {}, close() {}, focus() {},
  };
}

function client() {
  const writes = [], keys = [], elements = {};
  const byId = id => elements[id] ??= target();
  const window = target();
  const session = {...target(), sendKey(...args) { keys.push(args); }};
  const Key = {XK_Control_L: 0xffe3, XK_Insert: 0xff63, XK_c: 0x63};
  vm.runInNewContext(script, {
    URL, Blob, Key, window, location: {href: 'https://example.org/desktop/'},
    document: {...target(), getElementById: byId, hasFocus: () => true},
    navigator: {clipboard: {async writeText(text) { writes.push(text); }}},
    RFB: class { constructor() { return session; } },
    setTimeout() {}, clearTimeout() {},
  });
  session.emit('connect');
  const screen = byId('screen');
  const pointer = (button = 2, isTrusted = true) => screen.emit('pointerdown', {button, isTrusted});
  const clipboard = text => session.emit('clipboard', {detail: {text}});
  return {window, screen, session, pointer, clipboard, writes, keys, Key,
          local: byId('copy-local'), copy: byId('copy')};
}

test('only a trusted right click offers a local copy, and writing requires confirmation', async () => {
  const {pointer, clipboard, writes, local} = client();
  clipboard('unsolicited');
  pointer(0);
  clipboard('left click');
  pointer(2, false);
  clipboard('untrusted');
  await settle();
  assert.equal(local.hidden, true);
  pointer();
  clipboard('选中文字');
  await settle();
  assert.equal(local.hidden, false);
  assert.deepEqual(writes, []);
  local.emit('click', {isTrusted: true});
  await settle();
  assert.equal(local.hidden, true);
  clipboard('later update');
  await settle();
  assert.deepEqual(writes, ['选中文字']);
});

for (const event of ['blur', 'disconnect']) {
  test(event + ' discards the pending local copy', async () => {
    const {window, session, pointer, clipboard, local, writes} = client();
    pointer();
    clipboard('discard me');
    await settle();
    assert.equal(local.hidden, false);
    (event === 'blur' ? window : session).emit(event);
    assert.equal(local.hidden, true);
    local.emit('click', {isTrusted: true});
    clipboard('late reply');
    await settle();
    assert.deepEqual(writes, []);
    assert.equal(local.hidden, true);
  });
}

test('sidebar copy sends Ctrl+Insert and never interrupts a terminal with Ctrl+C', async () => {
  const {copy, clipboard, keys, Key, writes} = client();
  copy.emit('click', {isTrusted: true});
  assert.deepEqual(keys, [[Key.XK_Control_L, 'ControlLeft', true], [Key.XK_Insert, 'Insert'],
                          [Key.XK_Control_L, 'ControlLeft', false]]);
  clipboard('terminal');
  await settle();
  assert.deepEqual(writes, ['terminal']);
});

test('Ctrl+Insert, Ctrl+Shift+C and Ctrl+C each request one remote clipboard reply', async () => {
  for (const [key, shiftKey] of [['Insert', false], ['C', true], ['c', false]]) {
    const {screen, clipboard, writes, keys} = client();
    let intercepted = false;
    screen.emit('keydown', {
      key, code: key === 'Insert' ? key : 'KeyC', shiftKey, ctrlKey: true, isTrusted: true,
      preventDefault() { intercepted = true; },
      stopPropagation() { intercepted = true; },
    });
    if (key === 'c') {
      assert.equal(intercepted, false);
      assert.deepEqual(keys, []); // Let noVNC handle the original Ctrl+C exactly once.
    }
    clipboard('requested');
    clipboard('unsolicited');
    await settle();
    assert.deepEqual(writes, ['requested'], key);
  }
});

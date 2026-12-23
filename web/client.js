import RFB from '/core/rfb.js';
import Key from '/core/input/keysym.js';

const byId = id => document.getElementById(id);
const tools = byId('tools');
const toggle = byId('toggle');
const menu = byId('menu');
const editor = byId('editor');
const text = byId('text');
const send = byId('send');
const fullscreen = byId('fullscreen');
const url = new URL('/ws', location.href);
url.protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';

let remote;
let failures = 0;
let pasteTimer;

function connect() {
  byId('message').textContent = '正在连接远程浏览器';
  byId('spinner').hidden = false;
  byId('hint').textContent = '';
  try {
    remote = new RFB(byId('screen'), url.href);
  } catch {
    disconnected();
    return;
  }
  remote.scaleViewport = true;
  remote.resizeSession = true;
  remote.background = '#10151e';
  const timeout = setTimeout(() => remote.disconnect(), 20000);
  remote.addEventListener('connect', () => {
    clearTimeout(timeout);
    failures = 0;
    byId('connection').hidden = true;
    tools.hidden = false;
    remote.focus();
  });
  remote.addEventListener('disconnect', () => {
    clearTimeout(timeout);
    disconnected();
  });
}

function disconnected() {
  remote = null;
  editor.close();
  setMenu(false);
  tools.hidden = true;
  byId('connection').hidden = false;
  byId('spinner').hidden = true;
  byId('message').textContent = '远程连接已断开';
  byId('retry').hidden = false;
  const delay = [2, 4, 8, 16][failures++];
  if (delay) {
    byId('hint').textContent = `${delay} 秒后自动重连`;
    setTimeout(connect, delay * 1000);
  } else {
    byId('hint').textContent = '请检查网络和服务器状态后重试。';
  }
}

function setMenu(open) {
  menu.hidden = !open;
  toggle.setAttribute('aria-expanded', String(open));
  if (!open) remote?.focus();
}

toggle.onclick = () => setMenu(menu.hidden);
byId('screen').addEventListener('pointerdown', () => setMenu(false));
tools.addEventListener('keydown', event => {
  if (event.key === 'Escape') setMenu(false);
});

function ctrl(key, code) {
  remote.sendKey(Key.XK_Control_L, 'ControlLeft', true);
  remote.sendKey(key, code);
  remote.sendKey(Key.XK_Control_L, 'ControlLeft', false);
}

byId('address').onclick = () => {
  setMenu(false);
  ctrl(Key.XK_l, 'KeyL');
  if (matchMedia('(pointer: coarse)').matches) editor.showModal();
};
byId('enter').onclick = () => {
  setMenu(false);
  remote.sendKey(Key.XK_Return, 'Enter');
};
byId('paste').onclick = () => {
  setMenu(false);
  editor.showModal();
};
byId('cancel').onclick = () => editor.close();
editor.onclose = () => {
  clearTimeout(pasteTimer);
  text.value = '';
  text.readOnly = false;
  send.disabled = true;
  remote?.focus();
};
text.oninput = () => { send.disabled = !text.value; };
send.onclick = () => {
  send.disabled = true;
  text.readOnly = true;
  remote.clipboardPasteFrom(text.value);
  // TigerVNC negotiates clipboard contents asynchronously before Ctrl+V.
  pasteTimer = setTimeout(() => {
    if (editor.open && remote) {
      ctrl(Key.XK_v, 'KeyV');
      editor.close();
    }
  }, 300);
};

fullscreen.hidden = !document.fullscreenEnabled;
document.addEventListener('fullscreenchange', () => {
  fullscreen.querySelector('span').textContent = document.fullscreenElement ? '退出全屏' : '全屏';
});
fullscreen.onclick = async () => {
  try {
    if (document.fullscreenElement) await document.exitFullscreen();
    else await document.documentElement.requestFullscreen();
    setMenu(false);
  } catch {
    fullscreen.querySelector('span').textContent = '全屏不可用';
  }
};

connect();

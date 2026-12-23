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
const screen = byId('screen');
const selection = byId('selection');
const selected = byId('selected');
const url = new URL('/ws', location.href);
url.protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';

let remote;
let failures = 0;
let pendingCopy;
let noticeTimer;

function connect() {
  byId('message').textContent = '正在连接远程浏览器';
  byId('spinner').hidden = false;
  byId('hint').textContent = '';
  try {
    remote = new RFB(screen, url.href);
  } catch {
    disconnected();
    return;
  }
  remote.scaleViewport = true;
  remote.resizeSession = true;
  remote.background = '#10151e';
  remote.addEventListener('clipboard', event => pendingCopy?.(event.detail.text));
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
  pendingCopy?.(null);
  selection.close();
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
screen.addEventListener('pointerdown', () => setMenu(false));
tools.addEventListener('keydown', event => {
  if (event.key === 'Escape') setMenu(false);
});

function ctrl(key, code) {
  remote.sendKey(Key.XK_Control_L, 'ControlLeft', true);
  remote.sendKey(key, code);
  remote.sendKey(Key.XK_Control_L, 'ControlLeft', false);
}

function notify(message) {
  clearTimeout(noticeTimer);
  const notice = byId('notice');
  notice.textContent = message;
  notice.hidden = false;
  noticeTimer = setTimeout(() => { notice.hidden = true; }, 1800);
}

// Use only the text of a user-initiated paste. Never poll the local clipboard.
function paste(value) {
  if (!value) return notify('请粘贴纯文本');
  if (new Blob([value], {endings: 'transparent'}).size > 120 * 1024) {
    return notify('文本过长，请分段粘贴');
  }
  pendingCopy?.(null);
  remote.clipboardPasteFrom(value);
  ctrl(Key.XK_v, 'KeyV');
}

// Ignore unsolicited remote clipboard changes. One user gesture authorizes one reply.
async function requestCopy() {
  const session = remote;
  pendingCopy?.(null);
  const result = new Promise(resolve => {
    const timeout = setTimeout(() => pendingCopy?.(''), 3500);
    pendingCopy = value => {
      clearTimeout(timeout);
      pendingCopy = null;
      resolve(document.hasFocus() ? value : null);
    };
  });
  try {
    // Safari requires write() to start inside the initiating keyboard/click event.
    if (navigator.clipboard?.write && window.ClipboardItem) {
      const data = result.then(value => {
        if (!value) throw new Error('Copy canceled');
        return new Blob([value], {type: 'text/plain'});
      });
      data.catch(() => {}); // The permission check may reject before reading data.
      await navigator.clipboard.write([new ClipboardItem({'text/plain': data})]);
    } else {
      const value = await result;
      if (!value) throw new Error('No text');
      await navigator.clipboard.writeText(value);
    }
    notify('已复制到本机');
  } catch {
    const value = await result;
    if (value === null || remote !== session || !document.hasFocus()) return;
    if (!value) return notify('请先选中远程文字，再复制');
    selected.value = value;
    selection.showModal();
    selected.select();
  }
}

window.addEventListener('blur', () => pendingCopy?.(null));
screen.addEventListener('keydown', event => {
  if (!remote || !event.isTrusted || event.isComposing) return;
  // noVNC maps Command to Alt. Translate Mac editing shortcuts to Linux Ctrl.
  if (event.key === 'Meta') {
    event.stopPropagation();
    return;
  }
  if ((!event.ctrlKey && !event.metaKey) || event.altKey) return;
  const key = event.key.toLowerCase();
  if (key === 'v') {
    // Preserve the native paste event while bypassing noVNC's key handler.
    event.stopPropagation();
    return;
  }
  if (event.shiftKey) return;
  if (key === 'c' || key === 'x') requestCopy();
  if (event.metaKey && ['a', 'c', 'x'].includes(key)) {
    event.stopPropagation();
    event.preventDefault();
    ctrl(Key['XK_' + key], 'Key' + key.toUpperCase());
  }
}, true);
screen.addEventListener('paste', event => {
  if (!remote || !event.isTrusted) return;
  event.preventDefault();
  paste(event.clipboardData?.getData('text/plain'));
});
byId('copy').onclick = () => {
  setMenu(false);
  requestCopy();
  ctrl(Key.XK_c, 'KeyC');
};
byId('done').onclick = () => selection.close();
selection.onclose = () => {
  selected.value = '';
  remote?.focus();
};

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
  text.value = '';
  send.disabled = true;
  remote?.focus();
};
text.oninput = () => { send.disabled = !text.value; };
send.onclick = () => {
  paste(text.value);
  editor.close();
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

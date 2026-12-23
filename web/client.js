import RFB from './core/rfb.js';
import Key from './core/input/keysym.js';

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
const copyLocal = byId('copy-local');
const clearDialog = byId('clear-dialog');
const clearCancel = byId('clear-cancel');
const clearConfirm = byId('clear-confirm');
const clearResult = byId('clear-result');
const url = new URL('./ws', location.href);
url.protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';

let remote;
let failures = 0;
let pendingCopy;
let contextCopyUntil = 0;
let offerTimer;
let noticeTimer;

function connect() {
  byId('message').textContent = '正在连接远程桌面';
  byId('spinner').hidden = false;
  byId('hint').textContent = '';
  byId('retry').hidden = true;
  try {
    remote = new RFB(screen, url.href);
  } catch {
    disconnected();
    return;
  }
  const session = remote;
  session.scaleViewport = true;
  session.resizeSession = true;
  session.background = '#10151e';
  session.addEventListener('clipboard', event => {
    if (session !== remote) return;
    const value = event.detail.text;
    if (pendingCopy) pendingCopy(value);
    else if (value && document.hasFocus() && Date.now() < contextCopyUntil) offerCopy(value);
    else dismissOffer();
  });
  const timeout = setTimeout(() => session.disconnect(), 20000);
  session.addEventListener('connect', () => {
    clearTimeout(timeout);
    if (remote !== session) return;
    failures = 0;
    byId('connection').hidden = true;
    tools.hidden = false;
    remote.focus();
  });
  session.addEventListener('disconnect', () => {
    clearTimeout(timeout);
    if (remote === session) disconnected();
  });
}

function disconnected() {
  remote = null;
  dismissOffer();
  pendingCopy?.(null);
  selection.close();
  editor.close();
  if (!clearConfirm.disabled) clearDialog.close();
  setMenu(false);
  tools.hidden = true;
  byId('connection').hidden = false;
  byId('spinner').hidden = true;
  byId('message').textContent = '远程桌面连接已断开';
  byId('retry').hidden = false;
  const delay = [1, 2, 3, 5, 8][Math.min(failures++, 4)];
  // A fresh desktop with WARP checks can take up to 210 seconds to start.
  if (failures <= 32) {
    byId('hint').textContent = `正在等待远程桌面就绪，${delay} 秒后自动重连`;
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
screen.addEventListener('pointerdown', event => {
  setMenu(false);
  if (remote && event.isTrusted && event.button === 2) {
    pendingCopy?.(null);
    dismissOffer();
    contextCopyUntil = Date.now() + 15000;
  }
}, true);
tools.addEventListener('keydown', event => {
  if (event.key === 'Escape') setMenu(false);
});

function shortcut(modifier, modifierCode, key, code) {
  remote.sendKey(modifier, modifierCode, true);
  remote.sendKey(key, code);
  remote.sendKey(modifier, modifierCode, false);
}

function ctrl(key, code) {
  shortcut(Key.XK_Control_L, 'ControlLeft', key, code);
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
  dismissOffer();
  if (!value) return notify('请粘贴纯文本');
  if (new Blob([value], {endings: 'transparent'}).size > 120 * 1024) {
    return notify('文本过长，请分段粘贴');
  }
  pendingCopy?.(null);
  remote.clipboardPasteFrom(value);
  ctrl(Key.XK_v, 'KeyV');
}

function dismissOffer() {
  clearTimeout(offerTimer);
  contextCopyUntil = 0;
  copyLocal.hidden = true;
  copyLocal.onclick = null;
}

// A remote context menu action is invisible to noVNC. Require a local click
// before writing anything, even if a remote app updates the clipboard.
function offerCopy(value) {
  dismissOffer();
  byId('notice').hidden = true;
  copyLocal.hidden = false;
  copyLocal.onclick = () => {
    remote?.focus();
    requestCopy(value);
  };
  offerTimer = setTimeout(dismissOffer, 10000);
}

async function requestCopy(offeredText) {
  const session = remote;
  dismissOffer();
  pendingCopy?.(null);
  const result = offeredText ? Promise.resolve(offeredText) : new Promise(resolve => {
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

window.addEventListener('blur', () => {
  dismissOffer();
  pendingCopy?.(null);
});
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
  if (event.ctrlKey && (key === 'insert' || (event.shiftKey && key === 'c'))) {
    requestCopy();
    return; // noVNC forwards the shortcut to the terminal.
  }
  if (event.shiftKey) return;
  if (key === 'c' || key === 'x') requestCopy();
  if (event.metaKey && ['a', 'c', 'x'].includes(key)) {
    event.stopPropagation();
    event.preventDefault();
    if (key === 'c') ctrl(Key.XK_Insert, 'Insert');
    else ctrl(Key['XK_' + key], 'Key' + key.toUpperCase());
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
  // Works in both graphical apps and terminals without sending SIGINT.
  ctrl(Key.XK_Insert, 'Insert');
};
byId('done').onclick = () => selection.close();
selection.onclose = () => {
  selected.value = '';
  remote?.focus();
};

byId('desktop').onclick = () => {
  setMenu(false);
  shortcut(Key.XK_Super_L, 'MetaLeft', Key.XK_d, 'KeyD');
};
byId('switch-window').onclick = () => {
  setMenu(false);
  shortcut(Key.XK_Alt_L, 'AltLeft', Key.XK_Tab, 'Tab');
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
byId('ime').onclick = () => {
  setMenu(false);
  ctrl(Key.XK_space, 'Space');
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

for (const button of menu.querySelectorAll('[data-clear]')) {
  button.onclick = () => {
    setMenu(false);
    dismissOffer();
    pendingCopy?.(null);
    const scope = button.dataset.clear;
    const restart = scope === 'restart';
    clearDialog.dataset.scope = scope;
    byId('clear-title').textContent = button.textContent.trim() + '？';
    byId('clear-action').textContent = restart
      ? '将断开所有桌面连接，结束全部终端会话，关闭运行中的桌面应用，并清空以下应用在这台 VPS 上的持久和临时资料。'
      : '将关闭以下应用，删除它们在这台 VPS 上的持久资料和临时资料。';
    byId('clear-preserved').textContent = restart
      ? '请先保存文档，未保存的修改会丢失。保留已保存的桌面文档、Telegram 云端消息、其他文件、密码和配置。VPS 不会重启，页面会自动重连。'
      : '保留桌面文档、Telegram 云端消息、其他文件、终端、桌面密码和配置。';
    for (const app of ['chrome', 'browser', 'telegram']) {
      byId(app + '-data').hidden = !restart && scope !== 'all' && scope !== app;
    }
    byId('clear-details').hidden = false;
    clearResult.textContent = '';
    clearCancel.textContent = '取消';
    clearConfirm.textContent = restart ? '确认清空并重启' : '确认清空';
    clearConfirm.hidden = false;
    clearConfirm.disabled = false;
    clearDialog.showModal();
    byId('clear-details').scrollTop = 0;
  };
}

clearCancel.onclick = () => clearDialog.close();
clearDialog.onclose = () => remote?.focus();
clearDialog.oncancel = event => {
  // Closing the dialog cannot cancel a deletion already sent to the server.
  if (clearCancel.disabled) event.preventDefault();
};
clearConfirm.onclick = async () => {
  if (!clearDialog.open || clearConfirm.disabled || !remote) return;
  const scope = clearDialog.dataset.scope;
  clearCancel.disabled = clearConfirm.disabled = true;
  clearResult.textContent = '正在清空资料…';
  const controller = new AbortController();
  // A combined cleanup can wait up to 40 seconds for each of two services.
  const timeout = setTimeout(() => controller.abort(), 90000);
  let status;
  try {
    const response = await fetch('./clear', {
      method: 'POST',
      mode: 'same-origin',
      credentials: 'same-origin',
      redirect: 'error',
      referrerPolicy: 'origin',
      headers: {'Content-Type': 'application/json', 'X-Debian-Chrome': 'clear'},
      body: JSON.stringify({scope}),
      signal: controller.signal,
    });
    status = response.status;
  } catch {
    // A lost response leaves the outcome unknown. Never retry automatically.
  } finally {
    clearTimeout(timeout);
  }
  byId('clear-title').textContent = byId('clear-title').textContent.slice(0, -1);
  byId('clear-details').hidden = true;
  if (status === 204) {
    clearResult.textContent = scope === 'restart'
      ? '已清空两款浏览器和 Telegram 的本地资料。页面会自动重连新桌面。'
      : '已清空所选应用在这台 VPS 上的资料。';
  } else if (status === 409) {
    clearResult.textContent = '服务正忙，请稍后再试。';
  } else {
    clearResult.textContent = '无法确认清理是否完成。请检查连接和应用资料后再试。';
  }
  clearConfirm.hidden = true;
  clearCancel.disabled = false;
  clearCancel.textContent = '关闭';
  clearCancel.focus();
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

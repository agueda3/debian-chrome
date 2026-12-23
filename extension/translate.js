chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.removeAll(() => {
    const documentUrlPatterns = ['http://*/*', 'https://*/*'];
    // Only one command matches at a time, so Chromium need not group them.
    chrome.contextMenus.create({
      id: 'page', title: '翻译此页', contexts: ['page'], documentUrlPatterns
    });
    chrome.contextMenus.create({
      id: 'selection', title: '翻译选中文字', contexts: ['selection'], documentUrlPatterns
    });
  });
});

function webUrl(value) {
  try {
    const url = new URL(value);
    if (url.protocol === 'http:' || url.protocol === 'https:') return url;
  } catch {
    // No usable page URL.
  }
}

chrome.contextMenus.onClicked.addListener(info => {
  const page = webUrl(info.pageUrl);
  if (!page || (info.frameUrl && !webUrl(info.frameUrl))) return;

  const target = new URL('https://translate.google.com/?sl=auto&tl=zh-CN');
  if (info.menuItemId === 'selection') {
    if (!info.selectionText?.trim()) return;
    target.searchParams.set('text', info.selectionText);
    target.searchParams.set('op', 'translate');
  } else if (info.menuItemId === 'page') {
    // Omit embedded credentials and client-side fragments.
    page.username = '';
    page.password = '';
    page.hash = '';
    target.pathname = '/translate';
    target.searchParams.set('u', page.href);
  } else {
    return;
  }
  chrome.tabs.create({url: target.href});
});

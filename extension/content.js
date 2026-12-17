(function () {
  'use strict';

  // WhatsApp Web 是 SPA，偶尔会重复注入脚本，这里防一手。
  if (window.__wigTranslatorLoaded) return;
  window.__wigTranslatorLoaded = true;
  var WAProto = window.WigWhatsAppProtocol || null;

  var DIRECTION_OPTIONS = [
    { value: 'zh-en', label: '中文 → English', source: 'zh-CN', target: 'en' },
    { value: 'zh-es', label: '中文 → Español', source: 'zh-CN', target: 'es' },
    { value: 'zh-de', label: '中文 → Deutsch', source: 'zh-CN', target: 'de' },
    { value: 'auto-zh', label: '客户来信 → 中文（自动识别）', source: 'auto', target: 'zh-CN' }
  ];

  var REASON_OPTIONS = [
    { value: 'term', label: '术语错' },
    { value: 'tone', label: '语气不对' },
    { value: 'meaning', label: '意思变了' },
    { value: 'omission', label: '漏译' },
    { value: 'grammar', label: '语法别扭' },
    { value: 'other', label: '其他' }
  ];

  var COMMUNICATE_TARGET_OPTIONS = [
    { value: 'en', label: 'English' },
    { value: 'es', label: 'Español' },
    { value: 'de', label: 'Deutsch' }
  ];

  // 当前会话最多带给后端的上下文范围；超限时保留最新的消息和文本。
  var CONTEXT_MAX_MESSAGES = 200;
  var CONTEXT_MAX_CHARS = 30000;
  var CONTEXT_MAX_MESSAGE_CHARS = 10000;
  var CONTEXT_MAX_AGE_MS = 30 * 24 * 60 * 60 * 1000;
  var CONTEXT_SCROLL_ROUNDS = 10;
  var CONTEXT_SCROLL_DELAY_MS = 220;
  var COMMUNICATE_INPUT_MAX_CHARS = 4000;
  var THREAD_HISTORY_MAX_MESSAGES = 8;
  var THREAD_HISTORY_MAX_CHARS = 12000;
  var THREAD_TURN_MAX_CHARS = 2000;
  var THREAD_DISPLAY_MAX_MESSAGES = 80;

  var ICON_PIN = '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 3h6l-.8 5 3 2v2H4.8v-2l3-2L7 3z"/><path d="M10 12v5"/></svg>';
  var ICON_GEAR = '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="10" cy="10" r="2.5"/><path d="M10 2.5v2M10 15.5v2M2.5 10h2M15.5 10h2M4.7 4.7l1.4 1.4M13.9 13.9l1.4 1.4M15.3 4.7l-1.4 1.4M6.1 13.9l-1.4 1.4"/></svg>';
  var ICON_COLLAPSE = '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 5l5 5-5 5"/></svg>';
  var ICON_SEND = '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10 15V4"/><path d="M6 8l4-4 4 4"/></svg>';

  function buildHtml() {
    return [
      '<style>',
      '@keyframes wt-drawer-in{from{opacity:0;transform:translateX(12px)}to{opacity:1;transform:translateX(0)}}',
      '.wt-fab{position:fixed;right:0;top:42%;transform:translateY(-50%);z-index:2147483000;width:32px;height:84px;border:1px solid #e5e7eb;border-right:0;border-radius:10px 0 0 10px;background:#fff;color:#111827;font:600 12px/1 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;cursor:pointer;box-shadow:-2px 2px 12px rgba(0,0,0,.12);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:5px;padding:0;transition:width .15s ease,background .15s ease}',
      '.wt-fab:hover{width:36px;background:#f7f7f8}',
      '.wt-fab-arrow{font-size:15px;line-height:.7;color:#6b7280}',
      '.wt-panel{position:fixed;right:12px;top:12px;bottom:12px;z-index:2147483001;width:clamp(360px,38vw,520px);max-width:calc(100vw - 24px);display:flex;flex-direction:column;overflow:hidden;background:#fff;color:#111827;border:1px solid #e5e7eb;border-radius:14px;box-shadow:0 12px 36px rgba(0,0,0,.16);font:13px/1.55 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;animation:wt-drawer-in .16s ease-out}',
      '.wt-panel *{box-sizing:border-box}',
      '.wt-head{height:46px;flex:0 0 46px;display:flex;align-items:center;justify-content:space-between;padding:0 10px 0 14px;border-bottom:1px solid #eceef1;background:#fff}',
      '.wt-head-title{font-size:13px;font-weight:600;white-space:nowrap}',
      '.wt-head-actions{display:flex;align-items:center;gap:2px}',
      '.wt-icon{width:30px;height:30px;border:0;border-radius:7px;background:transparent;color:#6b7280;display:inline-flex;align-items:center;justify-content:center;cursor:pointer;padding:0}',
      '.wt-icon:hover{background:#f3f4f6;color:#111827}',
      '.wt-icon.active{background:#eceef1;color:#111827}',
      '.wt-icon svg{width:15px;height:15px;display:block}',
      '.wt-text-btn{border:0;background:transparent;color:#6b7280;font:11.5px/1.2 inherit;padding:5px 6px;border-radius:6px;cursor:pointer}',
      '.wt-text-btn:hover{background:#f3f4f6;color:#111827}',
      '.wt-mode-tabs{flex:0 0 auto;margin:8px 12px 6px;padding:2px;display:grid;grid-template-columns:1fr 1fr;gap:2px;background:#f3f4f6;border-radius:9px}',
      '.wt-mode-tab{border:0;background:transparent;border-radius:7px;padding:6px 4px;font:500 12px/1.2 inherit;color:#6b7280;cursor:pointer}',
      '.wt-mode-tab:hover{color:#111827}',
      '.wt-mode-tab.active{background:#fff;color:#111827;font-weight:600;box-shadow:0 1px 2px rgba(0,0,0,.08)}',
      '.wt-mode-tab:disabled{opacity:.5;cursor:default}',
      '.wt-main{flex:1;min-height:0;display:flex;flex-direction:column}',
      '.wt-thread{flex:1;min-height:0;overflow:auto;overscroll-behavior:contain;scrollbar-width:thin;background:#f7f7f8;padding:12px;display:flex;flex-direction:column;gap:10px}',
      '.wt-msg{display:flex;width:100%}',
      '.wt-msg.user{justify-content:flex-end}',
      '.wt-msg.assistant{justify-content:flex-start}',
      '.wt-user-bubble{max-width:88%;padding:7px 10px;border-radius:12px 12px 4px 12px;background:#e7e8eb;color:#111827;font-size:12.5px;line-height:1.5;white-space:pre-wrap;word-break:break-word}',
      '.wt-ai-block{width:100%;max-width:96%;padding:10px 11px;border:1px solid #eceef1;border-radius:12px 12px 12px 4px;background:#fff;color:#111827;font-size:12.5px;line-height:1.55;word-break:break-word}',
      '.wt-ai-text{white-space:pre-wrap}',
      '.wt-ai-pending{color:#6b7280}',
      '.wt-ai-error{color:#374151}',
      '.wt-reply{margin-top:8px;padding:8px;border-radius:8px;background:#f7f7f8}',
      '.wt-ai-text + .wt-reply,.wt-ai-text + .wt-details,.wt-reply + .wt-details{margin-top:8px}',
      '.wt-reply-input{display:block;width:100%;min-height:42px;border:0;outline:none;resize:vertical;background:transparent;color:#111827;font:inherit;line-height:1.55;padding:0}',
      '.wt-reply-actions{display:flex;align-items:center;gap:4px;flex-wrap:wrap;margin-top:7px}',
      '.wt-mini-btn{border:1px solid #e0e2e6;background:#fff;color:#374151;border-radius:6px;padding:3px 8px;font:11.5px/1.4 inherit;cursor:pointer}',
      '.wt-mini-btn:hover{background:#f3f4f6;color:#111827}',
      '.wt-mini-btn:disabled{opacity:.5;cursor:default}',
      '.wt-spacer{flex:1}',
      '.wt-details{margin-top:8px;border-top:1px solid #edf0f2;padding-top:7px;font-size:11.5px;color:#6b7280}',
      '.wt-details summary{cursor:pointer;list-style:none;color:#6b7280}',
      '.wt-details summary::-webkit-details-marker{display:none}',
      '.wt-details summary:before{content:"＋ ";color:#9ca3af}',
      '.wt-details[open] summary:before{content:"－ "}',
      '.wt-canonical-text{white-space:pre-wrap;margin-top:5px;color:#374151;line-height:1.5}',
      '.wt-review-note{margin-top:6px;color:#374151;font-size:11.5px}',
      '.wt-feedback-box{margin-top:7px;padding:8px;border:1px solid #e5e7eb;border-radius:8px;background:#fafafa}',
      '.wt-chips{display:flex;flex-wrap:wrap;gap:4px;margin-bottom:6px}',
      '.wt-chip{border:1px solid #d1d5db;background:#fff;border-radius:999px;padding:2px 7px;font:11px/1.4 inherit;color:#4b5563;cursor:pointer}',
      '.wt-chip.active{background:#111827;border-color:#111827;color:#fff}',
      '.wt-feedback-box textarea,.wt-feedback-box input{width:100%;border:1px solid #e5e7eb;border-radius:6px;background:#fff;padding:6px 8px;color:#111827;font:11.5px/1.45 inherit}',
      '.wt-feedback-box input{margin-top:5px}',
      '.wt-feedback-box textarea{resize:vertical;min-height:42px}',
      '.wt-feedback-actions{display:flex;gap:6px;margin-top:6px}',
      '.wt-composer{flex:0 0 auto;padding:9px 10px 10px;background:#fff;border-top:1px solid #eceef1}',
      '.wt-compose-box{background:#f7f7f8;border:1px solid #e5e7eb;border-radius:12px;padding:8px 8px 6px}',
      '.wt-compose-input{display:block;width:100%;min-height:28px;max-height:140px;border:0;outline:none;resize:none;background:transparent;color:#111827;font:13px/1.5 inherit;padding:1px 2px;overflow-y:auto}',
      '.wt-compose-input::placeholder{color:#9ca3af}',
      '.wt-compose-tools{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-top:4px}',
      '.wt-compose-options{display:flex;align-items:center;gap:2px;min-width:0}',
      '.wt-tool-select{border:0;outline:none;background:transparent;color:#6b7280;font:11.5px/1.4 inherit;padding:4px;max-width:165px;cursor:pointer}',
      '.wt-tool-select:hover{color:#111827}',
      '.wt-send-btn{width:28px;height:28px;flex:0 0 28px;border:0;border-radius:7px;background:#111827;color:#fff;display:inline-flex;align-items:center;justify-content:center;cursor:pointer;padding:0}',
      '.wt-send-btn:hover{background:#374151}',
      '.wt-send-btn:disabled{background:#9ca3af;cursor:default}',
      '.wt-send-btn svg{width:15px;height:15px;display:block}',
      '.wt-settings{padding:12px 14px;overflow:auto;background:#fff}',
      '.wt-field{margin-bottom:10px}',
      '.wt-field label{display:block;font-size:11.5px;color:#6b7280;margin-bottom:4px}',
      '.wt-field input{width:100%;border:1px solid #dfe1e5;border-radius:8px;background:#fff;padding:8px 9px;font:inherit;color:#111827}',
      '.wt-field input:focus{outline:2px solid #e5e7eb;outline-offset:0}',
      '.wt-toast{position:absolute;left:12px;right:12px;bottom:96px;z-index:2;background:#111827;color:#fff;border-radius:8px;padding:8px 10px;font-size:12px;text-align:center;box-shadow:0 4px 14px rgba(0,0,0,.18);pointer-events:none}',
      '[hidden]{display:none !important}',
      '</style>',
      '<button class="wt-fab" id="wt-fab" data-mode="faithful" title="展开假发客服翻译" aria-label="展开假发客服翻译" aria-expanded="false"><span>译</span><span class="wt-fab-arrow">‹</span></button>',
      '<section class="wt-panel" id="wt-panel" hidden>',
      '  <header class="wt-head">',
      '    <span class="wt-head-title">假发客服翻译</span>',
      '    <span class="wt-head-actions">',
      '      <button class="wt-text-btn" id="wt-clear-btn" type="button" title="清空当前对话">清空</button>',
      '      <button class="wt-icon" id="wt-pin-btn" type="button" title="固定展开，不自动收边" aria-label="固定展开" aria-pressed="false">' + ICON_PIN + '</button>',
      '      <button class="wt-icon" id="wt-settings-btn" type="button" title="设置" aria-label="设置">' + ICON_GEAR + '</button>',
      '      <button class="wt-icon" id="wt-close-btn" type="button" title="收起到右侧" aria-label="收起到右侧">' + ICON_COLLAPSE + '</button>',
      '    </span>',
      '  </header>',
      '  <div class="wt-mode-tabs" id="wt-mode-tabs">',
      '    <button type="button" class="wt-mode-tab active" id="wt-mode-faithful" data-mode="faithful">忠实翻译</button>',
      '    <button type="button" class="wt-mode-tab" id="wt-mode-communicate" data-mode="communicate">沟通翻译</button>',
      '  </div>',
      '  <div class="wt-main" id="wt-main">',
      '    <div class="wt-thread" id="wt-thread" aria-live="polite"></div>',
      '    <div class="wt-composer">',
      '      <div class="wt-compose-box">',
      '        <textarea class="wt-compose-input" id="wt-input" rows="1" placeholder="输入内容" aria-label="输入内容"></textarea>',
      '        <div class="wt-compose-tools">',
      '          <div class="wt-compose-options">',
      '            <select class="wt-tool-select" id="wt-direction" title="翻译方向" aria-label="翻译方向"></select>',
      '            <select class="wt-tool-select" id="wt-comm-target" title="目标语言" aria-label="目标语言" hidden></select>',
      '          </div>',
      '          <button class="wt-send-btn" id="wt-send-btn" type="button" title="翻译" aria-label="翻译">' + ICON_SEND + '</button>',
      '        </div>',
      '      </div>',
      '    </div>',
      '  </div>',
      '  <div class="wt-settings" id="wt-settings" hidden>',
      '    <div class="wt-field"><label for="wt-key">API Key</label><input id="wt-key" type="password" autocomplete="off" placeholder="向管理员要你的 Key"></div>',
      '    <div class="wt-field"><label for="wt-base">服务器地址</label><input id="wt-base" type="text" autocomplete="off" placeholder="https://104.223.73.3.sslip.io"></div>',
      '    <button class="wt-mini-btn" id="wt-save-settings" type="button">保存</button>',
      '  </div>',
      '  <div class="wt-toast" id="wt-toast" hidden></div>',
      '</section>'
    ].join('\n');
  }

  var host = document.createElement('div');
  host.id = 'wig-translator-host';
  host.style.cssText = 'all: initial;';
  (document.body || document.documentElement).appendChild(host);
  var shadow = host.attachShadow({ mode: 'open' });
  shadow.innerHTML = buildHtml();

  function $(id) {
    return shadow.getElementById(id);
  }

  var dirEl = $('wt-direction');
  DIRECTION_OPTIONS.forEach(function (opt) {
    var option = document.createElement('option');
    option.value = opt.value;
    option.textContent = opt.label;
    dirEl.appendChild(option);
  });

  var commTargetEl = $('wt-comm-target');
  COMMUNICATE_TARGET_OPTIONS.forEach(function (opt) {
    var option = document.createElement('option');
    option.value = opt.value;
    option.textContent = opt.label;
    commTargetEl.appendChild(option);
  });

  var currentMode = 'faithful';
  var faithfulMessages = [];
  var communicationMessages = [];
  var lastSettings = { apiKey: '', baseUrl: '' };
  var toastTimer = null;
  var translating = false;
  var panelIdleTimer = null;
  var panelPinned = false;
  var localMessageSeq = 0;
  var PANEL_IDLE_COLLAPSE_MS = 12000;

  function nextMessageId() {
    localMessageSeq += 1;
    return 'local-' + Date.now().toString(36) + '-' + localMessageSeq;
  }

  function askBackground(payload) {
    return new Promise(function (resolve) {
      try {
        chrome.runtime.sendMessage(payload, function (response) {
          if (chrome.runtime.lastError) {
            resolve({ ok: false, error: chrome.runtime.lastError.message || '扩展通信失败' });
            return;
          }
          resolve(response || { ok: false, error: '没有收到响应' });
        });
      } catch (error) {
        resolve({ ok: false, error: String(error) });
      }
    });
  }

  function toast(text, isError) {
    var el = $('wt-toast');
    if (!el) return;
    el.textContent = text;
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.hidden = true; }, isError ? 3500 : 1800);
  }

  function stopPanelIdleTimer() {
    if (panelIdleTimer) {
      clearTimeout(panelIdleTimer);
      panelIdleTimer = null;
    }
  }

  function resetPanelIdleTimer() {
    stopPanelIdleTimer();
    if (panelPinned || $('wt-panel').hidden || translating) return;
    if (!$('wt-settings').hidden) return;
    panelIdleTimer = setTimeout(function () {
      panelIdleTimer = null;
      if (!$('wt-panel').hidden && !translating) closePanel();
    }, PANEL_IDLE_COLLAPSE_MS);
  }

  function openPanel() {
    $('wt-panel').hidden = false;
    $('wt-fab').hidden = true;
    $('wt-fab').setAttribute('aria-expanded', 'true');
    loadSettings();
    renderModeUI();
    renderThread();
    resetPanelIdleTimer();
  }

  function closePanel() {
    stopPanelIdleTimer();
    $('wt-panel').hidden = true;
    $('wt-fab').hidden = false;
    $('wt-fab').setAttribute('aria-expanded', 'false');
  }

  function setPanelPinned(pinned) {
    panelPinned = !!pinned;
    var button = $('wt-pin-btn');
    button.classList.toggle('active', panelPinned);
    button.setAttribute('aria-pressed', panelPinned ? 'true' : 'false');
    button.title = panelPinned
      ? '已固定展开（点击恢复自动收边）'
      : '固定展开，不自动收边';
    if (panelPinned) stopPanelIdleTimer();
    else resetPanelIdleTimer();
  }

  function setSettingsVisible(show) {
    $('wt-settings').hidden = !show;
    $('wt-main').hidden = show;
    $('wt-mode-tabs').hidden = show;
    $('wt-clear-btn').hidden = show || !activeThread().length;
    if (show) stopPanelIdleTimer();
    else resetPanelIdleTimer();
    if (show) {
      $('wt-key').value = lastSettings.apiKey || '';
      $('wt-base').value = lastSettings.baseUrl || '';
    }
  }

  function loadSettings() {
    return askBackground({ type: 'getSettings' }).then(function (res) {
      if (res && res.ok && res.settings) lastSettings = res.settings;
      return lastSettings;
    });
  }

  function delay(ms) {
    return new Promise(function (resolve) { setTimeout(resolve, ms); });
  }

  function currentChatFingerprint() {
    var main = document.querySelector('#main');
    if (!main) return '';
    var header = main.querySelector('header');
    if (!header) return '';
    var titleEl = header.querySelector('[data-testid="conversation-info-header-chat-title"]') ||
      header.querySelector('span[title]') || header;
    var title = '';
    if (titleEl && titleEl.getAttribute) title = titleEl.getAttribute('title') || '';
    if (!title) title = (titleEl && (titleEl.innerText || titleEl.textContent)) || '';
    return String(title).replace(/\s+/g, ' ').trim().slice(0, 160);
  }

  function currentWhatsAppChatId() {
    if (!WAProto) return '';
    var main = document.querySelector('#main');
    if (!main) return '';
    var nodes = main.querySelectorAll('[data-id^="true_"], [data-id^="false_"]');
    for (var i = 0; i < nodes.length; i++) {
      var parsed = WAProto.parseMessageId(nodes[i].getAttribute('data-id') || '');
      if (parsed && parsed.chatId) return parsed.chatId;
    }
    return '';
  }

  function currentChatIdentity() {
    return currentChatFingerprint() || currentWhatsAppChatId();
  }

  function activeThread() {
    return currentMode === 'communicate' ? communicationMessages : faithfulMessages;
  }

  function resizeComposeInput() {
    var el = $('wt-input');
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = Math.min(140, Math.max(28, el.scrollHeight || 28)) + 'px';
  }

  function setBusy(busy) {
    translating = !!busy;
    $('wt-send-btn').disabled = !!busy;
    $('wt-input').disabled = !!busy;
    $('wt-direction').disabled = !!busy;
    $('wt-comm-target').disabled = !!busy;
    $('wt-mode-faithful').disabled = !!busy;
    $('wt-mode-communicate').disabled = !!busy;
    $('wt-clear-btn').disabled = !!busy;
    if (busy) stopPanelIdleTimer();
    else resetPanelIdleTimer();
  }

  function renderModeUI() {
    var faithful = currentMode === 'faithful';
    var communicate = !faithful;
    $('wt-mode-faithful').classList.toggle('active', faithful);
    $('wt-mode-communicate').classList.toggle('active', communicate);
    $('wt-fab').dataset.mode = currentMode;
    $('wt-panel').dataset.mode = currentMode;
    $('wt-direction').hidden = communicate;
    $('wt-comm-target').hidden = !communicate;
    $('wt-input').placeholder = communicate ? '输入消息' : '输入要翻译的内容';
    $('wt-send-btn').title = communicate ? '发送' : '翻译';
    $('wt-send-btn').setAttribute('aria-label', communicate ? '发送' : '翻译');
  }

  function setMode(mode) {
    if (mode !== 'faithful' && mode !== 'communicate') return;
    if (translating) {
      toast('正在处理，稍等一下再切换', true);
      return;
    }
    if (currentMode === mode) return;
    currentMode = mode;
    $('wt-input').value = '';
    resizeComposeInput();
    renderModeUI();
    renderThread();
    resetPanelIdleTimer();
  }
  function prePlainText(el) {
    if (!el) return '';
    var values = [];
    function add(value) {
      value = String(value || '');
      if (value && values.indexOf(value) < 0) values.push(value);
    }
    if (el.getAttribute && el.getAttribute('data-pre-plain-text') !== null) {
      add(el.getAttribute('data-pre-plain-text'));
    }
    var parent = el.closest && el.closest('[data-pre-plain-text]');
    if (parent) add(parent.getAttribute('data-pre-plain-text'));
    var found = el.querySelectorAll ? el.querySelectorAll('[data-pre-plain-text]') : [];
    for (var i = 0; i < found.length; i++) add(found[i].getAttribute('data-pre-plain-text'));
    if (!values.length) return '';
    if (values.length === 1) return values[0];

    // 引用回复里可能同时出现“被引用消息”和“本条消息”的元数据。
    // 优先取时间较新的那条；时间相同或都缺日期时，DOM 里靠后的通常是本条消息。
    var best = values[0];
    var bestTime = parseWhatsAppTimestamp(best) || 0;
    for (var j = 1; j < values.length; j++) {
      var time = parseWhatsAppTimestamp(values[j]) || 0;
      if (time >= bestTime) {
        best = values[j];
        bestTime = time;
      }
    }
    return best;
  }

  function senderNameFromPre(pre) {
    var end = pre.lastIndexOf(']');
    if (end < 0) return '';
    return cleanMetaText(pre.slice(end + 1).replace(/:\s*$/, '')).slice(0, 120);
  }

  function buildMessageTimestamp(y, m, d, hour, minute, second) {
    if (!y || m < 1 || m > 12 || d < 1 || d > 31) return null;
    var value = new Date(y, m - 1, d, hour, minute, second).getTime();
    if (!Number.isFinite(value)) return null;
    var check = new Date(value);
    if (check.getFullYear() !== y || check.getMonth() !== m - 1 || check.getDate() !== d) {
      return null;
    }
    return value;
  }

  function parseWhatsAppTimestamp(pre) {
    if (!pre) return null;
    var inside = pre.match(/\[([^\]]+)\]/);
    var raw = cleanMetaText(inside ? inside[1] : pre);
    var timeMatch = raw.match(/(清晨|早上|上午|中午|下午|傍晚|晚上|夜里|凌晨)?\s*(\d{1,2}):(\d{2})(?::(\d{2}))?\s*([AaPp]\.?\s?[Mm]\.?)?/);
    if (!timeMatch) return null;
    var hour = Number(timeMatch[2]);
    var minute = Number(timeMatch[3]);
    var secondPart = timeMatch[4] ? Number(timeMatch[4]) : 0;
    var ampm = timeMatch[5] ? timeMatch[5].replace(/[.\s]/g, '').toLowerCase() : '';
    var period = timeMatch[1] || '';
    if (ampm === 'pm' && hour < 12) hour += 12;
    if (ampm === 'am' && hour === 12) hour = 0;
    if (/下午|傍晚|晚上|夜里/.test(period) && hour < 12) hour += 12;
    if (/凌晨|早上|上午|清晨/.test(period) && hour === 12) hour = 0;

    var dateMatch = raw.match(/(\d{4})[\/\-.](\d{1,2})[\/\-.](\d{1,2})/);
    if (dateMatch) {
      return buildMessageTimestamp(
        Number(dateMatch[1]), Number(dateMatch[2]), Number(dateMatch[3]),
        hour, minute, secondPart
      );
    }
    dateMatch = raw.match(/(\d{4})\u5e74(\d{1,2})\u6708(\d{1,2})\u65e5/);
    if (dateMatch) {
      return buildMessageTimestamp(
        Number(dateMatch[1]), Number(dateMatch[2]), Number(dateMatch[3]),
        hour, minute, secondPart
      );
    }
    dateMatch = raw.match(/(\d{1,2})[\/\-.](\d{1,2})[\/\-.](\d{2,4})/);
    if (!dateMatch) return null;
    var first = Number(dateMatch[1]);
    var second = Number(dateMatch[2]);
    var y = Number(dateMatch[3]);
    if (String(dateMatch[3]).length === 2) y += y >= 70 ? 1900 : 2000;

    if (first > 12) {
      return buildMessageTimestamp(y, second, first, hour, minute, secondPart);
    }
    if (second > 12) {
      return buildMessageTimestamp(y, first, second, hour, minute, secondPart);
    }

    // 月和日都可能合法时，选最接近当前时间、且不落在未来的解释，避免
    // 浏览器区域设置与 WhatsApp 日期顺序不同，把最近消息误判成几个月前。
    var monthFirst = buildMessageTimestamp(y, first, second, hour, minute, secondPart);
    var dayFirst = buildMessageTimestamp(y, second, first, hour, minute, secondPart);
    if (monthFirst === null) return dayFirst;
    if (dayFirst === null) return monthFirst;
    var now = Date.now();
    var candidates = [monthFirst, dayFirst].filter(function (value) {
      return value <= now + 12 * 60 * 60 * 1000;
    });
    if (candidates.length) return Math.max.apply(null, candidates);
    return Math.abs(monthFirst - now) <= Math.abs(dayFirst - now) ? monthFirst : dayFirst;
  }

  function cleanVisibleText(value) {
    return String(value || '')
      .replace(/\u00a0/g, ' ')
      .trim();
  }

  function cleanMetaText(value) {
    return cleanVisibleText(value)
      .replace(/[\u200e\u200f\u202a-\u202e\u2066-\u2069]/g, '')
      .trim();
  }

  function textComparisonKey(value) {
    return cleanVisibleText(value).replace(/\s+/g, ' ');
  }

  function looksLikeTimestampOnly(value) {
    var text = cleanMetaText(value);
    return /^\d{1,2}:\d{2}(?::\d{2})?(?:\s*(?:[AaPp]\.?\s?[Mm]\.?|清晨|早上|上午|中午|下午|傍晚|晚上|夜里|凌晨))?$/.test(text);
  }

  function pushUniqueText(parts, value) {
    var clean = cleanVisibleText(value);
    if (!clean || looksLikeTimestampOnly(clean)) return;
    var key = textComparisonKey(clean);
    for (var i = 0; i < parts.length; i++) {
      var existing = textComparisonKey(parts[i]);
      if (existing === key || existing.indexOf(key) >= 0) return;
    }
    parts.push(clean);
  }

  function pushEmojiAltTexts(el, parts) {
    var images = el.querySelectorAll('img[alt]');
    for (var i = 0; i < images.length; i++) {
      var image = images[i];
      var alt = cleanVisibleText(image.getAttribute('alt') || '');
      if (!alt || alt.length > 24) continue;
      var tokens = classTokens(image);
      var looksEmoji = tokens.indexOf('emoji') >= 0 || image.hasAttribute('data-emoji') ||
        /[\u2600-\u27bf]|[\ud83c-\udbff][\udc00-\udfff]/.test(alt);
      if (looksEmoji) pushUniqueText(parts, alt);
    }
  }

  function extractMessageText(el) {
    var parts = [];
    var spans = el.querySelectorAll('.selectable-text');
    for (var i = 0; i < spans.length; i++) {
      var value = spans[i].innerText || spans[i].textContent || '';
      pushUniqueText(parts, value);
    }
    pushEmojiAltTexts(el, parts);
    if (parts.length) {
      return parts.join('\n').slice(0, CONTEXT_MAX_MESSAGE_CHARS);
    }

    // 新版 WhatsApp Web 有时不再给文字气泡挂 .selectable-text，
    // 但消息文字仍是带 dir 的 span。只取最内层文字节点，避免把时间/引用重复带进来。
    var dirSpans = el.querySelectorAll('span[dir="ltr"], span[dir="rtl"], span[dir="auto"]');
    for (var k = 0; k < dirSpans.length; k++) {
      var span = dirSpans[k];
      if (span.querySelector('span[dir="ltr"], span[dir="rtl"], span[dir="auto"]')) continue;
      pushUniqueText(parts, span.innerText || span.textContent || '');
    }
    pushEmojiAltTexts(el, parts);
    if (parts.length) {
      return parts.join('\n').slice(0, CONTEXT_MAX_MESSAGE_CHARS);
    }

    var iconNames = [];
    var icons = el.querySelectorAll('[data-icon]');
    for (var j = 0; j < icons.length; j++) {
      iconNames.push(String(icons[j].getAttribute('data-icon') || '').toLowerCase());
    }
    var iconText = iconNames.join(' ');
    if (/audio|ptt|voice/.test(iconText) || el.querySelector('audio')) return '[\u8bed\u97f3]';
    if (/video/.test(iconText) || el.querySelector('video')) return '[\u89c6\u9891]';
    if (/document|doc/.test(iconText)) return '[\u6587\u4ef6]';
    if (/image|media|sticker/.test(iconText) || el.querySelector('img')) return '[\u56fe\u7247]';

    // 文本节点的兜底：去掉单独成行的时间戳，保留消息正文。
    // 只有在前面所有结构化文本入口都没命中时才会走到这里。
    var rawLines = String(el.innerText || el.textContent || '').split(/\r?\n/);
    for (var r = 0; r < rawLines.length; r++) {
      var line = cleanVisibleText(rawLines[r]);
      if (!line || looksLikeTimestampOnly(line)) continue;
      if (/^(今天|昨天|前天|星期一|星期二|星期三|星期四|星期五|星期六|星期日|周[一二三四五六日天])$/.test(line)) continue;
      pushUniqueText(parts, line);
    }
    if (parts.length) return parts.join('\n').slice(0, CONTEXT_MAX_MESSAGE_CHARS);
    return '';
  }

  function classTokens(el) {
    if (!el || !el.className) return [];
    return String(el.className).split(/\s+/).filter(Boolean);
  }

  function directionFromNode(node) {
    if (!node || !node.getAttribute) return '';
    var dataId = String(node.getAttribute('data-id') || node.getAttribute('data-message-id') || '');
    if (WAProto) {
      var parsed = WAProto.parseMessageId(dataId, { allowGroups: true });
      if (parsed) return parsed.fromMe ? 'sales' : 'customer';
    }
    if (/^true_/i.test(dataId)) return 'sales';
    if (/^false_/i.test(dataId)) return 'customer';
    var testId = String(node.getAttribute('data-testid') || '').toLowerCase();
    if (testId === 'msg-out' || testId === 'msg-container-out' || /outbound/.test(testId)) return 'sales';
    if (testId === 'msg-in' || testId === 'msg-container-in' || /inbound/.test(testId)) return 'customer';
    var tokens = classTokens(node);
    if (tokens.indexOf('message-out') >= 0 || tokens.indexOf('msg-out') >= 0) return 'sales';
    if (tokens.indexOf('message-in') >= 0 || tokens.indexOf('msg-in') >= 0) return 'customer';
    return '';
  }

  function geometryMessageDirection(el) {
    var main = document.querySelector('#main');
    if (!main || !el || !el.getBoundingClientRect) return '';
    var mainRect = main.getBoundingClientRect();
    if (!mainRect || mainRect.width < 160) return '';

    var anchors = el.querySelectorAll('.selectable-text, [data-pre-plain-text]');
    var box = null;
    var longest = -1;
    for (var i = 0; i < anchors.length; i++) {
      var text = cleanVisibleText(anchors[i].innerText || anchors[i].textContent || '');
      if (!text || looksLikeTimestampOnly(text)) continue;
      var rect = anchors[i].getBoundingClientRect();
      if (rect.width < 8 || rect.height < 6) continue;
      if (text.length > longest) {
        longest = text.length;
        box = rect;
      }
    }
    if (!box) box = el.getBoundingClientRect();
    if (!box || box.width < 8) return '';
    var leftGap = Math.max(0, box.left - mainRect.left);
    var rightGap = Math.max(0, mainRect.right - box.right);
    if (leftGap + Math.max(18, mainRect.width * 0.04) < rightGap) return 'customer';
    if (rightGap + Math.max(18, mainRect.width * 0.04) < leftGap) return 'sales';
    return '';
  }

  function messageSender(el) {
    var node = el;
    while (node && node !== document.body && node.id !== 'main') {
      var direction = directionFromNode(node);
      if (direction) return direction;
      node = node.parentElement;
    }

    // 如果拿到的节点是消息行，方向标记有时在子节点里。
    if (el && el.querySelectorAll) {
      var markers = el.querySelectorAll('[data-id], [data-testid="msg-in"], [data-testid="msg-out"], .message-in, .message-out');
      for (var i = 0; i < markers.length; i++) {
        var childDirection = directionFromNode(markers[i]);
        if (childDirection) return childDirection;
      }
    }

    return geometryMessageDirection(el) || 'customer';
  }

  function extractMessageItem(el) {
    var text = extractMessageText(el);
    if (!text) return null;
    var pre = prePlainText(el);
    var timeMs = parseWhatsAppTimestamp(pre);
    var mediaType = WAProto ? WAProto.detectMediaType(el) : null;
    return {
      sender: messageSender(el),
      text: text,
      timeMs: timeMs,
      sentAt: timeMs ? new Date(timeMs).toISOString() : '',
      senderName: senderNameFromPre(pre),
      mediaType: mediaType || ''
    };
  }

  function messageKey(el, item) {
    var id = el.getAttribute('data-id') || el.getAttribute('data-message-id') || '';
    if (!id && el.querySelector) {
      var idNode = el.querySelector('[data-id^="true_"], [data-id^="false_"]');
      id = idNode ? (idNode.getAttribute('data-id') || '') : '';
    }
    if (!id && el.closest) {
      var idParent = el.closest('[data-id^="true_"], [data-id^="false_"]');
      id = idParent ? (idParent.getAttribute('data-id') || '') : '';
    }
    if (WAProto) {
      var parsed = WAProto.parseMessageId(id, { allowGroups: true });
      if (parsed) return 'id:' + parsed.canonicalKey;
    }
    if (id) return 'id:' + id;
    return [item.sender, item.sentAt, item.senderName, item.text].join('|').slice(0, 800);
  }

  var STRUCTURAL_MESSAGE_SELECTORS = [
    '[data-id^="true_"]',
    '[data-id^="false_"]',
    '[data-testid="msg-container"]',
    '.message-in',
    '.message-out',
    '[data-testid="msg-in"]',
    '[data-testid="msg-out"]'
  ];
  var STRUCTURAL_MESSAGE_SELECTOR = STRUCTURAL_MESSAGE_SELECTORS.join(', ');
  var MESSAGE_MARKER_SELECTORS = STRUCTURAL_MESSAGE_SELECTORS.concat(['[data-pre-plain-text]']);
  var MESSAGE_MARKER_SELECTOR = MESSAGE_MARKER_SELECTORS.join(', ');

  function sortInDomOrder(nodes) {
    return nodes.sort(function (a, b) {
      if (a === b) return 0;
      var pos = a.compareDocumentPosition(b);
      return (pos & Node.DOCUMENT_POSITION_FOLLOWING) ? -1 : 1;
    });
  }

  function canonicalMessageNode(el) {
    if (!el || !el.closest) return null;
    var direct = el.closest(STRUCTURAL_MESSAGE_SELECTOR);
    if (direct) return direct;
    var row = el.closest('[role="row"]');
    var main = document.querySelector('#main');
    if (row && main && main.contains(row)) return row;
    return el.hasAttribute('data-pre-plain-text') ? el : null;
  }

  function rowLooksLikeMessage(row) {
    if (!row || row.closest('header, footer')) return false;
    var raw = cleanMetaText(row.innerText || row.textContent || '');
    if (!raw) return false;
    if (/^(今天|昨天|前天|星期一|星期二|星期三|星期四|星期五|星期六|星期日|星期一|周[一二三四五六日天])$/.test(raw)) return false;
    if (row.querySelector('img, audio, video, [data-icon]')) return true;
    if (/\d{1,2}:\d{2}(?:\s*(?:[AaPp]\.?\s?[Mm]\.?|上午|下午|晚上|凌晨))?/.test(raw)) return true;
    return false;
  }

  function queryMessageNodes() {
    var root = document.querySelector('#main');
    if (!root) return [];
    var raw = [];
    try {
      raw = Array.prototype.slice.call(root.querySelectorAll(MESSAGE_MARKER_SELECTOR));
    } catch (error) {
      raw = [];
    }
    var nodes = [];
    var seen = new Set();
    for (var i = 0; i < raw.length; i++) {
      var node = canonicalMessageNode(raw[i]);
      if (!node || !root.contains(node) || seen.has(node)) continue;
      seen.add(node);
      nodes.push(node);
    }

    // 去掉包住另一个消息节点的外层包装，避免同一条消息被抓两次。
    nodes = nodes.filter(function (node) {
      for (var j = 0; j < nodes.length; j++) {
        if (nodes[j] !== node && node.contains(nodes[j])) return false;
      }
      return true;
    });

    if (!nodes.length) {
      // 最后兜底：新版界面若连 data-id / 消息类名都改了，消息通常仍在 role=row 里。
      // 只接收带可见消息文本或媒体图标、且不含系统/日期分隔样式的行。
      var rows = Array.prototype.slice.call(root.querySelectorAll('[role="row"]'));
      nodes = rows.filter(rowLooksLikeMessage);
    }
    return sortInDomOrder(nodes);
  }

  function findChatScroller() {
    var main = document.querySelector('#main');
    if (!main) return null;
    function scrollable(el) {
      if (!el || el.scrollHeight <= el.clientHeight + 12 || el.clientHeight < 120) return false;
      var style = window.getComputedStyle(el);
      return /(auto|scroll)/.test(style.overflowY || style.overflow || '');
    }
    var messageNodes = queryMessageNodes();
    if (scrollable(main) && messageNodes.length) return main;
    if (messageNodes.length) {
      var anchor = messageNodes[messageNodes.length - 1].parentElement;
      while (anchor && anchor !== document.body && anchor !== main) {
        if (scrollable(anchor)) return anchor;
        anchor = anchor.parentElement;
      }
    }
    var candidates = main.querySelectorAll('div');
    var fallback = null;
    for (var i = 0; i < candidates.length; i++) {
      if (!scrollable(candidates[i])) continue;
      if (!fallback) fallback = candidates[i];
      if (messageNodes.length && candidates[i].contains(messageNodes[messageNodes.length - 1])) return candidates[i];
    }
    return fallback;
  }

  function contextError(code, message) {
    var error = new Error(message);
    error.code = code;
    return error;
  }

  async function readCurrentConversationContext() {
    var fingerprint = currentChatIdentity();
    if (!fingerprint) {
      throw contextError('chat_not_open', '请先打开一个 WhatsApp 客户聊天');
    }
    var chatId = currentWhatsAppChatId();
    if (chatId) {
      var providerContext = await askBackground({
        type: 'whatsappContext',
        chat_id: chatId,
        limit: CONTEXT_MAX_MESSAGES
      });
      if (
        providerContext && providerContext.ok && providerContext.data &&
        Array.isArray(providerContext.data.messages) && providerContext.data.messages.length &&
        currentChatIdentity() === fingerprint
      ) {
        return {
          messages: providerContext.data.messages,
          fingerprint: fingerprint,
          source: providerContext.data.source || 'provider'
        };
      }
    }
    var scroller = findChatScroller();
    var savedBottomDistance = scroller
      ? Math.max(0, scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight)
      : 0;
    var entries = new Map();
    var maxScannedNodes = 0;

    function scanNow() {
      var nodes = queryMessageNodes();
      maxScannedNodes = Math.max(maxScannedNodes, nodes.length);
      for (var i = 0; i < nodes.length; i++) {
        var item = extractMessageItem(nodes[i]);
        if (!item) continue;
        var key = messageKey(nodes[i], item);
        var existing = entries.get(key);
        if (existing) {
          existing.lastDomIndex = i;
        } else {
          item.lastDomIndex = i;
          entries.set(key, item);
        }
      }
      return nodes.length;
    }

    function totalChars() {
      var total = 0;
      entries.forEach(function (entry) { total += entry.text.length; });
      return total;
    }

    function oldestKnownTime() {
      var oldest = null;
      entries.forEach(function (entry) {
        if (entry.timeMs && (oldest === null || entry.timeMs < oldest)) oldest = entry.timeMs;
      });
      return oldest;
    }

    try {
      scanNow();
      if (!entries.size && scroller) {
        await delay(220);
        scanNow();
      }

      var cutoff = Date.now() - CONTEXT_MAX_AGE_MS;
      var rounds = 0;
      while (scroller && rounds < CONTEXT_SCROLL_ROUNDS) {
        if (entries.size >= CONTEXT_MAX_MESSAGES || totalChars() >= CONTEXT_MAX_CHARS) break;
        var oldest = oldestKnownTime();
        if (oldest !== null && oldest < cutoff) break;
        var beforeTop = scroller.scrollTop;
        var beforeCount = entries.size;
        var step = Math.max(420, Math.floor((scroller.clientHeight || 600) * 0.85));
        scroller.scrollTop = Math.max(0, beforeTop - step);
        scroller.dispatchEvent(new Event('scroll', { bubbles: true }));
        rounds += 1;
        await delay(CONTEXT_SCROLL_DELAY_MS);
        if (currentChatIdentity() !== fingerprint) {
          throw contextError('chat_changed', '读取过程中切换了聊天，请重新生成');
        }
        scanNow();
        if (entries.size === beforeCount && scroller.scrollTop >= beforeTop - 1) break;
      }
    } finally {
      if (scroller && currentChatIdentity() === fingerprint) {
        var restoredTop = scroller.scrollHeight - scroller.clientHeight - savedBottomDistance;
        scroller.scrollTop = Math.max(0, restoredTop);
        scroller.dispatchEvent(new Event('scroll', { bubbles: true }));
      }
    }

    if (currentChatIdentity() !== fingerprint) {
      throw contextError('chat_changed', '读取过程中切换了聊天，请重新生成');
    }

    var customerNames = new Set();
    entries.forEach(function (entry) {
      if (entry.sender === 'customer' && entry.senderName) customerNames.add(entry.senderName);
    });
    if (customerNames.size > 1) {
      throw contextError('group_chat_unsupported', '目前只支持一对一聊天，请在客户单聊中使用');
    }

    var cutoffTime = Date.now() - CONTEXT_MAX_AGE_MS;
    var candidates = [];
    entries.forEach(function (entry) {
      if (entry.timeMs && entry.timeMs < cutoffTime) return;
      candidates.push(entry);
    });
    if (!candidates.length) {
      var emptyDetail = entries.size
        ? '（识别到 ' + entries.size + ' 条消息，但都早于 30 天）'
        : (maxScannedNodes
          ? '（识别到 ' + maxScannedNodes + ' 条消息，但没读到文字）'
          : '（页面未识别到消息）');
      throw contextError('context_empty', '当前对话最近没有可读取的消息' + emptyDetail);
    }

    var allHaveTime = candidates.every(function (entry) { return !!entry.timeMs; });
    candidates.sort(function (a, b) {
      if (allHaveTime) {
        return a.timeMs - b.timeMs || a.lastDomIndex - b.lastDomIndex;
      }
      return a.lastDomIndex - b.lastDomIndex;
    });

    var recent = candidates.slice(-CONTEXT_MAX_MESSAGES);
    var kept = [];
    var total = 0;
    for (var i = recent.length - 1; i >= 0; i--) {
      var entry = recent[i];
      var text = String(entry.text || '').slice(0, CONTEXT_MAX_MESSAGE_CHARS);
      var remaining = CONTEXT_MAX_CHARS - total;
      if (remaining <= 0) break;
      if (text.length > remaining) {
        if (kept.length) break;
        text = text.slice(0, remaining);
      }
      if (!text) continue;
      var payload = { sender: entry.sender, text: text };
      if (entry.sentAt) payload.sent_at = entry.sentAt;
      if (entry.mediaType) payload.media_type = entry.mediaType;
      kept.unshift(payload);
      total += text.length;
    }
    if (!kept.length) {
      throw contextError('context_empty', '当前对话最近没有可读取的消息（没有可用正文）');
    }
    return { messages: kept, fingerprint: fingerprint };
  }

  function showAuthOrError(res, fallbackMessage) {
    if (res && res.status === 401) {
      setSettingsVisible(true);
      toast('API Key 不对或没填，请先在设置里填写', true);
      return false;
    }
    toast((res && res.error) || fallbackMessage || '请求失败', true);
    return false;
  }

  function makeEl(tag, className, text) {
    var el = document.createElement(tag);
    if (className) el.className = className;
    if (text !== undefined && text !== null) el.textContent = text;
    return el;
  }

  function fitTextarea(el, minHeight, maxHeight) {
    if (!el) return;
    el.style.height = 'auto';
    var height = Math.max(minHeight || 28, el.scrollHeight || minHeight || 28);
    el.style.height = Math.min(maxHeight || 360, height) + 'px';
  }

  function messageText(msg) {
    var parts = [];
    if (msg.answer && msg.status !== 'ready') {
      parts.push(String(msg.answer).trim());
    }
    if (msg.questions && msg.questions.length) {
      parts.push(msg.questions.slice(0, 3).map(function (item) {
        return '• ' + String(item).trim();
      }).join('\n'));
    }
    if (msg.error) parts.push(String(msg.error));
    return parts.filter(Boolean).join('\n\n');
  }

  function reviewSummary(msg) {
    var review = msg.review || {};
    var bad = !!msg.needsHuman || review.passed === false;
    var result = bad ? '检查：需人工核对' : '检查：通过';
    if (Array.isArray(review.issues) && review.issues.length) {
      result += '（' + review.issues.slice(0, 3).map(function (issue) {
        return issue.code || issue.type || '问题';
      }).join('、') + '）';
    }
    if (Array.isArray(msg.warnings) && msg.warnings.length) {
      result += '（' + msg.warnings.slice(0, 3).join('、') + '）';
    }
    return { bad: bad, text: result };
  }

  function submitFeedbackForMessage(msg, verdict, details) {
    if (!msg.requestId) {
      return Promise.resolve({ ok: false, error: '这条结果不能反馈' });
    }
    var payload = {
      type: 'feedback',
      requestId: msg.requestId,
      verdict: verdict,
      reasons: (details && details.reasons) || [],
      comment: (details && details.comment) || '',
      corrected_text: (details && details.corrected) || ''
    };
    if (verdict === 'bad' && msg.kind === 'communicate' && msg.diagnostic) {
      payload.diagnostic = msg.diagnostic;
    }
    return askBackground(payload).then(function (res) {
      if (!res || !res.ok) {
        return { ok: false, error: (res && res.error) || '反馈提交失败' };
      }
      toast('已记录');
      return { ok: true };
    });
  }

  function buildFeedbackBox(msg, onSaved) {
    var box = makeEl('div', 'wt-feedback-box');
    box.hidden = true;
    var chips = makeEl('div', 'wt-chips');
    REASON_OPTIONS.forEach(function (reason) {
      var chip = makeEl('button', 'wt-chip', reason.label);
      chip.type = 'button';
      chip.dataset.reason = reason.value;
      chip.addEventListener('click', function () {
        chip.classList.toggle('active');
      });
      chips.appendChild(chip);
    });
    box.appendChild(chips);
    var corrected = makeEl('textarea');
    corrected.rows = 2;
    corrected.placeholder = '正确说法（可选）';
    box.appendChild(corrected);
    var comment = makeEl('input');
    comment.type = 'text';
    comment.placeholder = '补充说明（可选）';
    box.appendChild(comment);
    var actions = makeEl('div', 'wt-feedback-actions');
    var submit = makeEl('button', 'wt-mini-btn', '提交');
    submit.type = 'button';
    var cancel = makeEl('button', 'wt-mini-btn', '取消');
    cancel.type = 'button';
    actions.appendChild(submit);
    actions.appendChild(cancel);
    box.appendChild(actions);
    cancel.addEventListener('click', function () {
      box.hidden = true;
    });
    submit.addEventListener('click', function () {
      if (submit.disabled) return;
      var reasons = [];
      chips.querySelectorAll('.wt-chip.active').forEach(function (chip) {
        reasons.push(chip.dataset.reason);
      });
      submit.disabled = true;
      submitFeedbackForMessage(msg, 'bad', {
        reasons: reasons,
        comment: comment.value.trim(),
        corrected: corrected.value.trim()
      }).then(function (res) {
        submit.disabled = false;
        if (!res.ok) {
          toast(res.error || '反馈提交失败', true);
          return;
        }
        msg.feedbackVerdict = 'bad';
        box.hidden = true;
        if (onSaved) onSaved('bad');
      });
    });
    return {
      box: box,
      chips: chips,
      corrected: corrected,
      comment: comment,
      submit: submit
    };
  }

  function buildReplyBlock(msg) {
    var wrap = makeEl('div', 'wt-reply');
    var input = makeEl('textarea', 'wt-reply-input');
    input.rows = 1;
    input.value = msg.translation || '';
    input.setAttribute('aria-label', '结果');
    input.addEventListener('input', function () {
      msg.translation = input.value;
      fitTextarea(input, 42, 360);
    });
    wrap.appendChild(input);

    var actions = makeEl('div', 'wt-reply-actions');
    var insertBtn = makeEl('button', 'wt-mini-btn', '插入输入框');
    insertBtn.type = 'button';
    var copyBtn = makeEl('button', 'wt-mini-btn', '复制');
    copyBtn.type = 'button';
    var spacer = makeEl('span', 'wt-spacer');
    var goodBtn = makeEl('button', 'wt-mini-btn', '可以发');
    goodBtn.type = 'button';
    var badBtn = makeEl('button', 'wt-mini-btn', '有问题');
    badBtn.type = 'button';
    var status = makeEl('span', 'wt-status');
    actions.appendChild(insertBtn);
    actions.appendChild(copyBtn);
    actions.appendChild(spacer);
    actions.appendChild(goodBtn);
    actions.appendChild(badBtn);
    actions.appendChild(status);

    var feedback = buildFeedbackBox(msg, function (verdict) {
      applyFeedbackState(verdict);
    });

    function applyFeedbackState(verdict) {
      msg.feedbackVerdict = verdict || msg.feedbackVerdict;
      goodBtn.disabled = !!msg.feedbackVerdict;
      badBtn.disabled = !!msg.feedbackVerdict;
      status.textContent = msg.feedbackVerdict === 'good'
        ? '已记：可以发'
        : (msg.feedbackVerdict === 'bad' ? '已记：有问题' : '');
      if (msg.feedbackVerdict) feedback.box.hidden = true;
    }
    if (msg.feedbackVerdict) applyFeedbackState(msg.feedbackVerdict);

    insertBtn.addEventListener('click', function () {
      var text = input.value.trim();
      if (!text) return;
      msg.translation = text;
      if (insertIntoComposer(text)) {
        rememberPendingForMessage(msg, text);
        toast('已插入 WhatsApp 输入框');
      } else {
        copyText(text);
        rememberPendingForMessage(msg, text);
        toast('没找到 WhatsApp 输入框，已复制到剪贴板', true);
      }
    });
    copyBtn.addEventListener('click', function () {
      var text = input.value.trim();
      if (!text) return;
      msg.translation = text;
      copyText(text);
      rememberPendingForMessage(msg, text);
      toast('已复制');
    });
    goodBtn.addEventListener('click', function () {
      if (goodBtn.disabled) return;
      goodBtn.disabled = true;
      badBtn.disabled = true;
      submitFeedbackForMessage(msg, 'good', {}).then(function (res) {
        if (!res.ok) {
          goodBtn.disabled = false;
          badBtn.disabled = false;
          toast(res.error || '反馈提交失败', true);
          return;
        }
        applyFeedbackState('good');
      });
    });
    badBtn.addEventListener('click', function () {
      if (badBtn.disabled) return;
      feedback.box.hidden = !feedback.box.hidden;
    });

    wrap.appendChild(actions);
    wrap.appendChild(feedback.box);
    return wrap;
  }

  function renderMessage(msg) {
    var row = makeEl('div', 'wt-msg ' + msg.role);
    if (msg.role === 'user') {
      row.appendChild(makeEl('div', 'wt-user-bubble', msg.content || ''));
      return row;
    }
    var block = makeEl('div', 'wt-ai-block');
    if (msg.pending) {
      block.appendChild(makeEl('div', 'wt-ai-text wt-ai-pending', '…'));
      row.appendChild(block);
      return row;
    }
    var text = messageText(msg);
    if (text) {
      block.appendChild(makeEl('div', 'wt-ai-text' + (msg.error ? ' wt-ai-error' : ''), text));
    }
    if (msg.translation) {
      block.appendChild(buildReplyBlock(msg));
    }
    var review = reviewSummary(msg);
    if (review.bad) {
      block.appendChild(makeEl('div', 'wt-review-note', '需人工核对'));
    }
    row.appendChild(block);
    return row;
  }

  function renderThread(preserveScroll) {
    var log = $('wt-thread');
    var oldTop = log.scrollTop;
    var nearBottom = log.scrollHeight - oldTop - log.clientHeight < 80;
    log.textContent = '';
    var list = activeThread();
    $('wt-clear-btn').hidden = !list.length || !$('wt-settings').hidden;
    if (list.length > THREAD_DISPLAY_MAX_MESSAGES) {
      list = list.slice(-THREAD_DISPLAY_MAX_MESSAGES);
    }
    for (var i = 0; i < list.length; i++) {
      log.appendChild(renderMessage(list[i]));
    }
    shadow.querySelectorAll('.wt-reply-input').forEach(function (el) {
      fitTextarea(el, 42, 360);
    });
    if (!preserveScroll || nearBottom) {
      log.scrollTop = log.scrollHeight;
    } else {
      log.scrollTop = oldTop;
    }
  }

  function clearActiveThread() {
    if (translating) {
      toast('正在处理，稍等一下再清空', true);
      return;
    }
    if (currentMode === 'communicate') {
      communicationMessages = [];
    } else {
      faithfulMessages = [];
    }
    $('wt-input').value = '';
    resizeComposeInput();
    renderThread();
    toast('已清空');
  }

  function communicationMessageHistory(msg) {
    if (msg.role === 'user') return msg.content || '';
    if (msg.pending || msg.error) return '';
    var parts = [];
    if (msg.answer) parts.push(msg.answer);
    if (msg.canonicalZh) parts.push('中文定稿：' + msg.canonicalZh);
    if (msg.translation) parts.push(msg.translation);
    if (!msg.translation && msg.questions && msg.questions.length) {
      parts.push(msg.questions.join('\n'));
    }
    return parts.join('\n');
  }

  function communicationHistoryPayload() {
    var payload = [];
    var totalChars = 0;
    for (var i = communicationMessages.length - 1; i >= 0; i--) {
      if (payload.length >= THREAD_HISTORY_MAX_MESSAGES) break;
      var item = communicationMessages[i];
      var content = communicationMessageHistory(item);
      if (!content) continue;
      content = content.slice(0, THREAD_TURN_MAX_CHARS);
      if (!content) continue;
      if (totalChars + content.length > THREAD_HISTORY_MAX_CHARS) break;
      payload.unshift({ role: item.role, content: content });
      totalChars += content.length;
    }
    return payload;
  }

  function latestCommunicationResult() {
    for (var i = communicationMessages.length - 1; i >= 0; i--) {
      var item = communicationMessages[i];
      if (item.role !== 'assistant' || item.pending || item.error) continue;
      if (!item.translation || !item.canonicalZh) continue;
      return item;
    }
    return null;
  }

  async function doCommunicate() {
    if (translating) return;
    var text = $('wt-input').value.trim();
    if (!text) {
      toast('先输入内容', true);
      return;
    }
    if (text.length > COMMUNICATE_INPUT_MAX_CHARS) {
      toast('内容太长了，请压到 4000 字以内', true);
      return;
    }
    var target = commTargetEl.value || 'en';
    var history = communicationHistoryPayload();
    var previous = latestCommunicationResult();
    var previousCanonical = previous ? previous.canonicalZh : '';
    var previousTranslation = previous ? previous.translation : '';
    var startFingerprint = currentChatIdentity();
    var userMsg = {
      id: nextMessageId(),
      role: 'user',
      content: text
    };
    var pendingMsg = {
      id: nextMessageId(),
      role: 'assistant',
      kind: 'communicate',
      mode: 'communicate',
      pending: true,
      answer: '',
      questions: [],
      canonicalZh: '',
      translation: '',
      modelOutput: '',
      targetLanguage: target,
      requestId: '',
      sourceInput: text,
      previousCanonicalZh: previousCanonical,
      previousTranslation: previousTranslation,
      conversationContext: [],
      glossaryTerms: [],
      warnings: [],
      review: null,
      needsHuman: false,
      error: ''
    };
    communicationMessages.push(userMsg, pendingMsg);
    if (communicationMessages.length > THREAD_DISPLAY_MAX_MESSAGES) {
      communicationMessages = communicationMessages.slice(-THREAD_DISPLAY_MAX_MESSAGES);
    }
    $('wt-input').value = '';
    resizeComposeInput();
    setBusy(true);
    renderThread();
    var conversation = [];
    var contextNote = '';
    try {
      try {
        var snapshot = await readCurrentConversationContext();
        conversation = snapshot.messages || [];
        startFingerprint = snapshot.fingerprint || startFingerprint;
      } catch (error) {
        var code = error && error.code;
        if (code === 'group_chat_unsupported') {
          contextNote = '当前是群聊，只能读取单聊上下文。';
        } else if (code === 'chat_changed') {
          contextNote = '读取上下文时切换了聊天。';
        } else {
          contextNote = String((error && error.message) || '当前聊天上下文不可用').slice(0, 300);
        }
      }
      if (communicationMessages.indexOf(pendingMsg) < 0) return;
      if (startFingerprint && currentChatIdentity() && currentChatIdentity() !== startFingerprint) {
        pendingMsg.pending = false;
        pendingMsg.error = '已切换聊天，本次结果已丢弃';
        return;
      }
      var res = await askBackground({
        type: 'communicate',
        sales_input: text,
        target_language: target,
        conversation_context: conversation,
        history: history,
        context_note: contextNote,
        previous_canonical_zh: previousCanonical,
        previous_translation: previousTranslation
      });
      if (communicationMessages.indexOf(pendingMsg) < 0) return;
      pendingMsg.pending = false;
      if (!res || !res.ok) {
        pendingMsg.error = '请求失败：' + ((res && res.error) || '未知错误');
        showAuthOrError(res, '沟通翻译失败');
        return;
      }
      var data = res.data || {};
      var status = data.status || 'answer';
      pendingMsg.requestId = res.requestId || '';
      pendingMsg.status = status;
      pendingMsg.answer = String(data.answer || '').trim();
      pendingMsg.questions = Array.isArray(data.questions) ? data.questions : [];
      pendingMsg.canonicalZh = String(data.canonical_zh || '');
      pendingMsg.translation = String(data.translation || '');
      pendingMsg.modelOutput = pendingMsg.translation;
      pendingMsg.targetLanguage = data.target_language || target;
      pendingMsg.glossaryTerms = Array.isArray(data.glossary_terms) ? data.glossary_terms : [];
      pendingMsg.warnings = Array.isArray(data.warnings) ? data.warnings : [];
      pendingMsg.review = data.review || null;
      pendingMsg.needsHuman = !!data.needs_human;
      pendingMsg.diagnostic = {
        sales_input: text,
        canonical_zh: pendingMsg.canonicalZh,
        previous_canonical_zh: previousCanonical,
        previous_translation: previousTranslation,
        conversation_context: conversation
      };
      if (status === 'ready') {
        if (!pendingMsg.translation) {
          pendingMsg.error = '请求失败：返回结果不完整';
        }
      } else if (status === 'need_sales_input') {
        if (!pendingMsg.questions.length && !pendingMsg.answer) {
          pendingMsg.error = '请求失败：没有返回需要确认的问题';
        }
      } else if (status === 'answer') {
        if (!pendingMsg.answer) {
          pendingMsg.error = '请求失败：没有返回内容';
        }
      } else {
        pendingMsg.error = '请求失败：未知响应状态';
      }
    } catch (error) {
      pendingMsg.pending = false;
      pendingMsg.error = '请求失败：' + ((error && error.message) || '未知错误');
    } finally {
      setBusy(false);
      renderThread();
    }
  }

  async function doTranslate() {
    if (translating) return;
    var text = $('wt-input').value.trim();
    if (!text) {
      toast('先输入内容', true);
      return;
    }
    var selected = DIRECTION_OPTIONS.filter(function (opt) {
      return opt.value === dirEl.value;
    })[0] || DIRECTION_OPTIONS[0];
    var userMsg = {
      id: nextMessageId(),
      role: 'user',
      content: text
    };
    var pendingMsg = {
      id: nextMessageId(),
      role: 'assistant',
      kind: 'faithful',
      mode: 'faithful',
      pending: true,
      answer: '',
      questions: [],
      canonicalZh: '',
      translation: '',
      modelOutput: '',
      targetLanguage: selected.target,
      requestId: '',
      glossaryTerms: [],
      warnings: [],
      review: null,
      needsHuman: false,
      error: ''
    };
    faithfulMessages.push(userMsg, pendingMsg);
    if (faithfulMessages.length > THREAD_DISPLAY_MAX_MESSAGES) {
      faithfulMessages = faithfulMessages.slice(-THREAD_DISPLAY_MAX_MESSAGES);
    }
    $('wt-input').value = '';
    resizeComposeInput();
    setBusy(true);
    renderThread();
    try {
      var res = await askBackground({
        type: 'translate',
        text: text,
        source_language: selected.source,
        target_language: selected.target
      });
      if (faithfulMessages.indexOf(pendingMsg) < 0) return;
      pendingMsg.pending = false;
      if (!res || !res.ok) {
        pendingMsg.error = '请求失败：' + ((res && res.error) || '未知错误');
        showAuthOrError(res, '翻译失败');
        return;
      }
      var data = res.data || {};
      pendingMsg.requestId = res.requestId || '';
      pendingMsg.translation = String(data.translation || '');
      pendingMsg.modelOutput = pendingMsg.translation;
      pendingMsg.glossaryTerms = Array.isArray(data.glossary_terms) ? data.glossary_terms : [];
      pendingMsg.warnings = Array.isArray(data.warnings) ? data.warnings : [];
      pendingMsg.review = data.review || null;
      pendingMsg.needsHuman = !!data.needs_human;
      if (!pendingMsg.translation) {
        pendingMsg.error = '请求失败：返回结果不完整';
      }
    } catch (error) {
      pendingMsg.pending = false;
      pendingMsg.error = '请求失败：' + ((error && error.message) || '未知错误');
    } finally {
      setBusy(false);
      renderThread();
    }
  }

  function doPrimaryAction() {
    if (translating) return;
    if (currentMode === 'communicate') {
      doCommunicate();
    } else {
      doTranslate();
    }
  }

  $('wt-fab').addEventListener('click', openPanel);
  $('wt-close-btn').addEventListener('click', closePanel);
  $('wt-pin-btn').addEventListener('click', function () {
    setPanelPinned(!panelPinned);
    if (!panelPinned) resetPanelIdleTimer();
  });
  $('wt-settings-btn').addEventListener('click', function () {
    var showing = !$('wt-settings').hidden;
    setSettingsVisible(!showing);
    if (!showing) loadSettings();
  });
  $('wt-save-settings').addEventListener('click', function () {
    var apiKey = $('wt-key').value.trim();
    var baseUrl = $('wt-base').value.trim();
    askBackground({ type: 'saveSettings', apiKey: apiKey, baseUrl: baseUrl }).then(function (res) {
      if (!res || !res.ok) {
        toast((res && res.error) || '保存失败', true);
        return;
      }
      lastSettings = res.settings || { apiKey: apiKey, baseUrl: baseUrl };
      toast('已保存');
      setSettingsVisible(false);
    });
  });
  $('wt-mode-faithful').addEventListener('click', function () { setMode('faithful'); });
  $('wt-mode-communicate').addEventListener('click', function () { setMode('communicate'); });
  $('wt-clear-btn').addEventListener('click', clearActiveThread);
  $('wt-send-btn').addEventListener('click', doPrimaryAction);
  $('wt-input').addEventListener('input', resizeComposeInput);
  $('wt-input').addEventListener('keydown', function (event) {
    if (event.key !== 'Enter' || event.shiftKey) return;
    if (event.isComposing || event.keyCode === 229) return;
    event.preventDefault();
    doPrimaryAction();
  });

  ['pointermove', 'pointerdown', 'keydown', 'input', 'change', 'focusin', 'scroll'].forEach(function (type) {
    $('wt-panel').addEventListener(type, resetPanelIdleTimer, true);
  });

  document.addEventListener('pointerdown', function (event) {
    if ($('wt-panel').hidden || panelPinned || translating) return;
    if (event.composedPath && event.composedPath().indexOf(host) >= 0) return;
    closePanel();
  }, true);

  function normalizeText(text) {
    return String(text || '').replace(/\s+/g, ' ').trim().toLowerCase();
  }

  function similarity(a, b) {
    if (!a || !b) return 0;
    if (a === b) return 1;
    if (a.length < 4 || b.length < 4) return 0;
    var gramsA = {};
    var gramsB = {};
    var i;
    for (i = 0; i < a.length - 1; i++) {
      var ga = a.slice(i, i + 2);
      gramsA[ga] = (gramsA[ga] || 0) + 1;
    }
    for (i = 0; i < b.length - 1; i++) {
      var gb = b.slice(i, i + 2);
      gramsB[gb] = (gramsB[gb] || 0) + 1;
    }
    var total = 0;
    var overlap = 0;
    Object.keys(gramsA).forEach(function (key) {
      total += gramsA[key];
      overlap += Math.min(gramsA[key], gramsB[key] || 0);
    });
    Object.keys(gramsB).forEach(function (key) {
      total += gramsB[key];
    });
    return total ? (2 * overlap) / total : 0;
  }

  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).catch(function () { legacyCopy(text); });
    } else {
      legacyCopy(text);
    }
  }

  function legacyCopy(text) {
    var area = document.createElement('textarea');
    area.value = text;
    area.style.position = 'fixed';
    area.style.opacity = '0';
    document.body.appendChild(area);
    area.select();
    try { document.execCommand('copy'); } catch (e) { /* ignore */ }
    document.body.removeChild(area);
  }

  var pendingSent = [];

  function rememberPendingForMessage(msg, reference) {
    if (!msg || !msg.requestId) return;
    pendingSent = pendingSent.filter(function (item) {
      return item.requestId !== msg.requestId;
    });
    pendingSent.unshift({
      requestId: msg.requestId,
      modelOutput: normalizeText(msg.modelOutput),
      reference: normalizeText(reference),
      mode: msg.mode || 'faithful',
      chatFingerprint: currentChatIdentity(),
      createdAt: Date.now()
    });
    if (pendingSent.length > 10) pendingSent.pop();
  }

  function findComposer() {
    var selectors = [
      '[data-testid="conversation-compose-box-input"]',
      'footer div[contenteditable="true"]',
      '#main footer div[contenteditable="true"]',
      'div[contenteditable="true"][data-tab="10"]',
      'footer [contenteditable="true"][role="textbox"]'
    ];
    var i;
    for (i = 0; i < selectors.length; i++) {
      var nodes = document.querySelectorAll(selectors[i]);
      for (var j = 0; j < nodes.length; j++) {
        if (nodes[j].offsetParent !== null) return nodes[j];
      }
    }
    var footers = document.querySelectorAll('footer');
    for (i = 0; i < footers.length; i++) {
      var editable = footers[i].querySelector('[contenteditable="true"]');
      if (editable) return editable;
    }
    return null;
  }

  function placeCaretAtEnd(el) {
    try {
      var range = document.createRange();
      range.selectNodeContents(el);
      range.collapse(false);
      var selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
    } catch (e) { /* ignore */ }
  }

  function insertIntoComposer(text) {
    var composer = findComposer();
    if (!composer) return false;
    try {
      composer.focus();
      placeCaretAtEnd(composer);
      var ok = document.execCommand('insertText', false, text);
      if (!ok) {
        composer.textContent = text;
        composer.dispatchEvent(new InputEvent('input', {
          bubbles: true,
          inputType: 'insertText',
          data: text
        }));
      }
      return true;
    } catch (error) {
      return false;
    }
  }

  // ---------- 抓取实际发送的消息 ----------
  // 只做 best-effort：WhatsApp Web 的 DOM 随时可能改，抓不到不影响翻译和反馈。
  var seenOutgoing = new WeakSet();

  function queryOutgoing() {
    return queryMessageNodes().filter(function (node) {
      return messageSender(node) === 'sales';
    });
  }

  function extractOutgoingText(el) {
    try {
      var messageText = extractMessageText(el);
      if (messageText && !/^\[(?:\u8bed\u97f3|\u89c6\u9891|\u6587\u4ef6|\u56fe\u7247)\]$/.test(messageText)) return messageText;
      var copy = el.querySelector('[data-pre-plain-text]');
      if (copy) {
        var copyTextValue = String(copy.innerText || copy.textContent || '').trim();
        if (copyTextValue) return copyTextValue;
      }
      var text = String(el.innerText || '').trim();
      text = text.replace(/\n?\d{1,2}:\d{2}\s*(AM|PM)?.*$/i, '').trim();
      return text;
    } catch (error) {
      return '';
    }
  }

  function handleOutgoingNode(node) {
    var sent = extractOutgoingText(node);
    if (!sent) return false;
    var normalizedSent = normalizeText(sent);
    var now = Date.now();
    var activeChat = currentChatIdentity();
    for (var i = 0; i < pendingSent.length; i++) {
      var item = pendingSent[i];
      if (now - item.createdAt > 15 * 60 * 1000) continue;
      if (item.chatFingerprint !== activeChat) continue;
      var exact = normalizedSent === item.reference;
      if (!exact && similarity(normalizedSent, item.reference) < 0.75) continue;
      var edited = normalizedSent !== item.modelOutput;
      pendingSent.splice(i, 1);
      askBackground({
        type: 'sent',
        requestId: item.requestId,
        sent_text: sent,
        edited: edited
      }).then(function (res) {
        if (res && res.ok) {
          toast(edited ? '已记录实发文本（有改动）' : '已记录实发文本');
        }
      });
      return true;
    }
    return false;
  }

  function scanOutgoing(initial) {
    var nodes = queryOutgoing();
    var fresh = [];
    for (var i = 0; i < nodes.length; i++) {
      if (!seenOutgoing.has(nodes[i])) {
        seenOutgoing.add(nodes[i]);
        fresh.push(nodes[i]);
      }
    }
    if (initial || !fresh.length) return;
    // 一次冒出很多条，多半是切换会话时加载的历史消息，不当成刚发出的。
    if (fresh.length > 2) return;
    for (var i = 0; i < fresh.length; i++) {
      if (handleOutgoingNode(fresh[i])) break;
    }
  }

  var scanTimer = null;

  function scheduleScan() {
    if (scanTimer) return;
    scanTimer = setTimeout(function () {
      scanTimer = null;
      scanOutgoing(false);
    }, 400);
  }

  function startObserver() {
    scanOutgoing(true);
    var observer = new MutationObserver(function (mutations) {
      for (var i = 0; i < mutations.length; i++) {
        var mutation = mutations[i];
        if (!mutation.addedNodes || !mutation.addedNodes.length) continue;
        var target = mutation.target;
        var el = target && target.nodeType === 1 ? target : (target && target.parentElement);
        if (el && el.closest && el.closest('#main')) {
          scheduleScan();
          return;
        }
      }
    });
    observer.observe(document.body, { childList: true, subtree: true });
  }

  var lastKnownChatIdentity = currentChatIdentity();

  setInterval(function () {
    var fingerprint = currentChatIdentity();
    if (!fingerprint) return;
    if (!lastKnownChatIdentity) {
      lastKnownChatIdentity = fingerprint;
      return;
    }
    if (fingerprint === lastKnownChatIdentity) return;
    lastKnownChatIdentity = fingerprint;
    pendingSent = pendingSent.filter(function (item) {
      return item.chatFingerprint === fingerprint;
    });
    faithfulMessages = [];
    communicationMessages = [];
    $('wt-input').value = '';
    resizeComposeInput();
    renderThread();
    if (!$('wt-panel').hidden) {
      toast('已切换聊天，对话已清空');
    }
  }, 800);

  renderModeUI();
  renderThread();
  resizeComposeInput();

  // 页面刚加载时聊天区还没渲染，先记下现有消息，再等新的。
  setTimeout(startObserver, 1500);
})();

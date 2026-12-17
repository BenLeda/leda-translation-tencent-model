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
  var ASSISTANT_INPUT_MAX_CHARS = 4000;
  var ASSISTANT_HISTORY_MAX_MESSAGES = 8;
  var ASSISTANT_HISTORY_MAX_CHARS = 12000;
  var ASSISTANT_TURN_MAX_CHARS = 2000;
  var ASSISTANT_DISPLAY_MAX_MESSAGES = 20;
  var PANEL_IDLE_COLLAPSE_MS = 12000;

  function buildHtml() {
    return [
      '<style>',
      '.wt-fab{position:fixed;right:0;top:42%;transform:translateY(-50%);z-index:2147483000;width:36px;height:96px;border:0;border-radius:12px 0 0 12px;background:#1f6feb;color:#fff;font:700 13px/1.1 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;cursor:pointer;box-shadow:-3px 4px 14px rgba(16,24,40,.22);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:5px;padding:0;transition:width .15s ease,background .15s ease}',
      '.wt-fab:hover{width:40px}',
      '.wt-fab[data-mode="communicate"]{background:#079455}',
      '.wt-fab-arrow{font-size:16px;line-height:.7;opacity:.85}',
      '@keyframes wt-drawer-in{from{opacity:0;transform:translate(14px,-50%)}to{opacity:1;transform:translate(0,-50%)}}',
      '.wt-panel{position:fixed;right:8px;top:50%;transform:translateY(-50%);z-index:2147483001;width:min(306px,calc(100vw - 48px));max-height:min(68vh,560px);overflow:auto;overscroll-behavior:contain;scrollbar-width:thin;background:#fff;color:#101828;border:1px solid #e4e7ec;border-top:3px solid #1f6feb;border-radius:12px;box-shadow:0 10px 28px rgba(16,24,40,.18);font:13px/1.5 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;padding:9px 11px 11px;animation:wt-drawer-in .16s ease-out}',
      '.wt-panel[data-mode="communicate"]{border-top-color:#079455}',
      '.wt-panel *{box-sizing:border-box}',
      '.wt-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:5px}',
      '.wt-head strong{font-size:13.5px}',
      '.wt-head-actions{display:flex;gap:4px}',
      '.wt-icon{border:0;background:none;color:#667085;font-size:15px;line-height:1;cursor:pointer;padding:4px 6px;border-radius:8px}',
      '.wt-icon:hover{background:#f2f4f7;color:#101828}',
      '.wt-icon.active{background:#fff7e6;color:#b54708}',
      '.wt-label{display:block;font-size:11.5px;color:#667085;margin:6px 0 3px}',
      '.wt-input,.wt-textarea{width:100%;border:1px solid #d0d5dd;border-radius:8px;padding:7px 9px;font:inherit;color:inherit;background:#fff}',
      '.wt-textarea{resize:vertical;line-height:1.55}',
      '.wt-textarea:focus,.wt-input:focus{outline:2px solid #cfe0ff;outline-offset:0}',
      '.wt-small{font-size:12px}',
      '.wt-row{display:flex;align-items:center;gap:7px;margin-top:8px;flex-wrap:wrap}',
      '.wt-primary{border:0;border-radius:8px;padding:7px 12px;background:#1f6feb;color:#fff;font:600 13px/1.2 inherit;cursor:pointer}',
      '.wt-primary:hover{background:#175cd3}',
      '#wt-translate[data-mode="communicate"]{background:#079455}',
      '#wt-translate[data-mode="communicate"]:hover{background:#067647}',
      '#wt-translate[data-mode="communicate"][data-subtool="ask"]{background:#6938ef}',
      '#wt-translate[data-mode="communicate"][data-subtool="ask"]:hover{background:#5925dc}',
      '.wt-primary:disabled{opacity:.55;cursor:default}',
      '.wt-ghost{border:1px solid #d0d5dd;border-radius:8px;padding:7px 11px;background:#fff;color:#344054;font:inherit;cursor:pointer}',
      '.wt-ghost:hover{background:#f9fafb}',
      '.wt-good,.wt-bad{border:1px solid #d0d5dd;border-radius:8px;padding:6px 12px;background:#fff;font:inherit;cursor:pointer}',
      '.wt-good:hover{background:#ecfdf3;border-color:#abefc6}',
      '.wt-bad:hover{background:#fef3f2;border-color:#fecdca}',
      '.wt-good:disabled,.wt-bad:disabled{opacity:.5;cursor:default}',
      '.wt-status{font-size:12px;color:#667085}',
      '.wt-terms{display:flex;flex-wrap:wrap;gap:4px;margin-top:7px;font-size:11.5px;color:#344054}',
      '.wt-term{background:#f2f4f7;border-radius:999px;padding:2px 8px}',
      '.wt-terms-label{align-self:center;color:#667085}',
      '.wt-review{font-size:11.5px;margin-top:7px;border-radius:8px;padding:5px 8px}',
      '.wt-review-ok{background:#ecfdf3;color:#067647}',
      '.wt-review-bad{background:#fef3f2;color:#b42318}',
      '.wt-actions{display:flex;gap:7px;margin-top:8px}',
      '.wt-details{border-top:1px solid #eaecf0;margin-top:9px;padding-top:7px}',
      '.wt-details summary{cursor:pointer;font-size:12px;color:#475467;font-weight:600;list-style:none}',
      '.wt-details summary::-webkit-details-marker{display:none}',
      '.wt-details summary:before{content:"＋ ";color:#98a2b3}',
      '.wt-details[open] summary:before{content:"－ "}',
      '.wt-details[open] summary{margin-bottom:6px}',
      '.wt-feedback{margin-top:0;padding-top:0}',
      '.wt-chips{display:flex;flex-wrap:wrap;gap:5px;margin:7px 0}',
      '.wt-chip{border:1px solid #d0d5dd;background:#fff;border-radius:999px;padding:4px 10px;font-size:12px;cursor:pointer;color:#344054}',
      '.wt-chip.active{background:#fef3f2;border-color:#fda29b;color:#b42318}',
      '.wt-hint{font-size:11.5px;color:#667085;margin:6px 0}',
      '.wt-mode-tabs{display:grid;grid-template-columns:repeat(2,1fr);gap:4px;background:#f2f4f7;border-radius:10px;padding:3px;margin-bottom:6px}',
      '.wt-mode-tab{border:0;background:transparent;border-radius:7px;padding:6px 2px;font:600 12px/1.2 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;color:#475467;cursor:pointer}',
      '.wt-mode-tab:hover{color:#101828}',
      '#wt-mode-faithful.active{background:#1f6feb;color:#fff}',
      '#wt-mode-communicate.active{background:#079455;color:#fff}',
      '.wt-mode-hint{border-radius:8px;padding:5px 8px;margin-bottom:6px;font-size:11.5px;line-height:1.45}',
      '.wt-mode-hint[data-mode="faithful"]{background:#eff6ff;color:#1849a9}',
      '.wt-mode-hint[data-mode="communicate"]{background:#ecfdf3;color:#086a3d}',
      '.wt-mode-hint[data-mode="communicate"][data-subtool="ask"]{background:#f4f1ff;color:#4a24b8}',
      '.wt-subtabs{display:grid;grid-template-columns:1fr 1fr;gap:5px;margin:6px 0}',
      '.wt-subtab{border:1px solid #d0d5dd;background:#fff;border-radius:8px;padding:5px 6px;font:600 11.5px/1.25 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;color:#475467;cursor:pointer}',
      '.wt-subtab:hover{background:#f9fafb}',
      '#wt-comm-generate.active{background:#079455;border-color:#079455;color:#fff}',
      '#wt-comm-ask.active{background:#6938ef;border-color:#6938ef;color:#fff}',
      '.wt-assistant{border:1px solid #ddd6fe;background:#faf9ff;border-radius:10px;padding:7px;margin:6px 0}',
      '.wt-ai-badge{display:inline-block;border-radius:999px;background:#ede9fe;color:#4a24b8;padding:1px 6px;font-weight:600}',
      '.wt-chat-meta-row{display:flex;align-items:center;justify-content:space-between;gap:6px;margin:2px 0 5px;font-size:11px;color:#667085}',
      '.wt-chat-tools{display:flex;align-items:center;gap:6px;flex-shrink:0}',
      '.wt-chat-clear{border:0;background:none;padding:0;color:#175cd3;cursor:pointer;font:inherit}',
      '.wt-chat-clear:hover{text-decoration:underline}',
      '.wt-chat-log{min-height:48px;max-height:170px;overflow:auto;overscroll-behavior:contain;scrollbar-width:thin;background:#fff;border:1px solid #e4e7ec;border-radius:8px;padding:6px;display:flex;flex-direction:column;gap:5px}',
      '.wt-chat-empty{font-size:11.5px;color:#98a2b3;text-align:center;padding:12px 4px}',
      '.wt-chat-msg{max-width:95%;padding:6px 8px;border-radius:10px;font-size:12.5px;line-height:1.48;word-break:break-word}',
      '.wt-chat-user{align-self:flex-end;background:#eaf2ff;color:#123b7a;border-bottom-right-radius:3px;white-space:pre-wrap}',
      '.wt-chat-ai{align-self:flex-start;background:#fff;color:#344054;border:1px solid #e4e7ec;border-bottom-left-radius:3px}',
      '.wt-chat-meta{font-size:10.5px;color:#98a2b3;margin-bottom:2px;display:flex;justify-content:space-between;align-items:center;gap:8px}',
      '.wt-chat-text{white-space:pre-wrap}',
      '.wt-chat-copy{border:0;background:none;color:#175cd3;cursor:pointer;padding:0;font:inherit}',
      '.wt-canonical{white-space:pre-wrap;word-break:break-word;background:#f9fafb;border:1px solid #e4e7ec;border-radius:8px;padding:7px 9px;color:#344054;font-size:12.5px;line-height:1.5}',
      '.wt-questions{background:#fffaeb;border:1px solid #fec84b;border-radius:8px;padding:7px 9px;color:#93370d;font-size:12.5px;line-height:1.5;margin-top:8px;white-space:pre-wrap}',
      '.wt-revise{border-top:1px solid #eaecf0;margin-top:10px;padding-top:8px}',
      '.wt-toast{position:sticky;bottom:0;margin-top:8px;background:#101828;color:#fff;border-radius:8px;padding:7px 9px;font-size:12px;text-align:center}',
      '.wt-toast-error{background:#b42318}',
      '[hidden]{display:none !important}',
      '</style>',
      '<button class="wt-fab" id="wt-fab" data-mode="faithful" title="展开假发客服翻译（默认收在右侧，不挡聊天）" aria-label="展开假发客服翻译" aria-expanded="false"><span>译</span><span class="wt-fab-arrow">‹</span></button>',
      '<section class="wt-panel" id="wt-panel" hidden>',
      '  <header class="wt-head">',
      '    <strong>假发客服翻译</strong>',
      '    <span class="wt-head-actions">',
      '      <button class="wt-icon" id="wt-pin-btn" type="button" title="固定展开，不自动收边" aria-pressed="false">📌</button>',
      '      <button class="wt-icon" id="wt-settings-btn" type="button" title="设置">⚙</button>',
      '      <button class="wt-icon" id="wt-close-btn" type="button" title="收起到右侧">›</button>',
      '    </span>',
      '  </header>',
      '  <div id="wt-settings" hidden>',
      '    <label class="wt-label" for="wt-key">API Key</label>',
      '    <input class="wt-input" id="wt-key" type="password" autocomplete="off" placeholder="向管理员要你的 Key">',
      '    <label class="wt-label" for="wt-base">服务器地址</label>',
      '    <input class="wt-input" id="wt-base" type="text" autocomplete="off" placeholder="https://104.223.73.3.sslip.io">',
      '    <p class="wt-hint">Key 只存在这台浏览器里。改服务器域名时，需要同步更新扩展 manifest 的 host_permissions。</p>',
      '    <button class="wt-primary" id="wt-save-settings">保存</button>',
      '  </div>',
      '  <div id="wt-main">',
      '    <div class="wt-mode-tabs" id="wt-mode-tabs">',
      '      <button type="button" class="wt-mode-tab active" id="wt-mode-faithful" data-mode="faithful">忠实翻译</button>',
      '      <button type="button" class="wt-mode-tab" id="wt-mode-communicate" data-mode="communicate">沟通翻译</button>',
      '    </div>',
      '    <div class="wt-mode-hint" id="wt-mode-hint" data-mode="faithful"></div>',
      '    <div class="wt-subtabs" id="wt-comm-subtabs" hidden>',
      '      <button type="button" class="wt-subtab active" id="wt-comm-generate" data-subtool="generate">生成回复</button>',
      '      <button type="button" class="wt-subtab" id="wt-comm-ask" data-subtool="ask">问 AI</button>',
      '    </div>',
      '    <div class="wt-assistant" id="wt-assistant-wrap" hidden>',
      '      <div class="wt-chat-meta-row">',
      '        <span><span class="wt-ai-badge">AI 回答记录</span></span>',
      '        <span class="wt-chat-tools">',
      '          <span class="wt-status" id="wt-chat-status"></span>',
      '          <button type="button" class="wt-chat-clear" id="wt-chat-clear">清空</button>',
      '        </span>',
      '      </div>',
      '      <div class="wt-chat-log" id="wt-chat-log"></div>',
      '    </div>',
      '    <label class="wt-label" id="wt-dir-label" for="wt-direction">方向</label>',
      '    <select class="wt-input" id="wt-direction"></select>',
      '    <label class="wt-label" id="wt-comm-target-label" for="wt-comm-target" hidden>目标语言</label>',
      '    <select class="wt-input" id="wt-comm-target" hidden></select>',
      '    <label class="wt-label" id="wt-input-label" for="wt-input">输入内容</label>',
      '    <textarea class="wt-textarea" id="wt-input" rows="3" placeholder="输入要发送的中文…"></textarea>',
      '    <div class="wt-row">',
      '      <button class="wt-primary" id="wt-translate">翻译</button>',
      '      <span class="wt-status" id="wt-status"></span>',
      '    </div>',
      '    <div class="wt-questions" id="wt-questions" hidden></div>',
      '    <div id="wt-output-wrap" hidden>',
      '      <div id="wt-canonical-wrap" hidden>',
      '        <label class="wt-label" for="wt-canonical">中文定稿</label>',
      '        <div class="wt-canonical" id="wt-canonical"></div>',
      '      </div>',
      '      <label class="wt-label" for="wt-output" id="wt-output-label">译文（可以直接改）</label>',
      '      <textarea class="wt-textarea" id="wt-output" rows="4"></textarea>',
      '      <div class="wt-terms" id="wt-terms"></div>',
      '      <div class="wt-review" id="wt-review"></div>',
      '      <div class="wt-actions">',
      '        <button class="wt-primary" id="wt-insert">插入输入框</button>',
      '        <button class="wt-ghost" id="wt-copy">复制</button>',
      '      </div>',
      '      <details class="wt-details" id="wt-revise-wrap" hidden>',
      '        <summary>继续修改</summary>',
      '        <textarea class="wt-textarea wt-small" id="wt-revise-input" rows="2" placeholder="例如：删掉第二句、别承诺周四、语气缓和一点"></textarea>',
      '        <div class="wt-row">',
      '          <button class="wt-primary" id="wt-revise">按这个改</button>',
      '        </div>',
      '      </details>',
      '      <details class="wt-details" id="wt-feedback-wrap" hidden>',
      '        <summary>反馈这篇译文</summary>',
      '        <div class="wt-feedback">',
      '        <div class="wt-row">',
      '          <button class="wt-good" id="wt-good">👍 可以发</button>',
      '          <button class="wt-bad" id="wt-bad">👎 有问题</button>',
      '          <span class="wt-status" id="wt-feedback-status"></span>',
      '        </div>',
      '        <div id="wt-bad-box" hidden>',
      '          <div class="wt-chips" id="wt-reasons"></div>',
      '          <textarea class="wt-textarea wt-small" id="wt-corrected" rows="2" placeholder="正确说法（可选）"></textarea>',
      '          <input class="wt-input wt-small" id="wt-comment" type="text" placeholder="补充说明（可选）">',
      '          <button class="wt-primary" id="wt-submit-feedback" style="margin-top:8px">提交反馈</button>',
      '        </div>',
      '        </div>',
      '      </details>',
      '    </div>',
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

  REASON_OPTIONS.forEach(function (reason) {
    var chip = document.createElement('button');
    chip.type = 'button';
    chip.className = 'wt-chip';
    chip.dataset.reason = reason.value;
    chip.textContent = reason.label;
    chip.addEventListener('click', function () {
      chip.classList.toggle('active');
    });
    $('wt-reasons').appendChild(chip);
  });

  var current = null;
  var currentMode = 'faithful';
  var communicateSubtool = 'generate';
  var communicationState = null;
  var assistantMessages = [];
  var lastSettings = { apiKey: '', baseUrl: '' };
  var toastTimer = null;
  var translating = false;
  var panelIdleTimer = null;
  var panelPinned = false;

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
    el.textContent = text;
    el.className = 'wt-toast' + (isError ? ' wt-toast-error' : '');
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

  function clearQuestions() {
    var box = $('wt-questions');
    box.textContent = '';
    box.hidden = true;
  }

  function showQuestions(questions) {
    var list = (questions || []).map(function (item) {
      return String(item || '').trim();
    }).filter(Boolean).slice(0, 3);
    var box = $('wt-questions');
    box.textContent = '';
    if (!list.length) {
      box.hidden = true;
      return;
    }
    var title = document.createElement('div');
    title.style.fontWeight = '600';
    title.textContent = '需要你补充：';
    box.appendChild(title);
    list.forEach(function (question) {
      var line = document.createElement('div');
      line.textContent = '• ' + question;
      box.appendChild(line);
    });
    box.hidden = false;
  }

  function clearGeneratedResult() {
    current = null;
    communicationState = null;
    $('wt-output-wrap').hidden = true;
    $('wt-output').value = '';
    $('wt-canonical').textContent = '';
    $('wt-canonical-wrap').hidden = true;
    $('wt-revise-wrap').hidden = true;
    $('wt-revise-wrap').open = false;
    $('wt-revise-input').value = '';
    $('wt-feedback-wrap').hidden = true;
    $('wt-feedback-wrap').open = false;
    $('wt-terms').textContent = '';
    $('wt-review').textContent = '';
    $('wt-review').className = 'wt-review';
    clearQuestions();
    resetFeedbackUI();
  }

  function setBusy(busy, statusText) {
    translating = busy;
    $('wt-translate').disabled = busy;
    $('wt-revise').disabled = busy;
    $('wt-input').disabled = busy;
    $('wt-chat-clear').disabled = busy;
    $('wt-status').textContent = busy ? (statusText || '') : '';
    if (busy) stopPanelIdleTimer();
    else resetPanelIdleTimer();
  }

  function renderModeUI() {
    var faithful = currentMode === 'faithful';
    var communicate = currentMode === 'communicate';
    var asking = communicate && communicateSubtool === 'ask';
    var generating = communicate && communicateSubtool === 'generate';
    var hint = asking
      ? '问 AI：只分析聊天、回答问题或给建议，不设目标语言，也不生成客户回复。'
      : (communicate
        ? '沟通翻译：结合当前聊天生成回复；也可切到“问 AI”先讨论。'
        : '忠实翻译：只翻译原文，不补上下文、不改写话术。');
    $('wt-mode-faithful').classList.toggle('active', faithful);
    $('wt-mode-communicate').classList.toggle('active', communicate);
    $('wt-fab').dataset.mode = currentMode;
    $('wt-panel').dataset.mode = currentMode;
    $('wt-mode-hint').dataset.mode = currentMode;
    $('wt-mode-hint').dataset.subtool = asking ? 'ask' : '';
    $('wt-mode-hint').textContent = hint;
    $('wt-comm-subtabs').hidden = !communicate;
    $('wt-comm-generate').classList.toggle('active', generating);
    $('wt-comm-ask').classList.toggle('active', asking);
    $('wt-assistant-wrap').hidden = !asking;
    $('wt-dir-label').hidden = !faithful;
    $('wt-direction').hidden = !faithful;
    $('wt-comm-target-label').hidden = !generating;
    $('wt-comm-target').hidden = !generating;
    $('wt-input-label').textContent = asking
      ? '你的问题'
      : (communicate ? '销售要点 / 修改要求' : '要发送的中文');
    $('wt-input').placeholder = asking
      ? '例如：结合聊天记录，下一步怎么回复？'
      : (communicate
        ? '输入这次想跟客户说的要点，或修改要求…'
        : '输入要发送的中文…');
    $('wt-translate').textContent = asking
      ? '发送问题'
      : (communicate ? '生成沟通译文' : '翻译');
    $('wt-translate').dataset.mode = currentMode;
    $('wt-translate').dataset.subtool = asking ? 'ask' : '';
    $('wt-output-label').textContent = communicate
      ? '外语结果（可以直接改）'
      : '译文（可以直接改）';
    if (asking) $('wt-output-wrap').hidden = true;
    else if (current) $('wt-output-wrap').hidden = false;
  }

  function setMode(mode) {
    if (mode !== 'faithful' && mode !== 'communicate') return;
    if (translating) {
      toast('正在生成，稍等一下再切换', true);
      return;
    }
    if (currentMode === mode) return;
    currentMode = mode;
    if (mode === 'communicate') communicateSubtool = 'generate';
    clearGeneratedResult();
    $('wt-input').value = '';
    $('wt-questions').hidden = true;
    renderModeUI();
    resetPanelIdleTimer();
  }


  function setCommunicateSubtool(subtool) {
    if (subtool !== 'generate' && subtool !== 'ask') return;
    if (currentMode !== 'communicate' || communicateSubtool === subtool) return;
    if (translating) {
      toast('正在处理，稍等一下再切换', true);
      return;
    }
    communicateSubtool = subtool;
    $('wt-input').value = '';
    clearQuestions();
    renderModeUI();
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
      return;
    }
    toast((res && res.error) || fallbackMessage, true);
  }

  function renderCommunicationResult(res, requestMeta) {
    var data = res.data || {};
    if (data.status === 'need_sales_input') {
      showQuestions(data.questions);
      return false;
    }
    if (data.status !== 'ready' || !data.canonical_zh || !data.translation) {
      toast('沟通整理结果不完整，请再试一次', true);
      return false;
    }
    var target = data.target_language || requestMeta.target;
    var state = {
      requestId: res.requestId || '',
      targetLanguage: target,
      salesInput: requestMeta.salesInput,
      canonicalZh: data.canonical_zh,
      translation: data.translation,
      previousCanonicalZh: requestMeta.previousCanonicalZh || '',
      previousTranslation: requestMeta.previousTranslation || '',
      contextMessages: requestMeta.contextMessages || []
    };
    communicationState = state;
    current = {
      requestId: state.requestId,
      modelOutput: state.translation,
      direction: { value: 'zh-' + target, source: 'zh-CN', target: target },
      mode: 'communicate',
      diagnostic: {
        sales_input: state.salesInput,
        canonical_zh: state.canonicalZh,
        previous_canonical_zh: state.previousCanonicalZh,
        previous_translation: state.previousTranslation,
        conversation_context: state.contextMessages
      }
    };
    clearQuestions();
    $('wt-canonical').textContent = data.canonical_zh;
    $('wt-canonical-wrap').hidden = false;
    $('wt-output').value = data.translation;
    $('wt-output-wrap').hidden = false;
    $('wt-revise-wrap').hidden = false;
    $('wt-revise-wrap').open = false;
    $('wt-feedback-wrap').hidden = false;
    $('wt-feedback-wrap').open = false;
    $('wt-revise-input').value = '';
    renderTerms(data.glossary_terms);
    renderReview(data);
    resetFeedbackUI();
    return true;
  }

  async function sendCommunicationRequest(payload, requestMeta) {
    setBusy(true, '正在生成…');
    try {
      var res = await askBackground({
        type: 'communicate',
        sales_input: payload.sales_input,
        target_language: payload.target_language,
        conversation_context: payload.conversation_context,
        previous_canonical_zh: payload.previous_canonical_zh || '',
        previous_translation: payload.previous_translation || ''
      });
      if (!res || !res.ok) {
        showAuthOrError(res, '沟通翻译失败');
        return;
      }
      if (requestMeta.chatFingerprint && currentChatIdentity() !== requestMeta.chatFingerprint) {
        toast('生成过程中切换了聊天，结果已丢弃', true);
        return;
      }
      renderCommunicationResult(res, requestMeta);
    } finally {
      setBusy(false, '');
    }
  }

  async function doCommunicate() {
    if (translating) return;
    var notes = $('wt-input').value.trim();
    if (!notes) {
      toast('先输入想跟客户说的要点', true);
      return;
    }
    if (notes.length > COMMUNICATE_INPUT_MAX_CHARS) {
      toast('要点太长了，请压到 4000 字以内', true);
      return;
    }
    var target = commTargetEl.value || 'en';
    clearGeneratedResult();
    setBusy(true, '正在读取当前对话…');
    try {
      var snapshot = await readCurrentConversationContext();
      if (currentMode !== 'communicate') return;
      await sendCommunicationRequest({
        sales_input: notes,
        target_language: target,
        conversation_context: snapshot.messages,
        previous_canonical_zh: '',
        previous_translation: ''
      }, {
        target: target,
        salesInput: notes,
        previousCanonicalZh: '',
        previousTranslation: '',
        contextMessages: snapshot.messages,
        chatFingerprint: snapshot.fingerprint
      });
    } catch (error) {
      toast((error && error.message) || '读取当前对话失败', true);
    } finally {
      if (translating) setBusy(false, '');
    }
  }

  async function doRevise() {
    if (translating) return;
    if (!communicationState || !communicationState.requestId) {
      toast('先完成一条沟通翻译', true);
      return;
    }
    var instruction = $('wt-revise-input').value.trim();
    if (!instruction) {
      toast('先写要怎么改', true);
      return;
    }
    if (instruction.length > COMMUNICATE_INPUT_MAX_CHARS) {
      toast('修改要求太长了，请压到 4000 字以内', true);
      return;
    }
    var previous = communicationState;
    setBusy(true, '正在读取当前对话…');
    try {
      var snapshot = await readCurrentConversationContext();
      if (currentMode !== 'communicate') return;
      await sendCommunicationRequest({
        sales_input: instruction,
        target_language: previous.targetLanguage,
        conversation_context: snapshot.messages,
        previous_canonical_zh: previous.canonicalZh,
        previous_translation: previous.translation
      }, {
        target: previous.targetLanguage,
        salesInput: instruction,
        previousCanonicalZh: previous.canonicalZh,
        previousTranslation: previous.translation,
        contextMessages: snapshot.messages,
        chatFingerprint: snapshot.fingerprint
      });
    } catch (error) {
      toast((error && error.message) || '读取当前对话失败', true);
    } finally {
      if (translating) setBusy(false, '');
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

  ['pointermove', 'pointerdown', 'keydown', 'input', 'change', 'focusin', 'scroll'].forEach(function (type) {
    $('wt-panel').addEventListener(type, resetPanelIdleTimer, true);
  });

  document.addEventListener('pointerdown', function (event) {
    if ($('wt-panel').hidden) return;
    if (event.composedPath && event.composedPath().indexOf(host) >= 0) return;
    closePanel();
  }, true);

  function resetFeedbackUI() {
    $('wt-bad-box').hidden = true;
    $('wt-feedback-status').textContent = '';
    shadow.querySelectorAll('.wt-chip.active').forEach(function (el) {
      el.classList.remove('active');
    });
    $('wt-corrected').value = '';
    $('wt-comment').value = '';
    $('wt-good').disabled = false;
    $('wt-bad').disabled = false;
  }

  function renderTerms(terms) {
    var box = $('wt-terms');
    box.textContent = '';
    if (!terms || !terms.length) return;
    var label = document.createElement('span');
    label.className = 'wt-terms-label';
    label.textContent = '术语：';
    box.appendChild(label);
    terms.slice(0, 12).forEach(function (term) {
      var chip = document.createElement('span');
      chip.className = 'wt-term';
      chip.textContent = (term.source || '') + ' → ' + (term.translation || '');
      box.appendChild(chip);
    });
  }

  function renderReview(data) {
    var box = $('wt-review');
    var review = data.review || {};
    var bad = !!data.needs_human || review.passed === false;
    var text = bad ? 'review 未通过，建议人工核对' : 'review 通过';
    if (Array.isArray(review.issues) && review.issues.length) {
      text += '：' + review.issues.slice(0, 3).map(function (issue) {
        return issue.code || issue.type || '问题';
      }).join('、');
    }
    if (Array.isArray(data.warnings) && data.warnings.length) {
      text += '（' + data.warnings.slice(0, 3).join('、') + '）';
    }
    box.textContent = text;
    box.className = 'wt-review ' + (bad ? 'wt-review-bad' : 'wt-review-ok');
  }

  function doTranslate() {
    if (translating) return;
    var text = $('wt-input').value.trim();
    if (!text) {
      toast('先输入内容', true);
      return;
    }
    var selected = DIRECTION_OPTIONS.filter(function (opt) { return opt.value === dirEl.value; })[0] || DIRECTION_OPTIONS[0];
    setBusy(true, '翻译中…');
    $('wt-feedback-status').textContent = '';
    askBackground({
      type: 'translate',
      text: text,
      source_language: selected.source,
      target_language: selected.target
    }).then(function (res) {
      setBusy(false, '');
      if (!res || !res.ok) {
        showAuthOrError(res, '翻译失败');
        return;
      }
      var data = res.data || {};
      clearQuestions();
      $('wt-canonical').textContent = '';
      $('wt-canonical-wrap').hidden = true;
      $('wt-revise-wrap').hidden = true;
      $('wt-revise-wrap').open = false;
      $('wt-feedback-wrap').hidden = false;
      $('wt-feedback-wrap').open = false;
      $('wt-revise-input').value = '';
      current = {
        requestId: res.requestId || '',
        modelOutput: data.translation || '',
        direction: selected,
        mode: 'faithful',
        diagnostic: null
      };
      communicationState = null;
      $('wt-output').value = current.modelOutput;
      $('wt-output-wrap').hidden = false;
      renderTerms(data.glossary_terms);
      renderReview(data);
      resetFeedbackUI();
    });
  }

  function assistantHistoryPayload() {
    var payload = [];
    var totalChars = 0;
    for (var i = assistantMessages.length - 1; i >= 0; i--) {
      if (payload.length >= ASSISTANT_HISTORY_MAX_MESSAGES) break;
      var item = assistantMessages[i];
      var content = String(item.content || '').slice(0, ASSISTANT_TURN_MAX_CHARS);
      if (!content) continue;
      if (totalChars + content.length > ASSISTANT_HISTORY_MAX_CHARS) break;
      payload.unshift({ role: item.role, content: content });
      totalChars += content.length;
    }
    return payload;
  }

  function renderAssistantChat() {
    var log = $('wt-chat-log');
    log.textContent = '';
    if (!assistantMessages.length) {
      var empty = document.createElement('div');
      empty.className = 'wt-chat-empty';
      empty.textContent = '还没有对话。问一个问题，回答会显示在这里。';
      log.appendChild(empty);
      return;
    }
    assistantMessages.forEach(function (item) {
      var bubble = document.createElement('div');
      bubble.className = 'wt-chat-msg ' +
        (item.role === 'user' ? 'wt-chat-user' : 'wt-chat-ai');
      var meta = document.createElement('div');
      meta.className = 'wt-chat-meta';
      var label = document.createElement('span');
      if (item.role === 'user') {
        label.textContent = '你';
      } else {
        label.textContent = item.contextCount
          ? 'AI · 当前聊天 ' + item.contextCount + ' 条'
          : 'AI · 未读取当前聊天';
      }
      meta.appendChild(label);
      if (item.role === 'assistant') {
        var copy = document.createElement('button');
        copy.type = 'button';
        copy.className = 'wt-chat-copy';
        copy.textContent = '复制';
        copy.addEventListener('click', function () {
          copyText(item.content);
          toast('已复制');
        });
        meta.appendChild(copy);
      }
      bubble.appendChild(meta);
      var body = document.createElement('div');
      body.textContent = item.content;
      bubble.appendChild(body);
      log.appendChild(bubble);
    });
    log.scrollTop = log.scrollHeight;
  }

  function clearAssistantChat() {
    assistantMessages = [];
    $('wt-chat-status').textContent = '';
    renderAssistantChat();
  }

  async function doAssistant() {
    if (translating) return;
    if (currentMode !== 'communicate' || communicateSubtool !== 'ask') return;
    var message = $('wt-input').value.trim();
    if (!message) {
      toast('先输入想问 AI 的话', true);
      return;
    }
    if (message.length > ASSISTANT_INPUT_MAX_CHARS) {
      toast('问题太长了，请压到 4000 字以内', true);
      return;
    }
    var history = assistantHistoryPayload();
    var fingerprint = currentChatIdentity();
    var conversation = [];
    var contextNote = '';
    setBusy(true, '正在读取当前聊天…');
    try {
      try {
        var snapshot = await readCurrentConversationContext();
        conversation = snapshot.messages || [];
        fingerprint = snapshot.fingerprint || fingerprint;
      } catch (error) {
        contextNote = String((error && error.message) || '当前对话无法读取').slice(0, 300);
      }
      if (currentMode !== 'communicate' || communicateSubtool !== 'ask') return;
      setBusy(true, 'AI 正在思考…');
      var res = await askBackground({
        type: 'assistant',
        message: message,
        conversation_context: conversation,
        history: history,
        context_note: contextNote
      });
      if (!res || !res.ok) {
        showAuthOrError(res, '问 AI 失败');
        return;
      }
      if (fingerprint && currentChatIdentity() !== fingerprint) {
        toast('对话过程中切换了聊天，回答已丢弃', true);
        return;
      }
      var reply = res.data && res.data.reply ? String(res.data.reply).trim() : '';
      if (!reply) {
        toast('AI 没有返回内容', true);
        return;
      }
      assistantMessages.push({ role: 'user', content: message });
      assistantMessages.push({
        role: 'assistant',
        content: reply,
        contextCount: conversation.length
      });
      if (assistantMessages.length > ASSISTANT_DISPLAY_MAX_MESSAGES) {
        assistantMessages = assistantMessages.slice(-ASSISTANT_DISPLAY_MAX_MESSAGES);
      }
      $('wt-input').value = '';
      renderAssistantChat();
      $('wt-chat-status').textContent = conversation.length
        ? '已读取当前聊天 ' + conversation.length + ' 条'
        : '未读取到当前聊天';
    } catch (error) {
      toast((error && error.message) || '问 AI 失败', true);
    } finally {
      if (translating) setBusy(false, '');
    }
  }

  function doPrimaryAction() {
    if (currentMode === 'communicate' && communicateSubtool === 'ask') {
      doAssistant();
    } else if (currentMode === 'communicate') {
      doCommunicate();
    } else {
      doTranslate();
    }
  }

  $('wt-mode-faithful').addEventListener('click', function () { setMode('faithful'); });
  $('wt-mode-communicate').addEventListener('click', function () { setMode('communicate'); });
  $('wt-comm-generate').addEventListener('click', function () { setCommunicateSubtool('generate'); });
  $('wt-comm-ask').addEventListener('click', function () { setCommunicateSubtool('ask'); });
  $('wt-chat-clear').addEventListener('click', function () {
    if (translating) return;
    clearAssistantChat();
    toast('已清空问 AI 记录');
  });
  $('wt-translate').addEventListener('click', doPrimaryAction);
  $('wt-input').addEventListener('keydown', function (event) {
    if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') doPrimaryAction();
  });
  $('wt-revise').addEventListener('click', doRevise);
  $('wt-revise-input').addEventListener('keydown', function (event) {
    if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') doRevise();
  });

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

  function rememberPending(reference) {
    if (!current || !current.requestId) return;
    pendingSent = pendingSent.filter(function (item) {
      return item.requestId !== current.requestId;
    });
    pendingSent.unshift({
      requestId: current.requestId,
      modelOutput: normalizeText(current.modelOutput),
      reference: normalizeText(reference),
      mode: current.mode || 'faithful',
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

  $('wt-insert').addEventListener('click', function () {
    var text = $('wt-output').value.trim();
    if (!text) return;
    if (insertIntoComposer(text)) {
      rememberPending(text);
      toast('已插入 WhatsApp 输入框');
    } else {
      copyText(text);
      rememberPending(text);
      toast('没找到 WhatsApp 输入框，已复制到剪贴板', true);
    }
  });

  $('wt-copy').addEventListener('click', function () {
    var text = $('wt-output').value.trim();
    if (!text) return;
    copyText(text);
    rememberPending(text);
    toast('已复制');
  });

  function submitFeedback(verdict) {
    if (!current || !current.requestId) {
      toast('先翻译一条再反馈', true);
      return;
    }
    var feedbackCurrent = current;
    var reasons = [];
    if (verdict === 'bad') {
      shadow.querySelectorAll('.wt-chip.active').forEach(function (el) {
        reasons.push(el.dataset.reason);
      });
    }
    var payload = {
      type: 'feedback',
      requestId: feedbackCurrent.requestId,
      verdict: verdict,
      reasons: reasons,
      comment: $('wt-comment').value.trim(),
      corrected_text: verdict === 'bad' ? $('wt-corrected').value.trim() : ''
    };
    if (verdict === 'bad' && feedbackCurrent.mode === 'communicate' && feedbackCurrent.diagnostic) {
      payload.diagnostic = feedbackCurrent.diagnostic;
    }
    askBackground(payload).then(function (res) {
      if (!res || !res.ok) {
        toast((res && res.error) || '反馈提交失败', true);
        return;
      }
      $('wt-feedback-status').textContent = verdict === 'good' ? '已记录：可以发' : '已记录：有问题';
      $('wt-bad-box').hidden = true;
      $('wt-good').disabled = true;
      $('wt-bad').disabled = true;
      toast('反馈已提交，谢谢');
    });
  }

  $('wt-good').addEventListener('click', function () { submitFeedback('good'); });
  $('wt-bad').addEventListener('click', function () {
    if (!current || !current.requestId) {
      toast('先翻译一条再反馈', true);
      return;
    }
    $('wt-bad-box').hidden = !$('wt-bad-box').hidden;
  });
  $('wt-submit-feedback').addEventListener('click', function () { submitFeedback('bad'); });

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

  var lastKnownChatFingerprint = currentChatFingerprint();

  setInterval(function () {
    var fingerprint = currentChatFingerprint();
    if (!fingerprint) return;
    if (!lastKnownChatFingerprint) {
      lastKnownChatFingerprint = fingerprint;
      return;
    }
    if (fingerprint === lastKnownChatFingerprint) return;
    lastKnownChatFingerprint = fingerprint;
    pendingSent = pendingSent.filter(function (item) {
      return item.chatFingerprint === fingerprint;
    });
    clearGeneratedResult();
    $('wt-input').value = '';
    clearAssistantChat();
    if (!$('wt-panel').hidden) {
      toast(currentMode === 'communicate'
        ? '已切换聊天，沟通记录和结果已清空'
        : '已切换聊天，翻译结果已清空');
    }
  }, 800);

  renderModeUI();
  renderAssistantChat();

  // 页面刚加载时聊天区还没渲染，先记下现有消息，再等新的。
  setTimeout(startObserver, 1500);
})();

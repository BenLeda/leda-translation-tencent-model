(function () {
  'use strict';

  // WhatsApp Web 是 SPA，偶尔会重复注入脚本，这里防一手。
  if (window.__wigTranslatorLoaded) return;
  window.__wigTranslatorLoaded = true;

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

  function buildHtml() {
    return [
      '<style>',
      '.wt-fab{position:fixed;right:18px;bottom:96px;z-index:2147483000;width:46px;height:46px;border-radius:50%;border:0;background:#1f6feb;color:#fff;font:700 17px/1 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;cursor:pointer;box-shadow:0 4px 14px rgba(16,24,40,.28);display:flex;align-items:center;justify-content:center;padding:0}',
      '.wt-fab:hover{background:#175cd3}',
      '.wt-panel{position:fixed;right:18px;bottom:152px;z-index:2147483001;width:min(390px,calc(100vw - 32px));max-height:min(78vh,780px);overflow:auto;background:#fff;color:#101828;border:1px solid #e4e7ec;border-radius:14px;box-shadow:0 12px 40px rgba(16,24,40,.22);font:14px/1.55 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;padding:14px;box-sizing:border-box}',
      '.wt-panel *{box-sizing:border-box}',
      '.wt-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:4px}',
      '.wt-head strong{font-size:15px}',
      '.wt-head-actions{display:flex;gap:4px}',
      '.wt-icon{border:0;background:none;color:#667085;font-size:17px;line-height:1;cursor:pointer;padding:4px 6px;border-radius:8px}',
      '.wt-icon:hover{background:#f2f4f7;color:#101828}',
      '.wt-label{display:block;font-size:12px;color:#667085;margin:10px 0 4px}',
      '.wt-input,.wt-textarea{width:100%;border:1px solid #d0d5dd;border-radius:8px;padding:8px 10px;font:inherit;color:inherit;background:#fff}',
      '.wt-textarea{resize:vertical;line-height:1.55}',
      '.wt-textarea:focus,.wt-input:focus{outline:2px solid #cfe0ff;outline-offset:0}',
      '.wt-small{font-size:13px}',
      '.wt-row{display:flex;align-items:center;gap:8px;margin-top:10px;flex-wrap:wrap}',
      '.wt-primary{border:0;border-radius:8px;padding:8px 16px;background:#1f6feb;color:#fff;font:600 14px/1.2 inherit;cursor:pointer}',
      '.wt-primary:hover{background:#175cd3}',
      '.wt-primary:disabled{opacity:.55;cursor:default}',
      '.wt-ghost{border:1px solid #d0d5dd;border-radius:8px;padding:8px 14px;background:#fff;color:#344054;font:inherit;cursor:pointer}',
      '.wt-ghost:hover{background:#f9fafb}',
      '.wt-good,.wt-bad{border:1px solid #d0d5dd;border-radius:8px;padding:6px 12px;background:#fff;font:inherit;cursor:pointer}',
      '.wt-good:hover{background:#ecfdf3;border-color:#abefc6}',
      '.wt-bad:hover{background:#fef3f2;border-color:#fecdca}',
      '.wt-good:disabled,.wt-bad:disabled{opacity:.5;cursor:default}',
      '.wt-status{font-size:12px;color:#667085}',
      '.wt-terms{display:flex;flex-wrap:wrap;gap:4px;margin-top:8px;font-size:12px;color:#344054}',
      '.wt-term{background:#f2f4f7;border-radius:999px;padding:2px 8px}',
      '.wt-terms-label{align-self:center;color:#667085}',
      '.wt-review{font-size:12px;margin-top:8px;border-radius:8px;padding:6px 8px}',
      '.wt-review-ok{background:#ecfdf3;color:#067647}',
      '.wt-review-bad{background:#fef3f2;color:#b42318}',
      '.wt-actions{display:flex;gap:8px;margin-top:10px}',
      '.wt-feedback{border-top:1px solid #eaecf0;margin-top:12px;padding-top:10px}',
      '.wt-chips{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}',
      '.wt-chip{border:1px solid #d0d5dd;background:#fff;border-radius:999px;padding:4px 10px;font-size:12px;cursor:pointer;color:#344054}',
      '.wt-chip.active{background:#fef3f2;border-color:#fda29b;color:#b42318}',
      '.wt-hint{font-size:12px;color:#667085;margin:8px 0}',
      '.wt-toast{position:sticky;bottom:0;margin-top:10px;background:#101828;color:#fff;border-radius:8px;padding:8px 10px;font-size:12px;text-align:center}',
      '.wt-toast-error{background:#b42318}',
      '[hidden]{display:none !important}',
      '</style>',
      '<button class="wt-fab" id="wt-fab" title="假发客服翻译">译</button>',
      '<section class="wt-panel" id="wt-panel" hidden>',
      '  <header class="wt-head">',
      '    <strong>假发客服翻译</strong>',
      '    <span class="wt-head-actions">',
      '      <button class="wt-icon" id="wt-settings-btn" title="设置">⚙</button>',
      '      <button class="wt-icon" id="wt-close-btn" title="收起">×</button>',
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
      '    <label class="wt-label" for="wt-direction">方向</label>',
      '    <select class="wt-input" id="wt-direction"></select>',
      '    <textarea class="wt-textarea" id="wt-input" rows="3" placeholder="输入要发送的中文…"></textarea>',
      '    <div class="wt-row">',
      '      <button class="wt-primary" id="wt-translate">翻译</button>',
      '      <span class="wt-status" id="wt-status"></span>',
      '    </div>',
      '    <div id="wt-output-wrap" hidden>',
      '      <label class="wt-label" for="wt-output">译文（可以直接改）</label>',
      '      <textarea class="wt-textarea" id="wt-output" rows="4"></textarea>',
      '      <div class="wt-terms" id="wt-terms"></div>',
      '      <div class="wt-review" id="wt-review"></div>',
      '      <div class="wt-actions">',
      '        <button class="wt-primary" id="wt-insert">插入输入框</button>',
      '        <button class="wt-ghost" id="wt-copy">复制</button>',
      '      </div>',
      '      <div class="wt-feedback">',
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
      '      </div>',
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
  var lastSettings = { apiKey: '', baseUrl: '' };
  var toastTimer = null;
  var translating = false;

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

  function setSettingsVisible(show) {
    $('wt-settings').hidden = !show;
    $('wt-main').hidden = show;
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

  $('wt-fab').addEventListener('click', function () {
    var panel = $('wt-panel');
    panel.hidden = !panel.hidden;
    if (!panel.hidden) loadSettings();
  });

  $('wt-close-btn').addEventListener('click', function () {
    $('wt-panel').hidden = true;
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
    translating = true;
    $('wt-translate').disabled = true;
    $('wt-status').textContent = '翻译中…';
    $('wt-feedback-status').textContent = '';
    askBackground({
      type: 'translate',
      text: text,
      source_language: selected.source,
      target_language: selected.target
    }).then(function (res) {
      translating = false;
      $('wt-translate').disabled = false;
      $('wt-status').textContent = '';
      if (!res || !res.ok) {
        if (res && res.status === 401) {
          setSettingsVisible(true);
          toast('API Key 不对或没填，请先在设置里填写', true);
        } else {
          toast((res && res.error) || '翻译失败', true);
        }
        return;
      }
      var data = res.data || {};
      current = {
        requestId: res.requestId || '',
        modelOutput: data.translation || '',
        direction: selected
      };
      $('wt-output').value = current.modelOutput;
      $('wt-output-wrap').hidden = false;
      renderTerms(data.glossary_terms);
      renderReview(data);
      resetFeedbackUI();
    });
  }

  $('wt-translate').addEventListener('click', doTranslate);
  $('wt-input').addEventListener('keydown', function (event) {
    if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') doTranslate();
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
    var reasons = [];
    if (verdict === 'bad') {
      shadow.querySelectorAll('.wt-chip.active').forEach(function (el) {
        reasons.push(el.dataset.reason);
      });
    }
    var payload = {
      type: 'feedback',
      requestId: current.requestId,
      verdict: verdict,
      reasons: reasons,
      comment: $('wt-comment').value.trim(),
      corrected_text: verdict === 'bad' ? $('wt-corrected').value.trim() : ''
    };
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
  var OUTGOING_SELECTORS = ['div.message-out', '[data-testid="msg-out"]', '.message-out'];
  var seenOutgoing = new WeakSet();

  function queryOutgoing() {
    for (var i = 0; i < OUTGOING_SELECTORS.length; i++) {
      var nodes = document.querySelectorAll(OUTGOING_SELECTORS[i]);
      if (nodes.length) return Array.prototype.slice.call(nodes);
    }
    return [];
  }

  function extractOutgoingText(el) {
    try {
      var spans = el.querySelectorAll('.selectable-text');
      if (spans.length) {
        var parts = [];
        for (var i = 0; i < spans.length; i++) {
          var value = String(spans[i].innerText || spans[i].textContent || '').trim();
          if (value) parts.push(value);
        }
        if (parts.length) return parts.join('\n');
      }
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
    for (var i = 0; i < pendingSent.length; i++) {
      var item = pendingSent[i];
      if (now - item.createdAt > 15 * 60 * 1000) continue;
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

  // 页面刚加载时聊天区还没渲染，先记下现有消息，再等新的。
  setTimeout(startObserver, 1500);
})();

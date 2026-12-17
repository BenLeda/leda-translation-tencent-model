'use strict';

// 所有网络请求都走 service worker：content script 运行在 WhatsApp Web 页面里，
// 直接 fetch 可能被页面 CSP 拦；由扩展后台发请求最稳。
var DEFAULT_BASE_URL = 'https://104.223.73.3.sslip.io';
var REQUEST_TIMEOUT_MS = 60000;

function cleanBaseUrl(value) {
  var raw = String(value || '').trim().replace(/\/+$/, '');
  return raw || DEFAULT_BASE_URL;
}

function getSettings() {
  return chrome.storage.local.get(['apiKey', 'baseUrl']).then(function (stored) {
    stored = stored || {};
    return {
      apiKey: String(stored.apiKey || '').trim(),
      baseUrl: cleanBaseUrl(stored.baseUrl)
    };
  }).catch(function () {
    return { apiKey: '', baseUrl: DEFAULT_BASE_URL };
  });
}

function saveSettings(payload) {
  var settings = {
    apiKey: String(payload.apiKey || '').trim(),
    baseUrl: cleanBaseUrl(payload.baseUrl)
  };
  return chrome.storage.local.set(settings).then(function () {
    return settings;
  });
}

function newRequestId() {
  try {
    if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
      return crypto.randomUUID();
    }
  } catch (e) { /* ignore */ }
  return 'req-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 10);
}

function readableError(status, payload) {
  if (payload && payload.error && payload.error.message) return payload.error.message;
  if (payload && typeof payload.detail === 'string') return payload.detail;
  if (payload && Array.isArray(payload.detail)) {
    return '请求参数不对：' + JSON.stringify(payload.detail).slice(0, 200);
  }
  if (status === 401) return 'API Key 不对或没填，请到设置里检查。';
  if (status === 413) return '文本太长了，超过服务器限制。';
  if (status === 422) return '请求格式不对（检查语种设置）。';
  if (status === 429) return '调用太频繁，请稍后再试。';
  return '请求失败（HTTP ' + status + '）';
}

async function apiPost(path, body, requestId) {
  var settings = await getSettings();
  var headers = { 'Content-Type': 'application/json' };
  if (settings.apiKey) headers['X-API-Key'] = settings.apiKey;
  if (requestId) headers['X-Request-ID'] = requestId;
  var controller = new AbortController();
  var timer = setTimeout(function () { controller.abort(); }, REQUEST_TIMEOUT_MS);
  try {
    var response = await fetch(settings.baseUrl + path, {
      method: 'POST',
      headers: headers,
      body: JSON.stringify(body),
      signal: controller.signal
    });
    var payload = null;
    try { payload = await response.json(); } catch (e) { payload = null; }
    if (!response.ok) {
      return { ok: false, status: response.status, error: readableError(response.status, payload) };
    }
    return { ok: true, status: response.status, payload: payload };
  } catch (error) {
    var aborted = error && error.name === 'AbortError';
    return {
      ok: false,
      status: 0,
      error: aborted ? '请求超时，稍后再试。' : '连不上服务器，请检查网络和服务器地址：' + settings.baseUrl
    };
  } finally {
    clearTimeout(timer);
  }
}

async function apiGet(path, params, requestId, timeoutMs) {
  var settings = await getSettings();
  var headers = {};
  if (settings.apiKey) headers['X-API-Key'] = settings.apiKey;
  if (requestId) headers['X-Request-ID'] = requestId;
  var query = [];
  Object.keys(params || {}).forEach(function (key) {
    var value = params[key];
    if (value === undefined || value === null || value === '') return;
    query.push(encodeURIComponent(key) + '=' + encodeURIComponent(String(value)));
  });
  var url = settings.baseUrl + path + (query.length ? '?' + query.join('&') : '');
  var controller = new AbortController();
  var timer = setTimeout(function () { controller.abort(); }, timeoutMs || REQUEST_TIMEOUT_MS);
  try {
    var response = await fetch(url, { method: 'GET', headers: headers, signal: controller.signal });
    var payload = null;
    try { payload = await response.json(); } catch (e) { payload = null; }
    if (!response.ok) {
      return { ok: false, status: response.status, error: readableError(response.status, payload) };
    }
    return { ok: true, status: response.status, payload: payload };
  } catch (error) {
    var aborted = error && error.name === 'AbortError';
    return {
      ok: false,
      status: 0,
      error: aborted ? '请求超时' : '连不上服务器，请检查网络和服务器地址'
    };
  } finally {
    clearTimeout(timer);
  }
}

chrome.runtime.onMessage.addListener(function (message, sender, sendResponse) {
  if (!message || typeof message.type !== 'string') return;
  (async function () {
    try {
      if (message.type === 'getSettings') {
        sendResponse({ ok: true, settings: await getSettings() });
        return;
      }
      if (message.type === 'saveSettings') {
        var saved = await saveSettings(message);
        sendResponse({ ok: true, settings: saved });
        return;
      }
      if (message.type === 'translate') {
        var requestId = message.requestId || newRequestId();
        var result = await apiPost('/v1/translate', {
          text: message.text,
          source_language: message.source_language,
          target_language: message.target_language
        }, requestId);
        if (!result.ok) {
          sendResponse(result);
          return;
        }
        sendResponse({ ok: true, status: result.status, requestId: requestId, data: result.payload || {} });
        return;
      }
      if (message.type === 'communicate') {
        var communicateRequestId = message.requestId || newRequestId();
        var communicateResult = await apiPost('/v1/communicate', {
          message: message.message || message.sales_input || '',
          target_language: message.target_language,
          conversation_context: message.conversation_context || [],
          history: message.history || [],
          context_note: message.context_note || '',
          previous_canonical_zh: message.previous_canonical_zh || '',
          previous_translation: message.previous_translation || ''
        }, communicateRequestId);
        if (!communicateResult.ok) {
          sendResponse(communicateResult);
          return;
        }
        sendResponse({
          ok: true,
          status: communicateResult.status,
          requestId: communicateRequestId,
          data: communicateResult.payload || {}
        });
        return;
      }
      if (message.type === 'assistant') {
        var assistantRequestId = message.requestId || newRequestId();
        var assistantResult = await apiPost('/v1/assistant', {
          message: message.message,
          conversation_context: message.conversation_context || [],
          history: message.history || [],
          context_note: message.context_note || ''
        }, assistantRequestId);
        if (!assistantResult.ok) {
          sendResponse(assistantResult);
          return;
        }
        sendResponse({
          ok: true,
          status: assistantResult.status,
          requestId: assistantRequestId,
          data: assistantResult.payload || {}
        });
        return;
      }
      if (message.type === 'whatsappContext') {
        var contextResult = await apiGet(
          '/v1/whatsapp/context',
          {
            chat_id: message.chat_id,
            limit: message.limit || 100,
            refresh: true
          },
          message.requestId || newRequestId(),
          8000
        );
        if (!contextResult.ok) {
          sendResponse(contextResult);
          return;
        }
        sendResponse({ ok: true, data: contextResult.payload || {} });
        return;
      }
      if (message.type === 'sent') {
        var sentResult = await apiPost('/v1/sent', {
          request_id: message.requestId,
          sent_text: message.sent_text,
          edited: !!message.edited
        });
        sendResponse(sentResult.ok ? { ok: true } : sentResult);
        return;
      }
      if (message.type === 'feedback') {
        var feedbackBody = {
          request_id: message.requestId,
          verdict: message.verdict,
          reasons: message.reasons || [],
          comment: message.comment || '',
          corrected_text: message.corrected_text || ''
        };
        if (message.verdict === 'bad' && message.diagnostic) {
          feedbackBody.diagnostic = message.diagnostic;
        }
        var feedbackResult = await apiPost('/v1/feedback', feedbackBody);
        sendResponse(feedbackResult.ok ? { ok: true } : feedbackResult);
        return;
      }
      sendResponse({ ok: false, error: '未知操作：' + message.type });
    } catch (error) {
      sendResponse({ ok: false, error: String(error && error.message ? error.message : error) });
    }
  })();
  return true;
});

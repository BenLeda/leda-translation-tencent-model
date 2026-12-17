(function (root, factory) {
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  root.WigWhatsAppProtocol = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  function parseMessageId(raw, options) {
    var allowGroups = !!(options && options.allowGroups);
    var text = String(raw || '').trim();
    var parts = text.split('_');
    if (parts.length < 3 || (parts[0] !== 'true' && parts[0] !== 'false')) return null;
    var chatId = String(parts[1] || '').trim();
    if (!chatId) return null;
    if (!allowGroups && /@(g\.us|broadcast|newsletter)$/i.test(chatId)) return null;
    var idParts = parts.slice(2);
    var participant = '';
    if (idParts.length > 1 && idParts[idParts.length - 1].indexOf('@') >= 0) {
      participant = idParts.pop();
    }
    var id = idParts.join('_').trim();
    if (!id) return null;
    var canonicalKey = parts[0] + '_' + chatId + '_' + id + (participant ? '_' + participant : '');
    return {
      fromMe: parts[0] === 'true',
      chatId: chatId,
      id: id,
      participant: participant,
      canonicalKey: canonicalKey
    };
  }

  function messageIdFromElement(el) {
    if (!el || !el.getAttribute) return '';
    var values = [
      el.getAttribute('data-id'),
      el.getAttribute('data-message-id')
    ];
    if (el.querySelector) {
      var nested = el.querySelector('[data-id^="true_"], [data-id^="false_"]');
      if (nested) values.push(nested.getAttribute('data-id'));
    }
    for (var i = 0; i < values.length; i++) {
      var parsed = parseMessageId(values[i]);
      if (parsed) return parsed;
    }
    return null;
  }

  function detectMediaType(el) {
    if (!el || !el.querySelector) return null;
    if (el.querySelector('audio')) return 'audio';
    if (el.querySelector('video')) return 'video';
    var icons = el.querySelectorAll('[data-icon]');
    for (var i = 0; i < icons.length; i++) {
      var icon = String(icons[i].getAttribute('data-icon') || '').toLowerCase();
      if (/audio|ptt|voice/.test(icon)) return 'audio';
      if (/video/.test(icon)) return 'video';
      if (/document|doc/.test(icon)) return 'document';
      if (/image|photo|media|sticker/.test(icon)) return 'image';
    }
    var images = el.querySelectorAll('img[alt]');
    for (var j = 0; j < images.length; j++) {
      var image = images[j];
      var tokens = String(image.className || '').toLowerCase();
      if (tokens.indexOf('emoji') >= 0 || image.hasAttribute('data-emoji')) continue;
      var alt = String(image.getAttribute('alt') || '');
      if (/emoji|[\u2600-\u27bf]|[\ud83c-\udfff]/.test(alt)) continue;
      return 'image';
    }
    return null;
  }

  return {
    parseMessageId: parseMessageId,
    messageIdFromElement: messageIdFromElement,
    detectMediaType: detectMediaType
  };
});

(function(global) {
  'use strict';

  var PREFIX = '[IMAGE]';
  var PREFIXES = [PREFIX, '[图片]', '[画像]'];

  function parseParenthesized(text, start) {
    if (start >= text.length || text[start] !== '(') return null;
    var depth = 1;
    var valueStart = start + 1;
    for (var i = valueStart; i < text.length; i++) {
      if (text[i] === '(') depth += 1;
      else if (text[i] === ')') {
        depth -= 1;
        if (depth === 0) return { value: text.slice(valueStart, i), end: i + 1 };
      }
    }
    return null;
  }

  function parseAt(text, start) {
    text = String(text || '');
    start = Number(start || 0);
    var prefix = PREFIXES.find(function(p) { return text.slice(start, start + p.length) === p; });
    if (!prefix) return null;
    var pathGroup = parseParenthesized(text, start + prefix.length);
    if (!pathGroup) return null;
    var descriptionGroup = parseParenthesized(text, pathGroup.end);
    if (!descriptionGroup) return null;
    return {
      start: start,
      end: descriptionGroup.end,
      path: pathGroup.value,
      description: descriptionGroup.value,
      raw: text.slice(start, descriptionGroup.end)
    };
  }

  function findAll(text) {
    text = String(text || '');
    var result = [];
    var cursor = 0;
    while (cursor < text.length) {
      var starts = PREFIXES.map(function(p) { return text.indexOf(p, cursor); }).filter(function(n) { return n >= 0; });
      var start = starts.length ? Math.min.apply(null, starts) : -1;
      if (start < 0) break;
      var tag = parseAt(text, start);
      if (tag) {
        result.push(tag);
        cursor = tag.end;
      } else {
        cursor = start + 1;
      }
    }
    return result;
  }

  function protectedTagEnd(text, start) {
    if (text[start] !== '[') return 0;
    var image = parseAt(text, start);
    if (image) return image.end;

    var tail = text.slice(start);
    var voice = /^\[(voice|voice_message|voice_call)\]/i.exec(tail);
    if (voice) {
      var field = parseParenthesized(text, start + voice[0].length);
      if (field && voice[1].toLowerCase() !== 'voice_call') {
        field = parseParenthesized(text, field.end);
      }
      return field ? field.end : 0;
    }
    var transferOrVideo = /^\[(?:TRANSFER(?:_ACCEPT(?:ED)?|_RETURN(?:ED)?)?|VIDEO|转账|领取转账|退回转账|已领取转账|已退回转账|视频|ビデオ)(?:[:：（(][^\]\r\n]+)?\]/.exec(tail);
    if (transferOrVideo) return start + transferOrVideo[0].length;

    var filename = /^\[(?:FILE|File|文件|ファイル)\][ \t]*[^/\[\]\r\n]+?\.[a-z0-9]{1,10}(?![a-z0-9.])/i.exec(tail);
    if (!filename) return 0;
    var end = start + filename[0].length;
    var description = parseParenthesized(text, end);
    if (description) return description.end;
    var fullWidth = /^（[^）\r\n]*）/.exec(text.slice(end));
    return fullWidth ? end + fullWidth[0].length : end;
  }

  function splitBubbles(text) {
    text = String(text || '');
    var parts = [];
    var current = '';
    var cursor = 0;
    while (cursor < text.length) {
      var tagEnd = protectedTagEnd(text, cursor);
      if (tagEnd) {
        current += text.slice(cursor, tagEnd);
        cursor = tagEnd;
        continue;
      }
      if (text[cursor] === '/') {
        if (current.trim()) parts.push(current.trim());
        current = '';
      } else {
        current += text[cursor];
      }
      cursor += 1;
    }
    if (current.trim()) parts.push(current.trim());
    return parts;
  }

  function strip(text) {
    text = String(text || '');
    var tags = findAll(text);
    if (!tags.length) return text;
    var chunks = [];
    var cursor = 0;
    tags.forEach(function(tag) {
      chunks.push(text.slice(cursor, tag.start));
      cursor = tag.end;
    });
    chunks.push(text.slice(cursor));
    return chunks.join('');
  }

  function protect(text, placeholderPrefix) {
    text = String(text || '');
    placeholderPrefix = placeholderPrefix || '__IMG_';
    var tags = findAll(text);
    var chunks = [];
    var cursor = 0;
    tags.forEach(function(tag, index) {
      chunks.push(text.slice(cursor, tag.start));
      chunks.push(placeholderPrefix + index + '__');
      cursor = tag.end;
    });
    chunks.push(text.slice(cursor));
    return { text: chunks.join(''), tags: tags };
  }

  global.KunigamiImageTags = {
    parseAt: parseAt,
    findAll: findAll,
    splitBubbles: splitBubbles,
    protectedTagEnd: protectedTagEnd,
    strip: strip,
    protect: protect
  };
})(window);

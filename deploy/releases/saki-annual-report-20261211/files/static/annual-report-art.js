/* Annual report paintings, drawn in code on <canvas>.
 *
 * Each painting nods to a public-domain work: Van Gogh's Almond Blossom (1890)
 * for the cover; Monet's Impression, Sunrise (1872), Van Gogh's Sunflowers (1888),
 * Monet's Haystacks (1890–91), Van Gogh's The Starry Night (1889), Munch's The
 * Scream (1893), Van Gogh's Irises (1889) and Café Terrace at Night (1888) for
 * pages 2–8; Monet's water-lily pond (1899) with its footbridge repainted as a
 * Jiangnan stone arch bridge; and Seurat's pointillism for the summary poster.
 * Everything is generated from a seed, so a user sees the same picture on every
 * visit, and no image files are needed.
 *
 * Paintings fill the whole page behind the text. The page passes opts.layout:
 * `top` is where its title block ends and `bottom` where its lower block starts,
 * both as fractions of the height, so each painting keeps those areas calm.
 */
(function () {
  'use strict';

  var SERIF = '"Noto Serif SC","Source Han Serif SC","Songti SC","STSong","Hiragino Mincho ProN","Yu Mincho",Georgia,serif';

  // ---- randomness and colour -------------------------------------------

  function random(seed) {
    var a = seed >>> 0;
    function next() {
      a = (a + 0x6D2B79F5) | 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    }
    next.range = function (lo, hi) { return lo + (hi - lo) * next(); };
    next.pick = function (list) { return list[Math.floor(next() * list.length)]; };
    return next;
  }
  function seedOf(text) {
    var h = 2166136261;
    for (var i = 0; i < text.length; i++) { h ^= text.charCodeAt(i); h = Math.imul(h, 16777619); }
    return h >>> 0;
  }
  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
  // Colours are [hue, saturation, lightness].
  function hsl(c, alpha) {
    return 'hsla(' + (((c[0] % 360) + 360) % 360).toFixed(1) + ',' + clamp(c[1], 0, 100).toFixed(1) + '%,' +
      clamp(c[2], 0, 100).toFixed(1) + '%,' + (alpha == null ? 1 : alpha) + ')';
  }
  function vary(rand, c, dh, ds, dl) {
    return [c[0] + rand.range(-dh, dh), c[1] + rand.range(-ds, ds), c[2] + rand.range(-dl, dl)];
  }
  function mix(a, b, t) {
    var dh = ((b[0] - a[0] + 540) % 360) - 180;  // shortest way round the hue wheel
    return [a[0] + dh * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
  }
  function quad(p0, c, p2, t) {
    var u = 1 - t;
    return [u * u * p0[0] + 2 * u * t * c[0] + t * t * p2[0], u * u * p0[1] + 2 * u * t * c[1] + t * t * p2[1]];
  }

  // ---- brushes -----------------------------------------------------------

  // A short, slightly curved brushstroke centred on (x, y).
  function stroke(ctx, x, y, length, angle, width, color, bend) {
    var dx = Math.cos(angle) * length / 2, dy = Math.sin(angle) * length / 2, b = bend || 0;
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.moveTo(x - dx, y - dy);
    ctx.quadraticCurveTo(x - dy * b, y + dx * b, x + dx, y + dy);
    ctx.stroke();
  }
  function disc(ctx, x, y, r, color) {
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fill();
  }
  function roundedRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  // Red seal in the corner, the way Chinese paintings are signed.
  function seal(ctx, text, x, y, size) {
    text = text || 'Saki';
    var chars = Array.from(text);
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(-0.05);
    roundedRect(ctx, -size / 2, -size / 2, size, size, size * 0.1);
    ctx.fillStyle = 'rgba(172, 40, 40, 0.92)';
    ctx.fill();
    ctx.fillStyle = '#fbf1e6';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    if (/^[\x20-\x7e]+$/.test(text)) {
      ctx.font = '700 ' + Math.round(size * 0.3) + 'px ' + SERIF;
      ctx.fillText(text, 0, size * 0.02, size * 0.84);
    } else {
      var fs = Math.min(size * 0.4, size * 0.82 / chars.length);
      ctx.font = '700 ' + Math.round(fs) + 'px ' + SERIF;
      chars.forEach(function (ch, i) { ctx.fillText(ch, 0, (i - (chars.length - 1) / 2) * fs * 1.04); });
    }
    ctx.restore();
  }

  // ---- cherry blossoms ---------------------------------------------------

  function petalPath(ctx, length, width) {
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.bezierCurveTo(width * 0.95, -length * 0.25, width * 0.8, -length * 0.92, width * 0.2, -length);
    ctx.lineTo(0, -length * 0.86);  // the notch that makes it a cherry petal
    ctx.lineTo(-width * 0.2, -length);
    ctx.bezierCurveTo(-width * 0.8, -length * 0.92, -width * 0.95, -length * 0.25, 0, 0);
    ctx.closePath();
  }
  function petal(ctx, rand, length, width, outline) {
    petalPath(ctx, length, width);
    var fill = ctx.createLinearGradient(0, 0, 0, -length);
    fill.addColorStop(0, '#e27c96');
    fill.addColorStop(0.45, '#f6c3cf');
    fill.addColorStop(1, '#fff4f2');
    ctx.fillStyle = fill;
    ctx.fill();
    ctx.save();
    ctx.clip();
    for (var k = 0; k < 3; k++) {
      stroke(ctx, rand.range(-width * 0.35, width * 0.35), -length * rand.range(0.35, 0.8), length * 0.4,
        -Math.PI / 2 + rand.range(-0.35, 0.35), length * 0.12, 'rgba(255,255,255,0.5)', 0.2);
    }
    ctx.restore();
    petalPath(ctx, length, width);
    ctx.lineWidth = outline;
    ctx.lineJoin = 'round';
    ctx.strokeStyle = 'rgba(88, 48, 58, 0.78)';
    ctx.stroke();
  }
  function blossom(ctx, rand, x, y, r, rotation) {
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(rotation);
    for (var i = 0; i < 5; i++) {
      ctx.save();
      ctx.rotate(i * Math.PI * 0.4 + rand.range(-0.08, 0.08));
      petal(ctx, rand, r * rand.range(0.9, 1.05), r * 0.66, Math.max(2, r * 0.065));
      ctx.restore();
    }
    disc(ctx, 0, 0, r * 0.2, '#b6405a');
    ctx.strokeStyle = 'rgba(140, 40, 66, 0.9)';
    ctx.lineWidth = Math.max(1.5, r * 0.035);
    for (var s = 0; s < 10; s++) {
      var a = s * Math.PI / 5 + rand.range(-0.15, 0.15), len = r * rand.range(0.34, 0.48);
      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.lineTo(Math.cos(a) * len, Math.sin(a) * len);
      ctx.stroke();
      disc(ctx, Math.cos(a) * len, Math.sin(a) * len, r * 0.055, '#f2c94c');
    }
    ctx.restore();
  }
  function bud(ctx, x, y, r, rotation) {
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(rotation);
    ctx.beginPath();
    ctx.ellipse(0, -r * 0.5, r * 0.42, r * 0.62, 0, 0, Math.PI * 2);
    ctx.fillStyle = '#e0718c';
    ctx.fill();
    ctx.lineWidth = Math.max(2, r * 0.12);
    ctx.strokeStyle = 'rgba(88, 48, 58, 0.8)';
    ctx.stroke();
    ctx.beginPath();
    ctx.ellipse(0, 0, r * 0.32, r * 0.2, 0, 0, Math.PI * 2);
    ctx.fillStyle = '#6d7d3a';
    ctx.fill();
    ctx.restore();
  }

  // A branch drawn as a dark outline, a brown body and a pale upper highlight.
  function limb(ctx, points, width) {
    var passes = [{ color: '#2b2520', scale: 1, extra: 6 }, { color: '#5a4733', scale: 1, extra: 0 },
                  { color: '#958758', scale: 0.28, extra: 0, lift: 0.22 }];
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    passes.forEach(function (pass) {
      ctx.strokeStyle = pass.color;
      for (var i = 1; i < points.length; i++) {
        var w = width * (1 - 0.55 * i / points.length), lift = (pass.lift || 0) * w;
        ctx.lineWidth = w * pass.scale + pass.extra;
        ctx.beginPath();
        ctx.moveTo(points[i - 1].x, points[i - 1].y - lift);
        ctx.lineTo(points[i].x, points[i].y - lift);
        ctx.stroke();
      }
    });
  }
  // Branch points above `ceiling` are dropped, which keeps the sky under the title open.
  function grow(ctx, rand, x, y, angle, length, width, depth, spots, ceiling) {
    var steps = Math.max(3, Math.round(length / 45)), points = [{ x: x, y: y, a: angle }];
    for (var s = 0; s < steps; s++) {
      angle += rand.range(-0.24, 0.24);
      var nx = x + Math.cos(angle) * length / steps, ny = y + Math.sin(angle) * length / steps;
      if (ny < ceiling) break;
      x = nx;
      y = ny;
      points.push({ x: x, y: y, a: angle });
    }
    if (points.length < 2) return;
    limb(ctx, points, width);
    points.forEach(function (p, i) {
      if (!i) return;
      if (depth > 0 && i > 1 && i < points.length - 1 && rand() < 0.2) {
        grow(ctx, rand, p.x, p.y, p.a + (rand() < 0.5 ? -1 : 1) * rand.range(0.45, 0.95),
          length * rand.range(0.4, 0.62), width * 0.6, depth - 1, spots, ceiling);
      }
      if (depth <= 1) {
        var side = rand() < 0.5 ? -1 : 1, off = rand.range(8, 30) * side;
        spots.push({ x: p.x - Math.sin(p.a) * off, y: p.y + Math.cos(p.a) * off });
      }
    });
    spots.push({ x: x, y: y });
  }
  function layoutOf(opts) { return opts.layout || { top: 0, bottom: 1 }; }

  // Cover: cherry branches across a turquoise sky, after Van Gogh's Almond Blossom.
  function almondBlossom(canvas, opts) {
    var ctx = canvas.getContext('2d'), W = canvas.width, H = canvas.height, rand = random(seedOf('cover' + opts.key));
    var clear = layoutOf(opts).top * H + 24, open = H - clear;
    var sky = ctx.createLinearGradient(0, 0, 0, H);
    sky.addColorStop(0, '#4a8ca2');
    sky.addColorStop(0.55, '#6dadb6');
    sky.addColorStop(1, '#8ec5c3');
    ctx.fillStyle = sky;
    ctx.fillRect(0, 0, W, H);
    var tones = [[196, 42, 40], [192, 40, 47], [188, 38, 55], [184, 34, 63], [180, 30, 71]];
    var phase = rand() * 6, count = Math.round(2600 * W * H / (1080 * 1350));
    for (var i = 0; i < count; i++) {
      var x = rand() * W, y = rand() * H;
      var tone = tones[clamp(Math.floor(y / H * 4 + rand.range(-1, 1.2)), 0, tones.length - 1)];
      var angle = Math.sin(x * 0.004 + phase) * 0.9 + Math.cos(y * 0.003) * 0.6 - 0.5;
      stroke(ctx, x, y, rand.range(26, 60), angle, rand.range(7, 13), hsl(vary(rand, tone, 4, 6, 6), 0.55), rand.range(-0.25, 0.25));
    }

    var spots = [];
    grow(ctx, rand, -60, H * 0.98, -0.85, Math.min(open * 0.8, W * 1.1), 34, 2, spots, clear);
    grow(ctx, rand, W + 60, clear + open * 0.18, Math.PI + 0.1, W * 0.74, 26, 2, spots, clear);
    grow(ctx, rand, -40, clear + open * 0.52, -0.3, W * 0.4, 16, 1, spots, clear);

    // Keep blossoms apart so the sky still shows between them, as in the painting.
    var placed = [], limit = Math.round(52 * clamp(open / 1100, 0.7, 1.5));
    spots.sort(function () { return rand() - 0.5; });
    spots.forEach(function (s) {
      if (placed.length >= limit || s.x < -20 || s.x > W + 20 || s.y < clear + 20 || s.y > H + 20) return;
      var r = rand.range(34, 56);
      for (var k = 0; k < placed.length; k++) {
        var o = placed[k];
        if (Math.hypot(o.x - s.x, o.y - s.y) < (o.r + r) * 0.9) return;
      }
      placed.push({ x: s.x, y: s.y, r: r, bud: rand() < 0.16 });
    });
    placed.forEach(function (p) {
      if (p.bud) bud(ctx, p.x, p.y, p.r * 0.55, rand.range(-0.8, 0.8));
      else blossom(ctx, rand, p.x, p.y, p.r, rand() * Math.PI);
    });
    for (var f = 0; f < 10; f++) {  // a few petals on the wind
      ctx.save();
      ctx.translate(rand.range(0.1, 0.9) * W, clear + rand.range(0.05, 0.7) * open);
      ctx.rotate(rand() * Math.PI * 2);
      petal(ctx, rand, 26, 18, 2);
      ctx.restore();
    }
    seal(ctx, opts.brand, W - 100, Math.max(120, clear - 90), 96);
  }

  // ---- water lilies and a Jiangnan bridge --------------------------------

  var PAPER = [40, 38, 92.5];  // the wall colour of the page, #f4eee3

  function foliage(ctx, rand, tones, top, bottom, count, alpha) {
    for (var i = 0; i < count; i++) {
      stroke(ctx, rand() * ctx.canvas.width, rand.range(top, bottom), rand.range(18, 46), Math.PI / 2 + rand.range(-0.5, 0.5),
        rand.range(6, 12), hsl(vary(rand, rand.pick(tones), 6, 6, 6), alpha), rand.range(-0.3, 0.3));
    }
  }
  // White walls with stepped gables capped in black tiles (粉墙黛瓦).
  function house(ctx, rand, h) {
    var x = h.x, y = h.y, w = h.w, s = h.h * 0.12;
    var top = [[x, y + s * 2], [x + w * 0.18, y + s * 2], [x + w * 0.18, y + s], [x + w * 0.36, y + s], [x + w * 0.36, y],
               [x + w * 0.64, y], [x + w * 0.64, y + s], [x + w * 0.82, y + s], [x + w * 0.82, y + s * 2], [x + w, y + s * 2]];
    function outline() {
      ctx.beginPath();
      ctx.moveTo(x, y + h.h);
      top.forEach(function (p) { ctx.lineTo(p[0], p[1]); });
      ctx.lineTo(x + w, y + h.h);
      ctx.closePath();
    }
    outline();
    ctx.fillStyle = '#eeeae1';
    ctx.fill();
    ctx.save();
    ctx.clip();
    for (var k = 0; k < 90; k++) {
      stroke(ctx, x + rand() * w, y + rand() * h.h, rand.range(16, 36), rand.range(-0.2, 0.2), rand.range(6, 10),
        hsl(vary(rand, [40, 18, 90], 8, 6, 5), 0.5), 0.1);
    }
    ctx.fillStyle = 'rgba(110, 118, 104, 0.2)';  // weathering at the foot of the wall
    ctx.fillRect(x, y + h.h * 0.8, w, h.h * 0.2);
    ctx.restore();
    ctx.lineCap = 'round';
    for (var i = 0; i < top.length - 1; i += 2) {
      var a = top[i], b = top[i + 1];
      ctx.strokeStyle = '#8e9093';
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.moveTo(a[0] - 4, a[1] + s * 0.32);
      ctx.lineTo(b[0] + 4, b[1] + s * 0.32);
      ctx.stroke();
      ctx.strokeStyle = '#32343a';
      ctx.lineWidth = s * 0.42;
      ctx.beginPath();
      ctx.moveTo(a[0] - 12, a[1] - 6);
      ctx.lineTo(a[0] - 6, a[1]);
      ctx.lineTo(b[0] + 6, b[1]);
      ctx.lineTo(b[0] + 12, b[1] - 6);
      ctx.stroke();
    }
    [[0.2, 0.45], [0.62, 0.45]].forEach(function (pos) {
      var wx = x + w * pos[0], wy = y + h.h * pos[1], ww = w * 0.13, wh = h.h * 0.17;
      ctx.fillStyle = '#3a3c3f';
      ctx.fillRect(wx, wy, ww, wh);
      ctx.strokeStyle = 'rgba(200, 190, 170, 0.6)';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(wx + ww / 2, wy);
      ctx.lineTo(wx + ww / 2, wy + wh);
      ctx.moveTo(wx, wy + wh / 2);
      ctx.lineTo(wx + ww, wy + wh / 2);
      ctx.stroke();
    });
  }
  function willow(ctx, rand, W, reach) {
    for (var i = 0; i < 14; i++) {
      var x = rand() < 0.5 ? rand.range(-40, W * 0.1) : rand.range(W * 0.9, W + 40);
      var len = rand.range(reach * 0.4, reach), sway = rand.range(-40, 40);
      var p0 = [x, -10], c = [x + sway, len * 0.5], p2 = [x + sway * 0.4, len];
      ctx.strokeStyle = hsl(vary(rand, [78, 40, 40], 8, 8, 8), 0.8);
      ctx.lineWidth = rand.range(2, 4);
      ctx.beginPath();
      ctx.moveTo(p0[0], p0[1]);
      ctx.quadraticCurveTo(c[0], c[1], p2[0], p2[1]);
      ctx.stroke();
      for (var t = 0.12; t < 1; t += 0.07) {
        var p = quad(p0, c, p2, t);
        stroke(ctx, p[0] + rand.range(-6, 6), p[1], 16, Math.PI / 2 + rand.range(-0.6, 0.6), 5,
          hsl(vary(rand, [82, 50, 50], 8, 8, 8), 0.75), 0.3);
      }
    }
  }
  function bridgePath(ctx, b) {
    ctx.beginPath();
    ctx.moveTo(b.cx - b.span, b.base);
    ctx.quadraticCurveTo(b.cx, b.base - b.span * 1.1, b.cx + b.span, b.base);
    ctx.lineTo(b.cx + b.arch, b.base);
    ctx.arc(b.cx, b.base, b.arch, 0, Math.PI, true);
    ctx.closePath();
  }
  function bridge(ctx, rand, b) {
    ctx.beginPath();  // the shadow under the arch
    ctx.arc(b.cx, b.base, b.arch, Math.PI, 0);
    ctx.fillStyle = 'rgba(30, 46, 42, 0.5)';
    ctx.fill();
    bridgePath(ctx, b);
    ctx.fillStyle = '#b2ab9c';
    ctx.fill();
    ctx.save();
    ctx.clip();
    var stones = [[40, 8, 70], [35, 10, 62], [30, 6, 76], [45, 12, 58]];
    for (var i = 0; i < 520; i++) {
      stroke(ctx, b.cx + rand.range(-b.span, b.span), b.base - rand() * b.span * 0.6, rand.range(18, 40), rand.range(-0.1, 0.1),
        rand.range(6, 12), hsl(vary(rand, rand.pick(stones), 4, 4, 5), 0.6), 0);
    }
    ctx.strokeStyle = 'rgba(70, 64, 56, 0.55)';
    ctx.lineWidth = 3;
    for (var k = 0; k <= 16; k++) {  // stones around the arch
      var a = Math.PI + k * Math.PI / 16;
      ctx.beginPath();
      ctx.moveTo(b.cx + Math.cos(a) * b.arch, b.base + Math.sin(a) * b.arch);
      ctx.lineTo(b.cx + Math.cos(a) * (b.arch + 40), b.base + Math.sin(a) * (b.arch + 40));
      ctx.stroke();
    }
    ctx.restore();
    bridgePath(ctx, b);
    ctx.lineWidth = 5;
    ctx.strokeStyle = 'rgba(58, 52, 46, 0.85)';
    ctx.stroke();
    // Parapet along the deck.
    var p0 = [b.cx - b.span, b.base], c = [b.cx, b.base - b.span * 1.1], p2 = [b.cx + b.span, b.base];
    ctx.strokeStyle = 'rgba(70, 64, 56, 0.9)';
    ctx.lineWidth = 6;
    ctx.beginPath();
    for (var n = 0; n <= 44; n++) {
      var p = quad(p0, c, p2, 0.06 + n * 0.02);
      if (n) ctx.lineTo(p[0], p[1] - 28); else ctx.moveTo(p[0], p[1] - 28);
    }
    ctx.stroke();
    ctx.lineWidth = 5;
    for (n = 0; n <= 14; n++) {
      var q = quad(p0, c, p2, 0.06 + n * 0.06);
      ctx.beginPath();
      ctx.moveTo(q[0], q[1] - 2);
      ctx.lineTo(q[0], q[1] - 30);
      ctx.stroke();
    }
  }
  function lilyPath(ctx, x, y, r, notch) {
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.ellipse(x, y, r, r * 0.36, 0, notch + 0.28, notch + Math.PI * 2 - 0.28);
    ctx.closePath();
  }
  function lilyPad(ctx, rand, x, y, r) {
    var notch = rand() * Math.PI * 2, tone = rand.pick([[96, 36, 36], [104, 32, 44], [86, 40, 30], [118, 26, 40]]);
    lilyPath(ctx, x, y, r, notch);
    ctx.fillStyle = hsl(tone, 0.95);
    ctx.fill();
    ctx.save();
    ctx.clip();
    for (var k = 0; k < 7; k++) {
      stroke(ctx, x + rand.range(-r, r) * 0.8, y + rand.range(-r, r) * 0.2, r * 0.5, rand.range(-0.2, 0.2), r * 0.12,
        hsl(vary(rand, [tone[0], tone[1], tone[2] + 14], 6, 6, 6), 0.55), 0.2);
    }
    ctx.restore();
    lilyPath(ctx, x, y, r, notch);
    ctx.lineWidth = Math.max(1.5, r * 0.04);
    ctx.strokeStyle = 'rgba(30, 50, 30, 0.6)';
    ctx.stroke();
  }
  function waterLily(ctx, rand, x, y, r) {
    var tone = rand.pick([[345, 70, 78], [350, 60, 86], [0, 0, 96], [340, 72, 70]]);
    [{ count: 7, spread: 1.25, len: 1 }, { count: 5, spread: 0.7, len: 0.78, lift: 6 }].forEach(function (layer) {
      for (var k = 0; k < layer.count; k++) {
        var a = -Math.PI / 2 + (k / (layer.count - 1) - 0.5) * 2 * layer.spread, len = r * layer.len;
        ctx.save();
        ctx.translate(x, y);
        ctx.rotate(a + Math.PI / 2);
        ctx.beginPath();
        ctx.ellipse(0, -len * 0.5, len * 0.22, len * 0.5, 0, 0, Math.PI * 2);
        ctx.fillStyle = hsl(vary(rand, [tone[0], tone[1], tone[2] + (layer.lift || 0)], 4, 6, 5), 0.96);
        ctx.fill();
        ctx.lineWidth = Math.max(1, r * 0.04);
        ctx.strokeStyle = 'rgba(120, 50, 70, 0.45)';
        ctx.stroke();
        ctx.restore();
      }
    });
    disc(ctx, x, y - r * 0.18, r * 0.16, '#f2c94c');
  }

  // The pond scene in its own coordinates: composed within height V, water continuing to `full`.
  function pondScene(ctx, rand, W, V, full, opts) {
    var shore = Math.round(V * 0.5);
    var b = { cx: W * 0.5, base: shore, span: W * 0.36, arch: W * 0.135 };
    var bank = ctx.createLinearGradient(0, 0, 0, shore);
    bank.addColorStop(0, '#4f6d4a');
    bank.addColorStop(1, '#7f9a64');
    ctx.fillStyle = bank;
    ctx.fillRect(0, 0, W, shore);
    var leaves = [[96, 30, 30], [104, 34, 38], [88, 38, 46], [112, 26, 34], [74, 42, 52], [130, 20, 40]];
    var density = W * shore / (1080 * 405);
    foliage(ctx, rand, leaves, 0, shore, Math.round(1500 * density), 0.75);
    var houses = [{ x: W * 0.01, y: V * 0.12, w: W * 0.3, h: V * 0.34 }, { x: W * 0.69, y: V * 0.15, w: W * 0.3, h: V * 0.31 }];
    houses.forEach(function (h) { house(ctx, rand, h); });
    foliage(ctx, rand, leaves, V * 0.41, shore + 6, Math.round(260 * density), 0.75);
    willow(ctx, rand, W, V * 0.36);

    var water = ctx.createLinearGradient(0, shore, 0, full);
    water.addColorStop(0, '#8aa6bb');
    water.addColorStop(0.5, '#6f90a2');
    water.addColorStop(1, '#58797f');
    ctx.fillStyle = water;
    ctx.fillRect(0, shore, W, full - shore);
    // Reflections first; the water strokes painted over them break them up.
    ctx.save();
    ctx.translate(0, shore * 2);
    ctx.scale(1, -1);
    ctx.fillStyle = 'rgba(241, 236, 226, 0.4)';
    houses.forEach(function (h) { ctx.fillRect(h.x, h.y + h.h * 0.3, h.w, h.h * 0.7); });
    bridgePath(ctx, b);
    ctx.fillStyle = 'rgba(169, 163, 150, 0.55)';
    ctx.fill();
    ctx.beginPath();
    ctx.arc(b.cx, b.base, b.arch, Math.PI, 0);
    ctx.fillStyle = 'rgba(30, 46, 42, 0.32)';
    ctx.fill();
    ctx.restore();
    var tones = [[205, 30, 66], [215, 28, 58], [260, 22, 66], [190, 28, 52], [150, 22, 50], [340, 30, 78], [200, 35, 76]];
    var deep = full - shore, strokes = Math.round(2600 * W * deep / (1080 * 405));
    for (var i = 0; i < strokes; i++) {
      var y = shore + Math.pow(rand(), 0.85) * deep, x = rand() * W, depth = clamp((y - shore) / (V - shore), 0, 1.4);
      var tone = rand.pick(tones);
      var under = houses.some(function (h) { return x > h.x && x < h.x + h.w && y < shore + h.h * 0.7; });
      if (under && rand() < 0.3) tone = [40, 25, 88];
      stroke(ctx, x, y, rand.range(30, 90) * (0.6 + depth), rand.range(-0.06, 0.06), rand.range(5, 11) * (0.6 + depth),
        hsl(vary(rand, tone, 5, 6, 6), 0.45), rand.range(-0.15, 0.15));
    }
    bridge(ctx, rand, b);

    // Lily pads in clusters, smaller towards the bridge; flowers come from the data.
    var pads = [];
    for (var c = 0; c < opts.clusters; c++) {
      var cy = shore + rand.range(0.2, 0.9) * (V - shore), cx = rand.range(0.05, 0.95) * W;
      for (var p = 0, count = 3 + Math.floor(rand() * 5); p < count; p++) {
        var py = clamp(cy + rand.range(-40, 40), shore + 24, V + 20), d = (py - shore) / (V - shore);
        pads.push({ x: cx + rand.range(-110, 110) * (0.5 + d), y: py, s: 0.45 + d * 0.9 });
      }
    }
    pads.sort(function (a, b2) { return a.y - b2.y; });
    var flowering = pads.map(function (_, idx) { return idx; }).sort(function () { return rand() - 0.5; }).slice(0, opts.flowers);
    pads.forEach(function (pad, idx) {
      lilyPad(ctx, rand, pad.x, pad.y, 58 * pad.s * rand.range(0.8, 1.25));
      if (flowering.indexOf(idx) >= 0) waterLily(ctx, rand, pad.x + rand.range(-10, 10) * pad.s, pad.y - 6 * pad.s, 26 * pad.s);
    });
  }

  // Page 9: Monet's lily pond with a Jiangnan bridge, rising out of mist below the text.
  function pond(canvas, opts) {
    var ctx = canvas.getContext('2d'), W = canvas.width, H = canvas.height, rand = random(seedOf('pond' + opts.key));
    var layout = layoutOf(opts);
    var top = clamp(layout.top * H - H * 0.03, 0, H - W * 0.55);
    var visible = Math.max(layout.bottom * H - top, W * 0.55);
    ctx.fillStyle = hsl(PAPER);
    ctx.fillRect(0, 0, W, H);
    ctx.save();
    ctx.translate(0, top);
    pondScene(ctx, rand, W, visible, H - top, opts);
    ctx.restore();
    // The scene fades into the paper above it, like the empty space of a hand scroll.
    var fade = (H - top) * 0.17, mist = ctx.createLinearGradient(0, top, 0, top + fade);
    mist.addColorStop(0, hsl(PAPER, 1));
    mist.addColorStop(0.35, hsl(PAPER, 0.55));
    mist.addColorStop(1, hsl(PAPER, 0));
    ctx.fillStyle = mist;
    ctx.fillRect(0, top, W, fade);
    for (var m = 0; m < 7; m++) {
      stroke(ctx, rand() * W, top + rand.range(0.2, 1.1) * fade, rand.range(260, 560), rand.range(-0.03, 0.03), rand.range(16, 34),
        hsl(PAPER, 0.32), 0.05);
    }
    seal(ctx, opts.brand, 84, top + fade * 0.75, 80);  // left: the wall label sits on the right
  }

  // ---- pointillist poster ------------------------------------------------

  function segmentDistance(x, y, s) {
    var dx = s[2] - s[0], dy = s[3] - s[1];
    var t = clamp(((x - s[0]) * dx + (y - s[1]) * dy) / (dx * dx + dy * dy), 0, 1);
    return Math.hypot(x - (s[0] + dx * t), y - (s[1] + dy * t));
  }

  // Summary: a cherry tree at dusk by the water, in Seurat's dots. The tree and the
  // sun sit in the open band between the title and the ticket card.
  function poster(canvas, opts) {
    var ctx = canvas.getContext('2d'), W = canvas.width, H = canvas.height, rand = random(seedOf('poster' + opts.key));
    var layout = layoutOf(opts), top = layout.top * H;
    var b = Math.max(layout.bottom * H - top, W * 0.3);
    var horizon = top + b * 0.82, sun = { x: W * 0.72, y: horizon - b * 0.3, r: Math.min(b * 0.08, W * 0.06) };
    var trunk = [[W * 0.24, horizon + b * 0.2, W * 0.27, horizon - b * 0.32, Math.max(8, b * 0.03)],
                 [W * 0.27, horizon - b * 0.3, W * 0.38, horizon - b * 0.55, Math.max(5, b * 0.016)],
                 [W * 0.26, horizon - b * 0.2, W * 0.13, horizon - b * 0.5, Math.max(5, b * 0.015)],
                 [W * 0.27, horizon - b * 0.32, W * 0.28, horizon - b * 0.62, Math.max(4, b * 0.014)]];
    // The crown grows around the branch tips, so the branches disappear into the blossom.
    var tips = trunk.map(function (s) { return [s[2], s[3]]; }), canopy = [];
    for (var i = 0; i < 22; i++) {
      var tip = tips[i % tips.length];
      canopy.push({ x: tip[0] + rand.range(-1, 1) * Math.min(W * 0.1, b * 0.18), y: tip[1] + b * rand.range(-0.1, 0.08),
                    r: Math.min(W * 0.09, b * rand.range(0.08, 0.12)) });
    }

    function scene(x, y) {
      for (var k = 0; k < canopy.length; k++) {
        var o = canopy[k];
        if (Math.hypot(x - o.x, y - o.y) < o.r && rand() < 0.88) {
          var shade = (y - o.y) / o.r;  // lit from above, darker underneath
          return { c: [346, 70 + shade * 6, 77 - shade * 9], extra: [[0, 0, 98], [320, 35, 70], [20, 70, 84]] };
        }
      }
      if (trunk.some(function (s) { return segmentDistance(x, y, s) < s[4]; })) return { c: [20, 28, 26], extra: [[260, 25, 35]] };
      if (y > horizon - 8 && x < W * 0.42 + (y - horizon) * 0.6) return { c: [100, 40, 42], extra: [[60, 60, 60], [140, 30, 35]] };
      if (y < horizon) {
        if (y > horizon - b * (0.05 + Math.sin(x * 0.006 + 1) * 0.025)) return { c: [255, 20, 62], extra: [[200, 30, 70]] };
        var d = Math.hypot(x - sun.x, y - sun.y);
        if (d < sun.r) return { c: [45, 95, 90], extra: [[30, 90, 80]] };
        var t = y / horizon;
        var c = t < 0.6 ? mix([208, 48, 74], [345, 62, 85], t / 0.6) : mix([345, 62, 85], [32, 88, 85], (t - 0.6) / 0.4);
        if (d < sun.r * 2.6) c = mix([42, 92, 88], c, (d - sun.r) / (sun.r * 1.6));
        return { c: c, extra: [[200, 55, 82], [48, 85, 86], [300, 30, 82]] };
      }
      var depth = (y - horizon) / (H - horizon);
      if (Math.abs(x - sun.x) < sun.r * (0.8 + depth * 1.6) && rand() < 0.65) return { c: [42, 90, 84], extra: [[20, 80, 80]] };
      return { c: mix([205, 40, 70], [215, 38, 52], depth), extra: [[260, 30, 68], [345, 50, 80], [180, 35, 60]] };
    }

    ctx.fillStyle = '#f6efe4';  // bare canvas shows between the dots
    ctx.fillRect(0, 0, W, H);
    var step = 10;
    for (var pass = 0; pass < 2; pass++) {
      for (var gy = 0; gy < H + step; gy += step) {
        for (var gx = 0; gx < W + step; gx += step) {
          if (pass && rand() < 0.5) continue;
          var x = gx + rand() * step, y = gy + rand() * step, cell = scene(x, y);
          var color = rand() < 0.16 ? rand.pick(cell.extra) : cell.c;
          disc(ctx, x, y, pass ? rand.range(2.6, 4) : rand.range(4.2, 5.8), hsl(vary(rand, color, 7, 7, 6), pass ? 0.95 : 0.9));
        }
      }
    }
    for (var f = 0; f < 22; f++) {  // petals drifting off the tree
      disc(ctx, W * rand.range(0.4, 0.66), horizon - b * rand.range(0.2, 0.75), rand.range(4, 7), hsl(vary(rand, [345, 70, 82], 5, 5, 5), 0.95));
    }
    seal(ctx, opts.brand, W - 80, top + 80, 76);
  }

  // ---- pages 2–8 ---------------------------------------------------------

  // Where a painting is seen: below the text and above the buttons. On a short
  // screen the scene runs on under the buttons rather than shrink to a sliver.
  function zone(opts, W, H) {
    var l = layoutOf(opts), edge = l.bottom * H, top = l.top * H, bottom = edge, min = W * 0.45;
    if (bottom - top < min) bottom = Math.min(H, top + min);
    if (bottom - top < min) top = Math.max(0, bottom - min);
    return { top: top, bottom: bottom, open: bottom - top, edge: edge };
  }
  // Fill an area with brushstrokes; style(x, y) gives the stroke for that spot, or null to leave it.
  function dabs(ctx, rand, count, x0, y0, x1, y1, style) {
    for (var i = 0; i < count; i++) {
      var x = rand.range(x0, x1), y = rand.range(y0, y1), s = style(x, y);
      if (s) stroke(ctx, x, y, s.len, s.angle, s.width, hsl(vary(rand, s.tone, 5, 6, 6), s.alpha == null ? 0.8 : s.alpha),
        s.bend == null ? rand.range(-0.2, 0.2) : s.bend);
    }
  }
  // Stroke counts scale with area, measured against a 1080 × 1000 patch.
  function per(W, height, count) { return Math.round(count * W * Math.max(0, height) / 1080000); }
  function signature(ctx, opts, W, z) { seal(ctx, opts.brand, W - 84, Math.min(z.bottom, z.edge) - 66, 70); }

  // Page 2: the year's first light over a harbour, after Monet's Impression, Sunrise.
  // One small boat for each character the user talked to.
  function sunrise(canvas, opts) {
    var ctx = canvas.getContext('2d'), W = canvas.width, H = canvas.height, rand = random(seedOf('sunrise' + opts.key));
    var z = zone(opts, W, H), horizon = z.top + z.open * 0.4, near = Math.max(1, z.bottom - horizon);
    var sun = { x: W * 0.62, y: horizon - z.open * 0.17, r: clamp(z.open * 0.05, 26, 46) };
    var sky = ctx.createLinearGradient(0, 0, 0, horizon);
    sky.addColorStop(0, '#d3dbdc');
    sky.addColorStop(0.65, '#aebdc2');
    sky.addColorStop(1, '#c4b2a6');
    ctx.fillStyle = sky;
    ctx.fillRect(0, 0, W, horizon);
    dabs(ctx, rand, per(W, horizon, 2200), -40, 0, W + 40, horizon, function (x, y) {
      var tone = mix([200, 14, 82], [198, 18, 64], y / horizon), d = Math.hypot(x - sun.x, (y - sun.y) * 1.7) / (W * 0.45);
      if (d < 1) tone = d < 0.5 ? mix([20, 75, 68], [352, 35, 74], d * 2) : mix([352, 35, 74], tone, (d - 0.5) * 2);  // through rose, not green
      return { tone: tone, len: rand.range(40, 110), width: rand.range(10, 20), angle: rand.range(-0.28, 0.1), alpha: 0.5 };
    });
    // The far harbour: masts, cranes and chimneys dissolving in the haze.
    for (var m = 0; m < 28; m++) {
      var mx = rand.range(-20, W + 20), mh = rand.range(0.05, 0.2) * z.open;
      ctx.strokeStyle = hsl(vary(rand, [205, 14, 52], 6, 4, 6), rand.range(0.25, 0.5));
      ctx.lineWidth = rand.range(3, 7);
      ctx.lineCap = 'round';
      ctx.beginPath();
      ctx.moveTo(mx, horizon + 4);
      ctx.lineTo(mx + rand.range(-6, 6), horizon - mh);
      if (rand() < 0.3) {  // a yard or a crane arm
        ctx.moveTo(mx - mh * 0.25, horizon - mh * 0.8);
        ctx.lineTo(mx + mh * 0.25, horizon - mh * 0.86);
      }
      ctx.stroke();
    }
    for (var c = 0; c < 3; c++) {  // smoke drifting left
      var cx = rand.range(W * 0.05, W * 0.45);
      for (var s = 0; s < 14; s++) disc(ctx, cx - s * 14, horizon - z.open * 0.12 - s * 9, 14 + s * 2, 'rgba(190, 170, 160, 0.07)');
    }
    dabs(ctx, rand, per(W, 300, 260), 0, horizon - z.open * 0.04, W, horizon + 6, function () {
      return { tone: [205, 16, 52], len: rand.range(40, 90), width: rand.range(8, 14), angle: rand.range(-0.05, 0.05), alpha: 0.45 };
    });
    disc(ctx, sun.x, sun.y, sun.r * 2.6, 'rgba(240, 140, 90, 0.18)');
    disc(ctx, sun.x, sun.y, sun.r, '#ee6a2c');
    disc(ctx, sun.x - sun.r * 0.2, sun.y - sun.r * 0.2, sun.r * 0.55, 'rgba(255, 160, 90, 0.6)');

    var water = ctx.createLinearGradient(0, horizon, 0, H);
    water.addColorStop(0, '#7b979c');
    water.addColorStop(1, '#2f4d58');
    ctx.fillStyle = water;
    ctx.fillRect(0, horizon, W, H - horizon);
    dabs(ctx, rand, per(W, H - horizon, 3000), -40, horizon, W + 40, H, function (x, y) {
      var depth = clamp((y - horizon) / near, 0, 1.4);
      return { tone: rand.pick([[195, 24, 52], [200, 30, 40], [210, 22, 60], [180, 20, 46], [260, 14, 52]]),
               len: rand.range(30, 70) * (0.5 + depth), width: rand.range(6, 12) * (0.5 + depth), angle: rand.range(-0.08, 0.08), alpha: 0.55 };
    });
    // The sun's reflection: short orange dashes, looser nearer the viewer.
    for (var y = horizon + 6; y < H; y += rand.range(10, 22)) {
      var depth = clamp((y - horizon) / near, 0, 1.4), spread = sun.r * (0.6 + depth * 1.3);
      for (var k = 0, count = 1 + Math.floor(rand() * 3); k < count; k++) {
        stroke(ctx, sun.x + rand.range(-spread, spread), y, rand.range(30, 70) * (0.6 + depth * 0.6), rand.range(-0.06, 0.06),
          rand.range(6, 11) * (0.6 + depth * 0.5), hsl(vary(rand, [20, 85, 60], 6, 8, 8), clamp(0.95 - depth * 0.35, 0.4, 0.95)), 0.1);
      }
    }
    function boat(x, y, size) {
      var ink = 'rgba(28, 38, 48, 0.92)';
      for (var i = 0; i < 5; i++) {  // a dark, broken reflection first
        stroke(ctx, x + rand.range(-50, 50) * size, y + (16 + i * 10) * size, rand.range(40, 80) * size, rand.range(-0.05, 0.05), 6 * size,
          'rgba(28, 38, 48, 0.3)', 0);
      }
      ctx.save();
      ctx.translate(x, y);
      ctx.scale(size, size);
      ctx.fillStyle = ink;
      ctx.beginPath();  // hull
      ctx.moveTo(-92, -6);
      ctx.quadraticCurveTo(0, 24, 98, -12);
      ctx.quadraticCurveTo(10, 6, -92, -6);
      ctx.fill();
      ctx.beginPath();  // the rower
      ctx.ellipse(-8, -24, 11, 19, 0.1, 0, Math.PI * 2);
      ctx.fill();
      disc(ctx, -6, -48, 9, ink);
      ctx.strokeStyle = ink;
      ctx.lineWidth = 4;
      ctx.lineCap = 'round';
      ctx.beginPath();
      ctx.moveTo(-4, -28);
      ctx.lineTo(62, 22);
      ctx.stroke();
      ctx.restore();
    }
    var spots = [[0.34, 0.66, 1], [0.6, 0.36, 0.62], [0.14, 0.3, 0.5], [0.82, 0.2, 0.4], [0.46, 0.14, 0.34], [0.9, 0.52, 0.72], [0.08, 0.6, 0.78]];
    var size = clamp(z.open / 900, 0.6, 1.3);
    spots.slice(0, opts.boats || 1).sort(function (a, b) { return a[1] - b[1]; }).forEach(function (p) {
      boat(W * p[0] + rand.range(-20, 20), horizon + near * p[1], p[2] * size);
    });
    signature(ctx, opts, W, z);
  }

  // Page 3: sunflowers in a vase on a yellow wall, after Van Gogh. The largest
  // blooms, facing front, are the user's top characters.
  function sunflower(ctx, rand, x, y, r, tilt, turn, wilt) {
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(turn);
    ctx.scale(1, tilt);  // below 1, the flower is seen at an angle
    var petals = 20 + Math.floor(rand() * 8);
    for (var layer = 0; layer < 2; layer++) {
      for (var i = 0; i < petals; i++) {
        var a = (i + layer * 0.5) / petals * Math.PI * 2 + rand.range(-0.08, 0.08);
        var dx = Math.cos(a), dy = Math.sin(a) + (wilt ? 0.8 : 0), dl = Math.hypot(dx, dy);  // wilting petals hang down
        var ax = Math.atan2(dy / dl, dx / dl), len = r * rand.range(0.7, 1) * (layer ? 0.82 : 1) * (wilt ? rand.range(0.5, 0.85) : 1);
        stroke(ctx, Math.cos(ax) * (r * 0.42 + len * 0.45), Math.sin(ax) * (r * 0.42 + len * 0.45), len, ax, r * 0.2,
          hsl(vary(rand, layer ? [45, 92, 60] : [36, 88, 50], 5, 6, 6), 0.95), rand.range(-0.4, 0.4));
      }
    }
    disc(ctx, 0, 0, r * 0.5, '#5a4220');
    for (var k = 0; k < 44; k++) {  // the seed head, ringed with green
      var d = Math.sqrt(rand()) * r * 0.47, b = rand() * Math.PI * 2;
      disc(ctx, Math.cos(b) * d, Math.sin(b) * d, r * rand.range(0.04, 0.08),
        hsl(vary(rand, d > r * 0.3 ? [72, 40, 34] : [28, 50, 22], 8, 8, 6), 0.9));
    }
    ctx.lineWidth = r * 0.05;
    ctx.strokeStyle = 'rgba(60, 40, 15, 0.6)';
    ctx.beginPath();
    ctx.arc(0, 0, r * 0.5, 0, Math.PI * 2);
    ctx.stroke();
    ctx.restore();
  }
  function vase(ctx, rand, cx, base, h, brand) {
    var w = h * 0.78, line = base - h * 0.5;  // the glaze line: yellow above, orange below
    function body() {
      ctx.beginPath();
      ctx.moveTo(cx - w * 0.28, base - h);
      ctx.bezierCurveTo(cx - w * 0.3, base - h * 0.75, cx - w * 0.56, base - h * 0.55, cx - w * 0.5, base - h * 0.25);
      ctx.quadraticCurveTo(cx - w * 0.45, base, cx - w * 0.3, base);
      ctx.lineTo(cx + w * 0.3, base);
      ctx.quadraticCurveTo(cx + w * 0.45, base, cx + w * 0.5, base - h * 0.25);
      ctx.bezierCurveTo(cx + w * 0.56, base - h * 0.55, cx + w * 0.3, base - h * 0.75, cx + w * 0.28, base - h);
      ctx.closePath();
    }
    body();
    ctx.fillStyle = '#dca63e';
    ctx.fill();
    ctx.save();
    body();
    ctx.clip();
    ctx.fillStyle = '#c8742a';
    ctx.fillRect(cx - w, line, w * 2, h);
    for (var i = 0; i < 160; i++) {
      var y = base - rand() * h;
      stroke(ctx, cx + rand.range(-w * 0.55, w * 0.55), y, rand.range(16, 34) * h / 300, (rand() < 0.5 ? 0 : Math.PI / 2) + rand.range(-0.3, 0.3),
        rand.range(5, 9) * h / 300, hsl(vary(rand, y < line ? [44, 80, 64] : [26, 70, 48], 5, 6, 6), 0.7), 0.2);
    }
    ctx.restore();
    ctx.strokeStyle = '#2f5f9a';
    ctx.lineWidth = Math.max(3, h * 0.02);
    ctx.beginPath();
    ctx.moveTo(cx - w * 0.53, line);
    ctx.quadraticCurveTo(cx, line + h * 0.06, cx + w * 0.53, line);
    ctx.stroke();
    body();
    ctx.lineWidth = Math.max(2, h * 0.013);
    ctx.strokeStyle = 'rgba(70, 50, 20, 0.7)';
    ctx.stroke();
    // Van Gogh signed the vase; this one carries the brand.
    ctx.save();
    ctx.fillStyle = '#2f5f9a';
    ctx.font = 'italic 700 ' + Math.round(h * 0.11) + 'px ' + SERIF;
    ctx.textAlign = 'center';
    ctx.fillText(brand || 'Saki', cx, line + h * 0.25, w * 0.7);
    ctx.restore();
  }
  function sunflowers(canvas, opts) {
    var ctx = canvas.getContext('2d'), W = canvas.width, H = canvas.height, rand = random(seedOf('sunflowers' + opts.key));
    var z = zone(opts, W, H), table = z.bottom - z.open * 0.1;
    ctx.fillStyle = '#e9c85e';
    ctx.fillRect(0, 0, W, table);
    dabs(ctx, rand, per(W, table, 2400), -30, 0, W + 30, table, function (x, y) {
      return { tone: mix([50, 72, 80], [45, 80, 64], y / table), len: rand.range(26, 50), width: rand.range(8, 14),
               angle: rand.pick([0.35, -0.35, 1.2]) + rand.range(-0.2, 0.2), alpha: 0.55 };
    });
    ctx.fillStyle = '#c98a2e';
    ctx.fillRect(0, table, W, H - table);
    dabs(ctx, rand, per(W, H - table, 1500), -30, table, W + 30, H, function () {
      return { tone: rand.pick([[34, 72, 50], [30, 66, 42], [40, 78, 58]]), len: rand.range(40, 90), width: rand.range(8, 14),
               angle: rand.range(-0.08, 0.08), alpha: 0.7 };
    });
    ctx.strokeStyle = 'rgba(90, 60, 20, 0.6)';
    ctx.lineWidth = 5;
    ctx.beginPath();
    ctx.moveTo(0, table);
    ctx.lineTo(W, table);
    ctx.stroke();

    var vh = clamp(z.open * 0.34, 140, 330), cx = W * 0.5, neck = table + vh * 0.06 - vh;
    var R = clamp(z.open * 0.085, 38, 92), spanX = Math.min(W * 0.4, z.open * 0.6), spanY = Math.max(z.open * 0.26, 90);
    var center = { x: cx, y: neck - spanY * 0.62 }, flowers = [];
    function add(dx, dy, r, tilt, wilt, lead) {
      var y = Math.max(z.top + r * 1.1, center.y + dy * spanY);
      flowers.push({ x: cx + dx * spanX, y: y, r: r, tilt: tilt, wilt: wilt, lead: lead, turn: rand.range(-0.4, 0.4) });
    }
    var leads = [[0, -0.2], [-0.52, 0.3], [0.5, 0.36]];
    var others = Math.max(0, (opts.blooms || 11) - leads.length - 2);
    for (var i = 0; i < others; i++) {
      var a = Math.PI * (1.05 + i / Math.max(1, others - 1) * 0.9) + rand.range(-0.08, 0.08);  // round the back of the bunch
      add(Math.cos(a) * rand.range(0.85, 1.05), Math.sin(a) * rand.range(0.75, 1) + 0.15, R * rand.range(0.62, 0.9), rand.range(0.5, 0.9), rand() < 0.3, false);
    }
    add(-0.78, 0.95, R * 0.7, 0.6, true, false);  // two flowers hanging over the rim
    add(0.8, 0.9, R * 0.66, 0.55, true, false);
    leads.forEach(function (p, i) {
      if (i < (opts.leads || 0)) add(p[0], p[1], R * 1.28, rand.range(0.88, 1), false, true);
      else add(p[0], p[1], R * 0.85, rand.range(0.55, 0.8), rand() < 0.5, false);
    });
    flowers.forEach(function (f) {  // stems
      var from = [cx + rand.range(-vh * 0.08, vh * 0.08), neck + 12], ctrl = [(from[0] + f.x) / 2 + (f.x - cx) * 0.3, (from[1] + f.y) / 2];
      ctx.strokeStyle = hsl(vary(rand, [78, 42, 34], 6, 6, 6), 0.95);
      ctx.lineWidth = rand.range(6, 10);
      ctx.beginPath();
      ctx.moveTo(from[0], from[1]);
      ctx.quadraticCurveTo(ctrl[0], ctrl[1], f.x, f.y);
      ctx.stroke();
    });
    vase(ctx, rand, cx, table + vh * 0.06, vh, opts.brand);
    flowers.filter(function (f) { return !f.lead; }).concat(flowers.filter(function (f) { return f.lead; })).forEach(function (f) {
      sunflower(ctx, rand, f.x, f.y, f.r, f.tilt, f.turn, f.wilt);
    });
    signature(ctx, opts, W, z);
  }

  // Page 4: haystacks in a field at sunset, after Monet's series of the same
  // subject through the seasons. One stack for each character who led a month.
  function haystack(ctx, rand, x, base, w, h, sunX) {
    var lit = sunX > x ? 1 : -1, eave = base - h * 0.5, s = w / 300;
    ctx.fillStyle = 'rgba(80, 74, 150, 0.3)';  // long cast shadow, away from the sun
    ctx.beginPath();
    ctx.ellipse(x - lit * w * 0.85, base + h * 0.02, w * 1.1, h * 0.08, 0, 0, Math.PI * 2);
    ctx.fill();
    function shape() {  // a slightly bulging body under an overhanging thatched cone
      ctx.beginPath();
      ctx.moveTo(x - w * 0.42, base);
      ctx.bezierCurveTo(x - w * 0.47, base - h * 0.2, x - w * 0.47, eave + h * 0.08, x - w * 0.5, eave);
      ctx.bezierCurveTo(x - w * 0.36, eave - h * 0.14, x - w * 0.1, base - h * 0.96, x + w * 0.02, base - h);
      ctx.bezierCurveTo(x + w * 0.12, base - h * 0.96, x + w * 0.38, eave - h * 0.14, x + w * 0.5, eave);
      ctx.bezierCurveTo(x + w * 0.47, eave + h * 0.08, x + w * 0.47, base - h * 0.2, x + w * 0.42, base);
      ctx.quadraticCurveTo(x, base + h * 0.05, x - w * 0.42, base);
      ctx.closePath();
    }
    // Golden where the sun catches it, through rose to violet in shadow.
    var shade = [250, 30, 45], rose = [345, 32, 56], gold = [32, 78, 62];
    function toneAt(t) { return t < 0.4 ? mix(shade, rose, t / 0.4) : mix(rose, gold, (t - 0.4) / 0.6); }
    var light = ctx.createLinearGradient(x - lit * w * 0.5, 0, x + lit * w * 0.5, 0);
    [0, 0.3, 0.55, 1].forEach(function (t) { light.addColorStop(t, hsl(toneAt(t))); });
    shape();
    ctx.fillStyle = light;
    ctx.fill();
    ctx.save();
    shape();
    ctx.clip();
    for (var i = 0; i < 1100; i++) {  // dense thatch, close in tone so it reads as texture
      var px = rand.range(x - w * 0.55, x + w * 0.55), py = rand.range(base - h * 1.02, base + h * 0.05), roof = py < eave;
      var tone = toneAt(clamp((px - x) * lit / w + 0.5 + rand.range(-0.06, 0.06), 0, 1));
      if (!roof && py < eave + h * 0.12) tone = mix(tone, shade, 0.45);  // soft shade under the overhang
      if (rand() < 0.05) tone = rand.pick([[48, 75, 74], [200, 30, 58]]);
      stroke(ctx, px, py, rand.range(10, 20) * s, roof ? Math.atan2(base - h - py, x - px) + rand.range(-0.2, 0.2) : Math.PI / 2 + rand.range(-0.25, 0.25),
        rand.range(4, 7) * s, hsl(vary(rand, tone, 3, 4, 3), 0.55), 0.15);
    }
    ctx.restore();
  }
  function haystacks(canvas, opts) {
    var ctx = canvas.getContext('2d'), W = canvas.width, H = canvas.height, rand = random(seedOf('haystacks' + opts.key));
    var z = zone(opts, W, H), horizon = z.top + z.open * 0.36, near = Math.max(1, z.bottom - horizon), sunX = W * 0.8;
    var sky = ctx.createLinearGradient(0, 0, 0, horizon);
    sky.addColorStop(0, '#dcd6e4');
    sky.addColorStop(0.7, '#ecd2c8');
    sky.addColorStop(1, '#f2c79c');
    ctx.fillStyle = sky;
    ctx.fillRect(0, 0, W, horizon);
    dabs(ctx, rand, per(W, horizon, 2000), -30, 0, W + 30, horizon, function (x, y) {
      var t = y / horizon, tone = mix([250, 22, 84], [28, 80, 76], t * t);
      if (Math.abs(x - sunX) < W * 0.18 && t > 0.6) tone = mix(tone, [40, 90, 80], 0.6);
      return { tone: tone, len: rand.range(30, 70), width: rand.range(9, 15), angle: rand.range(-0.4, 0.2), alpha: 0.55 };
    });
    disc(ctx, sunX, horizon - z.open * 0.06, clamp(z.open * 0.045, 22, 40), 'rgba(255, 196, 120, 0.85)');
    // Hills and a line of trees on the horizon, blue-violet in the evening.
    dabs(ctx, rand, per(W, z.open * 0.1, 2200), -30, horizon - z.open * 0.08, W + 30, horizon + 4, function (x, y) {
      var ridge = horizon - z.open * (0.03 + 0.025 * Math.sin(x * 0.006 + 1));
      return y < ridge ? null : { tone: rand.pick([[250, 25, 52], [230, 22, 46], [270, 20, 58]]), len: rand.range(24, 50),
                                  width: rand.range(8, 13), angle: rand.range(-0.3, 0.3), alpha: 0.85 };
    });
    ctx.fillStyle = '#c9a07a';
    ctx.fillRect(0, horizon, W, H - horizon);
    dabs(ctx, rand, per(W, H - horizon, 3200), -30, horizon, W + 30, H, function (x, y) {
      var depth = clamp((y - horizon) / near, 0, 1.4);
      return { tone: rand.pick([[30, 50, 64], [22, 42, 66], [70, 25, 56], [340, 28, 70], [40, 60, 70]]),
               len: rand.range(20, 50) * (0.4 + depth), width: rand.range(6, 11) * (0.4 + depth), angle: rand.range(-0.25, 0.25), alpha: 0.6 };
    });
    var spots = [[0.36, 0.7, 1], [0.72, 0.42, 0.68], [0.12, 0.3, 0.52], [0.9, 0.2, 0.42]];
    var size = clamp(z.open * 0.46, 170, 420);
    spots.slice(0, opts.stacks || 1).sort(function (a, b) { return a[1] - b[1]; }).forEach(function (p) {
      var w = size * p[2];
      haystack(ctx, rand, W * p[0] + rand.range(-20, 20), horizon + near * p[1], w, w * 0.92, sunX);
    });
    signature(ctx, opts, W, z);
  }

  // Page 5: a swirling night sky over a village, after Van Gogh's The Starry Night.
  // The brightest stars are the year's awards.
  function starHalo(ctx, rand, x, y, r) {
    for (var ring = 3; ring >= 1; ring--) {
      var rr = r * ring * 0.72, count = Math.round(10 + ring * 8);
      for (var i = 0; i < count; i++) {
        var a = i / count * Math.PI * 2 + rand.range(-0.1, 0.1);
        stroke(ctx, x + Math.cos(a) * rr, y + Math.sin(a) * rr, r * 0.55, a + Math.PI / 2, r * 0.2,
          hsl(vary(rand, ring === 1 ? [52, 90, 78] : ring === 2 ? [48, 72, 70] : [200, 40, 70], 6, 6, 6), 0.9), 0.3);
      }
    }
  }
  function starry(canvas, opts) {
    var ctx = canvas.getContext('2d'), W = canvas.width, H = canvas.height, rand = random(seedOf('starry' + opts.key));
    var z = zone(opts, W, H), hills = z.bottom - z.open * 0.26, sc = clamp(z.open / 900, 0.6, 1.3);
    ctx.fillStyle = '#1b2d68';
    ctx.fillRect(0, 0, W, H);
    var swirls = [{ x: W * 0.44, y: z.top + z.open * 0.3, r: z.open * 0.2, s: 1 },
                  { x: W * 0.72, y: z.top + z.open * 0.12, r: z.open * 0.13, s: -1 },
                  { x: W * 0.3, y: z.top * 0.45, r: Math.max(z.top * 0.35, 120), s: 1, quiet: true }];  // behind the text: no bright rings
    function flow(x, y) {
      var ax = 1, ay = 0.2 * Math.sin(x * 0.005 + y * 0.003);
      swirls.forEach(function (w) {
        var dx = x - w.x, dy = y - w.y, d = Math.hypot(dx, dy) + 1, f = Math.exp(-Math.pow(d / (w.r * 1.4), 2)) * 3;
        ax += -dy / d * f * w.s;
        ay += dx / d * f * w.s;
      });
      return Math.atan2(ay, ax);
    }
    dabs(ctx, rand, per(W, hills, 5200), -30, 0, W + 30, hills + 30, function (x, y) {
      var ring = swirls.some(function (w) { return !w.quiet && Math.abs(Math.hypot(x - w.x, y - w.y) / w.r - 0.8) < 0.22; });
      var tone = ring && rand() < 0.7 ? rand.pick([[200, 40, 70], [190, 35, 80], [58, 50, 76], [205, 45, 60]])
                                      : rand.pick([[222, 60, 30], [215, 55, 40], [205, 50, 52], [225, 50, 22], [200, 42, 64]]);
      return { tone: tone, len: rand.range(30, 60), width: rand.range(8, 13), angle: flow(x, y), alpha: 0.85, bend: 0.25 };
    });
    // The brightest stars are the awards; a few fainter ones fill the sky.
    var placed = [], skyBottom = hills - z.open * 0.08;
    function place(r) {
      for (var tries = 0; tries < 40; tries++) {
        var x = rand.range(W * 0.3, W * 0.95), y = rand.range(z.top + r * 2, Math.max(z.top + r * 2.2, skyBottom));
        if (placed.every(function (p) { return Math.hypot(p.x - x, p.y - y) > (p.r + r) * 2.2; })) {
          placed.push({ x: x, y: y, r: r });
          return placed[placed.length - 1];
        }
      }
      return null;
    }
    var moon = place(clamp(z.open * 0.07, 34, 70));
    if (moon) {
      starHalo(ctx, rand, moon.x, moon.y, moon.r);
      ctx.save();
      ctx.beginPath();
      ctx.arc(moon.x, moon.y, moon.r * 0.62, 0, Math.PI * 2);
      ctx.clip();
      disc(ctx, moon.x, moon.y, moon.r * 0.62, '#f0a33a');
      disc(ctx, moon.x + moon.r * 0.32, moon.y - moon.r * 0.14, moon.r * 0.56, '#f7e27a');  // leaves a crescent
      ctx.restore();
    }
    var big = clamp(z.open * 0.045, 22, 44);
    for (var i = 0; i < (opts.stars || 3); i++) {
      var star = place(big);
      if (!star) continue;
      starHalo(ctx, rand, star.x, star.y, star.r);
      disc(ctx, star.x, star.y, star.r * 0.5, '#fff6c8');
      disc(ctx, star.x, star.y, star.r * 0.3, '#ffffff');
    }
    for (var f = 0; f < 6; f++) {
      var faint = place(big * 0.45);
      if (faint) disc(ctx, faint.x, faint.y, faint.r * 0.6, 'rgba(250, 240, 190, 0.85)');
    }
    // Hills, then the village with its lit windows and a spire.
    dabs(ctx, rand, per(W, H - hills, 2600), -30, hills - z.open * 0.04, W + 30, H, function (x, y) {
      var ridge = hills + Math.sin(x * 0.004 + 2) * z.open * 0.035;
      if (y < ridge) return null;
      return { tone: rand.pick([[225, 45, 26], [215, 40, 34], [235, 35, 20], [200, 35, 40]]), len: rand.range(30, 70),
               width: rand.range(8, 13), angle: rand.range(-0.25, 0.25), alpha: 0.9 };
    });
    var houses = [];
    for (var hI = 0; hI < 22; hI++) {
      houses.push({ x: rand.range(W * 0.22, W * 1.02), w: rand.range(56, 100) * sc, h: rand.range(34, 62) * sc,
                    y: hills + z.open * 0.12 + rand.range(0, z.open * 0.14) });
    }
    houses.sort(function (a, b) { return a.y - b.y; }).forEach(function (hs, idx) {
      ctx.fillStyle = hsl(vary(rand, [222, 28, 30], 6, 6, 6));
      ctx.fillRect(hs.x, hs.y - hs.h, hs.w, hs.h);
      ctx.fillStyle = hsl(vary(rand, [228, 40, 16], 6, 6, 4));
      ctx.beginPath();
      ctx.moveTo(hs.x - 4, hs.y - hs.h);
      ctx.lineTo(hs.x + hs.w / 2, hs.y - hs.h - hs.h * 0.6);
      ctx.lineTo(hs.x + hs.w + 4, hs.y - hs.h);
      ctx.fill();
      if (rand() < 0.75) disc(ctx, hs.x + hs.w * rand.range(0.25, 0.75), hs.y - hs.h * 0.45, 5 * sc, 'rgba(250, 214, 110, 0.95)');
      if (idx === 6) {  // the spire
        ctx.fillStyle = '#2a3a6e';
        ctx.beginPath();
        ctx.moveTo(hs.x + hs.w * 0.3, hs.y - hs.h);
        ctx.lineTo(hs.x + hs.w * 0.5, hs.y - hs.h - z.open * 0.28);
        ctx.lineTo(hs.x + hs.w * 0.7, hs.y - hs.h);
        ctx.fill();
      }
    });
    // A cypress on the left, a dark flame reaching into the sky.
    var tip = Math.max(z.top - z.open * 0.05, 0), base = H + 20, trunk = W * 0.14;
    function halfWidth(t) { return W * 0.085 * Math.pow(1 - t, 0.7) * (0.75 + 0.25 * Math.sin(t * 14)); }
    for (var c = 0; c < per(W, base - tip, 1400); c++) {
      var t = rand(), y = base - t * (base - tip), hw = halfWidth(t), sway = Math.sin(t * 7) * W * 0.02;
      var x = trunk + sway + rand.range(-hw, hw);
      stroke(ctx, x, y, rand.range(30, 70) * (1 - t * 0.5), -Math.PI / 2 + rand.range(-0.5, 0.5),
        rand.range(8, 14), hsl(vary(rand, rand.pick([[150, 30, 10], [130, 28, 15], [110, 30, 20], [160, 25, 13], [30, 30, 16]]), 5, 5, 3), 0.95), rand.range(-0.6, 0.6));
    }
    signature(ctx, opts, W, z);
  }

  // Page 6: a burning sky over a fjord and a bridge, after Munch's The Scream.
  function screamer(ctx, x, feet, h) {
    var ink = '#2b2c3c', skin = '#d9c99c';
    ctx.fillStyle = ink;
    ctx.beginPath();  // a wavering dark robe
    ctx.moveTo(x - h * 0.07, feet - h * 0.72);
    ctx.bezierCurveTo(x - h * 0.17, feet - h * 0.5, x - h * 0.01, feet - h * 0.3, x - h * 0.11, feet);
    ctx.lineTo(x + h * 0.09, feet);
    ctx.bezierCurveTo(x + h * 0.13, feet - h * 0.3, x + h * 0.01, feet - h * 0.5, x + h * 0.1, feet - h * 0.72);
    ctx.closePath();
    ctx.fill();
    ctx.strokeStyle = ink;
    ctx.lineCap = 'round';
    ctx.lineWidth = h * 0.05;
    ctx.beginPath();  // arms raised to the face
    ctx.moveTo(x - h * 0.07, feet - h * 0.7);
    ctx.quadraticCurveTo(x - h * 0.15, feet - h * 0.78, x - h * 0.08, feet - h * 0.86);
    ctx.moveTo(x + h * 0.09, feet - h * 0.7);
    ctx.quadraticCurveTo(x + h * 0.17, feet - h * 0.78, x + h * 0.1, feet - h * 0.86);
    ctx.stroke();
    ctx.fillStyle = skin;
    ctx.beginPath();
    ctx.ellipse(x + h * 0.01, feet - h * 0.88, h * 0.075, h * 0.11, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = skin;
    ctx.lineWidth = h * 0.028;
    ctx.beginPath();  // hands on the cheeks
    ctx.moveTo(x - h * 0.075, feet - h * 0.83);
    ctx.lineTo(x - h * 0.07, feet - h * 0.92);
    ctx.moveTo(x + h * 0.095, feet - h * 0.83);
    ctx.lineTo(x + h * 0.09, feet - h * 0.92);
    ctx.stroke();
    ctx.fillStyle = 'rgba(40, 36, 40, 0.9)';
    [[-0.025, -0.9], [0.045, -0.9]].forEach(function (e) {
      ctx.beginPath();
      ctx.ellipse(x + h * e[0], feet + h * e[1], h * 0.014, h * 0.02, 0, 0, Math.PI * 2);
      ctx.fill();
    });
    ctx.beginPath();
    ctx.ellipse(x + h * 0.01, feet - h * 0.82, h * 0.016, h * 0.026, 0, 0, Math.PI * 2);
    ctx.fill();
  }
  function scream(canvas, opts) {
    var ctx = canvas.getContext('2d'), W = canvas.width, H = canvas.height, rand = random(seedOf('scream' + opts.key));
    var z = zone(opts, W, H), horizon = z.top + z.open * 0.36, phase = rand() * 6;
    ctx.fillStyle = '#df7a3c';
    ctx.fillRect(0, 0, W, horizon + 40);
    var bands = [[24, 82, 66], [10, 78, 54], [30, 90, 62], [44, 88, 68], [8, 74, 50], [190, 25, 58]];
    dabs(ctx, rand, per(W, horizon + 40, 4200), -30, 0, W + 30, horizon + 40, function (x, y) {
      var v = y + Math.sin(x * 0.005 + phase + y * 0.004) * 50, t = clamp(v / horizon, 0, 0.999);
      var tone = t < 0.3 ? bands[0] : bands[1 + Math.floor((t - 0.3) / 0.7 * 5)];
      if (rand() < 0.1) tone = rand.pick([[46, 85, 72], [190, 25, 55]]);
      var slope = Math.cos(x * 0.005 + phase + y * 0.004) * 0.25;
      return { tone: tone, len: rand.range(40, 90), width: rand.range(10, 16), angle: Math.atan(slope), alpha: 0.8, bend: 0.1 };
    });
    // The fjord on the left curls in dark blue; hills fall away on the right.
    ctx.fillStyle = '#24305a';
    ctx.fillRect(0, horizon, W, H - horizon);
    dabs(ctx, rand, per(W, H - horizon, 3600), -30, horizon - 10, W + 30, H, function (x, y) {
      var shore = W * 0.52 + Math.sin((y - horizon) * 0.006 + 1) * W * 0.16;
      var water = x < shore, a = Math.sin(y * 0.01 + x * 0.004 + phase) * 0.9;
      return { tone: water ? rand.pick([[222, 48, 26], [210, 45, 36], [232, 30, 16], [200, 35, 44]])
                           : rand.pick([[28, 45, 34], [90, 28, 28], [20, 55, 42], [60, 30, 30]]),
               len: rand.range(40, 80), width: rand.range(9, 14), angle: a, alpha: 0.85, bend: 0.35 };
    });
    // The bridge runs from the near right back to the far left.
    var vp = { x: W * 0.02, y: horizon + z.open * 0.1 }, rail = z.bottom - z.open * 0.3;
    ctx.fillStyle = '#a5683a';
    ctx.beginPath();
    ctx.moveTo(vp.x, vp.y);
    ctx.lineTo(W + 20, rail + z.open * 0.14);
    ctx.lineTo(W + 20, H);
    ctx.lineTo(-20, H);
    ctx.lineTo(-20, vp.y);
    ctx.closePath();
    ctx.fill();
    ctx.save();
    ctx.clip();
    dabs(ctx, rand, per(W, H - vp.y, 2200), -30, vp.y, W + 30, H, function (x, y) {
      return { tone: rand.pick([[24, 55, 44], [30, 60, 52], [18, 45, 34], [36, 55, 60]]), len: rand.range(40, 90),
               width: rand.range(8, 13), angle: Math.atan2(y - vp.y, x - vp.x) + rand.range(-0.05, 0.05), alpha: 0.8, bend: 0 };
    });
    ctx.restore();
    ctx.strokeStyle = 'rgba(70, 40, 25, 0.95)';
    ctx.lineCap = 'round';
    [0, 0.07, 0.14].forEach(function (off, i) {
      ctx.lineWidth = i ? 7 : 11;
      ctx.beginPath();
      ctx.moveTo(vp.x, vp.y - z.open * 0.02);
      ctx.lineTo(W + 20, rail + z.open * off);
      ctx.stroke();
    });
    for (var p = 0; p <= 10; p++) {  // posts, closer together into the distance
      var t = Math.pow(p / 10, 1.6), px = vp.x + (W + 20 - vp.x) * t;
      var top = vp.y - z.open * 0.02 + (rail - vp.y + z.open * 0.02) * t, bottom = vp.y + (rail + z.open * 0.14 - vp.y) * t;
      ctx.lineWidth = 4 + t * 6;
      ctx.beginPath();
      ctx.moveTo(px, top);
      ctx.lineTo(px, bottom);
      ctx.stroke();
    }
    ctx.fillStyle = 'rgba(30, 28, 36, 0.85)';  // two figures far along the bridge
    [[0.16, 1], [0.21, 0.9]].forEach(function (f) {
      var fx = vp.x + (W - vp.x) * f[0], fy = vp.y + (rail + z.open * 0.14 - vp.y) * f[0] + 4, fh = z.open * 0.09 * f[1];
      ctx.beginPath();
      ctx.ellipse(fx, fy - fh * 0.45, fh * 0.14, fh * 0.45, 0, 0, Math.PI * 2);
      ctx.fill();
      disc(ctx, fx, fy - fh * 0.98, fh * 0.11, 'rgba(30, 28, 36, 0.85)');
    });
    screamer(ctx, W * 0.36, Math.min(z.bottom, H) - z.open * 0.02, clamp(z.open * 0.5, 150, 420));
    signature(ctx, opts, W, z);
  }

  // Page 7: a bed of irises, after Van Gogh. The single white iris is the user's
  // most-said phrase.
  function blade(ctx, rand, x, y, len, lean, width) {
    var tone = vary(rand, rand.pick([[150, 35, 36], [160, 40, 28], [140, 30, 44], [172, 28, 38], [118, 35, 40]]), 5, 6, 5);
    var tip = [x + lean * len, y - len], c = [x + lean * len * 0.2, y - len * 0.6];
    ctx.beginPath();
    ctx.moveTo(x - width, y);
    ctx.quadraticCurveTo(c[0] - width * 0.6, c[1], tip[0], tip[1]);
    ctx.quadraticCurveTo(c[0] + width * 0.6, c[1], x + width, y);
    ctx.closePath();
    ctx.fillStyle = hsl(tone, 0.95);
    ctx.fill();
    ctx.lineWidth = 3;
    ctx.strokeStyle = 'rgba(25, 45, 40, 0.7)';
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.quadraticCurveTo(c[0], c[1], tip[0], tip[1]);
    ctx.lineWidth = width * 0.3;
    ctx.strokeStyle = hsl([tone[0], tone[1], tone[2] + 16], 0.5);
    ctx.stroke();
  }
  function iris(ctx, rand, x, y, r, white) {
    var tone = white ? [48, 25, 94] : rand.pick([[238, 55, 45], [245, 50, 54], [230, 60, 40], [252, 45, 56]]);
    function petalAt(a, len, wid, lift) {
      ctx.save();
      ctx.translate(x, y);
      ctx.rotate(a);
      ctx.beginPath();
      ctx.ellipse(len * 0.5, 0, len * 0.5, wid * 0.5, 0, 0, Math.PI * 2);
      ctx.fillStyle = hsl(vary(rand, [tone[0], tone[1], tone[2] + lift], 4, 5, 4), 0.97);
      ctx.fill();
      ctx.lineWidth = Math.max(2, r * 0.05);
      ctx.strokeStyle = white ? 'rgba(90, 90, 80, 0.75)' : 'rgba(30, 30, 70, 0.75)';
      ctx.stroke();
      stroke(ctx, len * 0.5, 0, len * 0.6, 0, wid * 0.16, hsl([tone[0], tone[1] - 10, tone[2] + 20], 0.6), 0);
      ctx.restore();
    }
    [-Math.PI / 2, -2.25, -0.9].forEach(function (a) { petalAt(a + rand.range(-0.15, 0.15), r * 0.85, r * 0.42, 8); });  // standards
    [2.35, Math.PI / 2, 0.8].forEach(function (a) { petalAt(a + rand.range(-0.15, 0.15), r, r * 0.5, 0); });  // falls
    [2.35, Math.PI / 2, 0.8].forEach(function (a) {  // yellow beards on the falls
      stroke(ctx, x + Math.cos(a) * r * 0.3, y + Math.sin(a) * r * 0.3, r * 0.3, a, r * 0.1, 'rgba(240, 200, 70, 0.9)', 0);
    });
  }
  function irises(canvas, opts) {
    var ctx = canvas.getContext('2d'), W = canvas.width, H = canvas.height, rand = random(seedOf('irises' + opts.key));
    var z = zone(opts, W, H), bed = z.top + z.open * 0.16, sc = clamp(z.open / 900, 0.6, 1.25);
    // A sunny field behind the bed, which keeps the text above easy to read.
    ctx.fillStyle = '#cfd28a';
    ctx.fillRect(0, 0, W, H);
    dabs(ctx, rand, per(W, H, 2600), -30, 0, W + 30, H, function () {
      return { tone: rand.pick([[68, 45, 70], [58, 55, 76], [90, 32, 62], [36, 72, 66], [100, 28, 56]]), len: rand.range(20, 44),
               width: rand.range(7, 12), angle: rand.range(-0.5, 0.5), alpha: 0.6 };
    });
    // Red-brown earth with orange marigolds in the lower left.
    dabs(ctx, rand, per(W, H - z.bottom + z.open * 0.3, 1400), -30, z.bottom - z.open * 0.3, W * 0.5, H, function (x, y) {
      if (x > W * 0.5 - (y - z.bottom + z.open * 0.3) * 0.2) return null;
      return { tone: rand.pick([[15, 45, 42], [22, 50, 50], [10, 40, 34]]), len: rand.range(24, 50), width: rand.range(8, 13),
               angle: rand.range(-0.4, 0.4), alpha: 0.9 };
    });
    for (var m = 0; m < 9; m++) {
      var mx = rand.range(W * 0.02, W * 0.3), my = rand.range(z.bottom - z.open * 0.12, H - 20), mr = rand.range(12, 22) * sc;
      for (var k = 0; k < 10; k++) {
        var a = k / 10 * Math.PI * 2;
        stroke(ctx, mx + Math.cos(a) * mr * 0.6, my + Math.sin(a) * mr * 0.6, mr * 0.7, a, mr * 0.35, hsl(vary(rand, [28, 90, 55], 4, 6, 6), 0.95), 0);
      }
      disc(ctx, mx, my, mr * 0.3, '#a24f1c');
    }
    // Leaves, back to front.
    var leaves = [];
    for (var l = 0; l < Math.round(120 * W / 1080); l++) {
      var lx = rand.range(-20, W + 20);
      if (lx < W * 0.3 && rand() < 0.6) continue;  // leave the earth open on the left
      leaves.push({ x: lx, y: rand.range(z.bottom, H + 40), len: rand.range(0.45, 0.95) * z.open, lean: rand.range(-0.45, 0.45), w: rand.range(10, 18) * sc });
    }
    leaves.sort(function (a, b) { return a.y - b.y; }).forEach(function (lf) { blade(ctx, rand, lf.x, lf.y, lf.len, lf.lean, lf.w); });
    // Flowers on their stems; one white among the blue.
    var flowers = [], count = Math.round(22 * W / 1080);
    for (var f = 0; f < count; f++) {
      var depth = rand(), fy = bed + z.open * (0.06 + depth * 0.66);
      flowers.push({ x: rand.range(W * 0.1, W * 0.98), y: fy, r: (40 + depth * 34) * sc });
    }
    flowers.push({ x: W * 0.64, y: bed + z.open * 0.4, r: 56 * sc, white: true });
    flowers.sort(function (a, b) { return a.y - b.y; }).forEach(function (fl) {
      ctx.strokeStyle = hsl(vary(rand, [140, 35, 32], 6, 6, 6), 0.95);
      ctx.lineWidth = 6 * sc;
      ctx.beginPath();
      ctx.moveTo(fl.x, fl.y);
      ctx.quadraticCurveTo(fl.x + rand.range(-20, 20), (fl.y + H) / 2, fl.x + rand.range(-30, 30), H + 20);
      ctx.stroke();
      iris(ctx, rand, fl.x, fl.y, fl.r, fl.white);
    });
    signature(ctx, opts, W, z);
  }

  // Page 8: a café terrace under a starry sky, after Van Gogh. One star for each
  // connected call.
  function quadPath(ctx, points) {
    ctx.beginPath();
    points.forEach(function (p, i) { if (i) ctx.lineTo(p[0], p[1]); else ctx.moveTo(p[0], p[1]); });
    ctx.closePath();
  }
  function cafe(canvas, opts) {
    var ctx = canvas.getContext('2d'), W = canvas.width, H = canvas.height, rand = random(seedOf('cafe' + opts.key));
    var z = zone(opts, W, H), o = z.open, vp = { x: W * 0.64, y: z.top + o * 0.5 }, back = vp.x - 70;
    ctx.fillStyle = '#1c2a5e';
    ctx.fillRect(0, 0, W, H);
    dabs(ctx, rand, per(W, vp.y, 2600), -30, 0, W + 30, vp.y, function () {
      return { tone: rand.pick([[225, 55, 28], [220, 50, 36], [230, 45, 22], [215, 45, 42]]), len: rand.range(30, 60),
               width: rand.range(8, 13), angle: rand.range(-0.6, 0.6), alpha: 0.8, bend: 0.3 };
    });
    // Sky shows in a wedge between the café's roofline and the houses opposite.
    function leftTop(x) { return z.top - o * 0.15 + o * 0.41 * (x + 20) / (back + 20); }
    function rightTop(x) { return z.top + o * 0.06 + (o * 0.28) * (W + 20 - x) / (W + 20 - vp.x - 40); }
    function skyBottom(x) { return x < back ? leftTop(x) : x > vp.x + 40 ? rightTop(x) : vp.y - o * 0.14; }
    // One star per connected call, staggered in columns so every one of them shows.
    var count = opts.calls || 9, x0 = W * 0.36, x1 = W * 0.97, cell = (x1 - x0) / count, r = clamp(Math.min(o * 0.022, cell * 0.32), 9, 22);
    for (var s = 0; s < count; s++) {
      var sx = x0 + (s + rand.range(0.25, 0.75)) * cell, lo = z.top + r * 2, hi = Math.max(lo, skyBottom(sx) - r * 2);
      var sy = lo + (hi - lo) * (s % 2 ? rand.range(0.5, 1) : rand.range(0, 0.45));
      disc(ctx, sx, sy, r * 2.4, 'rgba(240, 230, 160, 0.12)');
      for (var k = 0; k < 8; k++) {
        var a = k / 8 * Math.PI * 2 + rand.range(-0.2, 0.2);
        stroke(ctx, sx + Math.cos(a) * r * 0.9, sy + Math.sin(a) * r * 0.9, r * 0.9, a, r * 0.38, 'rgba(250, 240, 190, 0.92)', 0);
      }
      disc(ctx, sx, sy, r * 0.6, '#fffbe6');
    }
    // Houses on the right, receding to the end of the street.
    var right = [[W + 20, z.top + o * 0.06], [vp.x + 40, vp.y - o * 0.16], [vp.x + 40, vp.y + o * 0.04], [W + 20, H]];
    quadPath(ctx, right);
    ctx.fillStyle = '#2c2f55';
    ctx.fill();
    ctx.save();
    quadPath(ctx, right);
    ctx.clip();
    dabs(ctx, rand, per(W, H - z.top, 900), vp.x, z.top, W + 30, H, function () {
      return { tone: rand.pick([[235, 28, 24], [250, 22, 30], [225, 30, 20]]), len: rand.range(30, 60), width: rand.range(8, 12),
               angle: Math.PI / 2 + rand.range(-0.2, 0.2), alpha: 0.8 };
    });
    for (var c = 0; c < 4; c++) {  // windows, some lit
      var t0 = 0.12 + c * 0.22, t1 = t0 + 0.08;
      [0.25, 0.55].forEach(function (row) {
        function at(t, v) {
          var x = W + 20 + (vp.x + 40 - W - 20) * t;
          var top = right[0][1] + (right[1][1] - right[0][1]) * t, bottom = right[3][1] + (right[2][1] - right[3][1]) * t;
          return [x, top + (bottom - top) * v];
        }
        quadPath(ctx, [at(t0, row), at(t1, row), at(t1, row + 0.12), at(t0, row + 0.12)]);
        ctx.fillStyle = rand() < 0.45 ? 'rgba(240, 190, 90, 0.9)' : 'rgba(60, 80, 130, 0.9)';
        ctx.fill();
      });
    }
    ctx.restore();
    // The café: a dark upper storey, the yellow awning, the lit wall and terrace.
    var awningTop = [[-20, z.top + o * 0.1], [back, vp.y - o * 0.12]], awningLow = [[-20, z.top + o * 0.4], [back, vp.y - o * 0.02]];
    var floorLine = [[-20, z.bottom - o * 0.1], [back, vp.y + o * 0.05]];
    quadPath(ctx, [[-20, z.top - o * 0.15], [back, vp.y - o * 0.24], awningTop[1], awningTop[0]]);
    ctx.fillStyle = '#26305c';
    ctx.fill();
    for (var wI = 0; wI < 3; wI++) {  // shuttered windows upstairs
      var wt = 0.15 + wI * 0.28, wx = -20 + (back + 20) * wt, wy = leftTop(wx) + (awningTop[0][1] + (awningTop[1][1] - awningTop[0][1]) * wt - leftTop(wx)) * 0.3;
      ctx.fillStyle = 'rgba(70, 90, 140, 0.9)';
      ctx.fillRect(wx, wy, (1.1 - wt) * o * 0.07, (1.1 - wt) * o * 0.1);
    }
    quadPath(ctx, [[back - 10, vp.y - o * 0.14], [vp.x + 44, vp.y - o * 0.15], [vp.x + 44, vp.y + o * 0.05], [back - 10, vp.y + o * 0.05]]);
    ctx.fillStyle = '#2a2d52';  // the far end of the street
    ctx.fill();
    disc(ctx, (back + vp.x) / 2, vp.y - o * 0.04, Math.max(4, o * 0.008), 'rgba(250, 210, 120, 0.9)');
    quadPath(ctx, [awningLow[0], awningLow[1], floorLine[1], floorLine[0]]);
    ctx.fillStyle = '#e0a640';
    ctx.fill();
    quadPath(ctx, [awningTop[0], awningTop[1], awningLow[1], awningLow[0]]);
    ctx.fillStyle = '#f2cf4a';
    ctx.fill();
    ctx.save();
    ctx.clip();
    dabs(ctx, rand, per(W, o * 0.4, 900), -20, z.top, back, vp.y, function () {
      return { tone: rand.pick([[48, 92, 60], [42, 90, 54], [52, 90, 70]]), len: rand.range(30, 70), width: rand.range(8, 13),
               angle: Math.atan2(vp.y - z.top - o * 0.25, back) + rand.range(-0.1, 0.1), alpha: 0.8 };
    });
    ctx.restore();
    ctx.strokeStyle = 'rgba(120, 70, 20, 0.85)';  // the scalloped edge of the awning
    ctx.lineWidth = 5;
    ctx.beginPath();
    for (var e = 0; e <= 14; e++) {
      var et = e / 14, ex = awningLow[0][0] + (back - awningLow[0][0]) * et, ey = awningLow[0][1] + (awningLow[1][1] - awningLow[0][1]) * et;
      if (e) ctx.quadraticCurveTo(ex - (back + 20) / 28, ey + 18 * (1 - et * 0.6), ex, ey); else ctx.moveTo(ex, ey);
    }
    ctx.stroke();
    var glow = ctx.createRadialGradient(W * 0.12, z.top + o * 0.42, 4, W * 0.12, z.top + o * 0.42, o * 0.35);  // the lamp
    glow.addColorStop(0, 'rgba(255, 245, 180, 0.95)');
    glow.addColorStop(1, 'rgba(255, 220, 120, 0)');
    ctx.fillStyle = glow;
    ctx.fillRect(0, z.top, W * 0.6, o);
    // The terrace floor in lamplight, then the cobbled street.
    var terrace = [floorLine[0], floorLine[1], [back + 30, vp.y + o * 0.06], [W * 0.46, H + 20], [-20, H + 20]];
    quadPath(ctx, terrace);
    ctx.fillStyle = '#d99a48';
    ctx.fill();
    quadPath(ctx, [[back + 30, vp.y + o * 0.06], [vp.x + 40, vp.y + o * 0.04], [W + 20, H + 20], [W * 0.46, H + 20]]);
    ctx.fillStyle = '#3b4a7a';
    ctx.fill();
    dabs(ctx, rand, per(W, H - vp.y, 2600), -20, vp.y, W + 20, H + 20, function (x, y) {
      var depth = clamp((y - vp.y) / Math.max(1, z.bottom - vp.y), 0.05, 1.4), onTerrace = x < W * 0.46 - (H - y) * ((W * 0.46 - back - 30) / Math.max(1, H - vp.y));
      if (y < vp.y + o * 0.05) return null;
      return { tone: onTerrace ? rand.pick([[36, 70, 60], [30, 60, 52], [44, 80, 66]])
                               : rand.pick([[225, 30, 45], [250, 25, 55], [200, 30, 50], [40, 60, 60], [330, 25, 55]]),
               len: rand.range(10, 22) * (0.4 + depth), width: rand.range(6, 10) * (0.4 + depth), angle: rand.range(-0.3, 0.3), alpha: 0.85, bend: 0.4 };
    });
    // Round tables with their shadows.
    for (var tI = 0; tI < 6; tI++) {
      var tt = 0.25 + tI * 0.13, tx = -20 + (back - 10) * tt * 0.85 + rand.range(-10, 10);
      var ty = floorLine[0][1] + (floorLine[1][1] - floorLine[0][1]) * tt + o * 0.06 * (1 - tt) + rand.range(0, o * 0.05);
      var tr = (1.2 - tt) * clamp(o * 0.06, 22, 54);
      ctx.strokeStyle = 'rgba(60, 40, 30, 0.85)';
      ctx.lineWidth = Math.max(3, tr * 0.12);
      ctx.beginPath();
      ctx.moveTo(tx, ty);
      ctx.lineTo(tx, ty + tr * 1.3);
      ctx.stroke();
      ctx.beginPath();
      ctx.ellipse(tx, ty, tr, tr * 0.35, 0, 0, Math.PI * 2);
      ctx.fillStyle = '#f3e6b8';
      ctx.fill();
      ctx.stroke();
    }
    signature(ctx, opts, W, z);
  }

  var painters = { cover: almondBlossom, sunrise: sunrise, sunflowers: sunflowers, haystacks: haystacks, starry: starry,
                   scream: scream, irises: irises, cafe: cafe, pond: pond, poster: poster };

  window.SakiAnnualArt = {
    paint: function (canvas, opts) {
      var painter = painters[canvas.getAttribute('data-art')];
      if (!painter || canvas.getAttribute('data-painted')) return;
      canvas.setAttribute('data-painted', '1');
      painter(canvas, opts);
    }
  };
})();

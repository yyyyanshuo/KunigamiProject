/* Annual report: turn one page into an image, 1080 pixels wide, with no third-party library.
 *
 * The painting is copied straight from its canvas. The text and cards on top are cloned
 * with their computed styles, wrapped in an SVG <foreignObject> and drawn over the
 * painting, so the image matches what the screen shows. Images inside the page (avatars,
 * stickers) are embedded as data URLs; one that cannot be read falls back to the default
 * avatar or is left out.
 *
 * window.SakiAnnualExport.capture(section, { footer }) -> Promise<Blob> (JPEG)
 */
(function () {
  var WIDTH = 1080;
  var XHTML = 'http://www.w3.org/1999/xhtml';
  var defaults = {};   // tag name -> computed style of a bare element, from an unstyled frame
  var sandbox = null;

  function bareStyle(tag) {
    if (defaults[tag]) return defaults[tag];
    if (!sandbox) {
      sandbox = document.createElement('iframe');
      sandbox.setAttribute('aria-hidden', 'true');
      sandbox.tabIndex = -1;
      sandbox.style.cssText = 'position:fixed;left:-9999px;top:0;width:10px;height:10px;border:0;visibility:hidden;';
      document.body.appendChild(sandbox);
    }
    var doc = sandbox.contentDocument, el = doc.createElement(tag);
    doc.body.appendChild(el);
    var cs = sandbox.contentWindow.getComputedStyle(el), copy = {};
    for (var i = 0; i < cs.length; i++) copy[cs[i]] = cs.getPropertyValue(cs[i]);
    doc.body.removeChild(el);
    defaults[tag] = copy;
    return copy;
  }

  // Copy the computed style onto the clone. A property is left out only when it equals both
  // the element's default and its parent's value, so leaving it out cannot change anything.
  function inline(source, target, parentStyle) {
    var cs = getComputedStyle(source), bare = bareStyle(source.tagName.toLowerCase()), text = [];
    for (var i = 0; i < cs.length; i++) {
      var prop = cs[i];
      if (prop.charAt(0) === '-' && prop.charAt(1) === '-') continue;  // custom properties are already resolved
      var value = cs.getPropertyValue(prop);
      if (parentStyle && value === bare[prop] && value === parentStyle.getPropertyValue(prop)) continue;
      text.push(prop + ':' + value);
    }
    target.setAttribute('style', text.join(';'));
    var from = source.children, to = target.children;
    for (var j = 0; j < from.length && j < to.length; j++) inline(from[j], to[j], cs);
  }

  function readAsDataURL(blob) {
    return new Promise(function (resolve, reject) {
      var reader = new FileReader();
      reader.onload = function () { resolve(reader.result); };
      reader.onerror = reject;
      reader.readAsDataURL(blob);
    });
  }
  var embedded = {};  // url -> Promise<data URL or ''>
  function embed(url) {
    if (!url || url.indexOf('data:') === 0) return Promise.resolve(url || '');
    if (!embedded[url]) {
      var sameOrigin = new URL(url, location.href).origin === location.origin;
      embedded[url] = fetch(url, { mode: 'cors', credentials: sameOrigin ? 'same-origin' : 'omit' })
        .then(function (res) { if (!res.ok) throw new Error(res.status); return res.blob(); })
        .then(readAsDataURL)
        .catch(function () { delete embedded[url]; return ''; });
    }
    return embedded[url];
  }

  function embedImages(source, clone) {
    var from = source.querySelectorAll('img'), to = clone.querySelectorAll('img');
    return Promise.all(Array.prototype.map.call(to, function (img, i) {
      var url = from[i] && (from[i].currentSrc || from[i].src);
      img.removeAttribute('srcset');
      return embed(url).then(function (data) {
        if (data) { img.setAttribute('src', data); return; }
        if (/\bavatar\b/.test(img.className)) {
          return embed('/static/default_avatar.png').then(function (fallback) {
            if (fallback) img.setAttribute('src', fallback); else img.style.visibility = 'hidden';
          });
        }
        img.style.visibility = 'hidden';
      });
    }));
  }

  function loadImage(url) {
    return new Promise(function (resolve, reject) {
      var img = new Image();
      img.onload = function () {
        if (img.decode) img.decode().then(function () { resolve(img); }, function () { resolve(img); });
        else resolve(img);
      };
      img.onerror = function () { reject(new Error('overlay')); };
      img.src = url;
    });
  }

  // Like object-fit: cover, which is how the backdrop canvas is shown on screen.
  function drawCover(ctx, image, W, H) {
    var iw = image.width, ih = image.height, scale = Math.max(W / iw, H / ih);
    var sw = W / scale, sh = H / scale;
    ctx.drawImage(image, (iw - sw) / 2, (ih - sh) / 2, sw, sh, 0, 0, W, H);
  }

  // A brand line where the page buttons sit on screen.
  function footer(section, text) {
    var pad = parseFloat(getComputedStyle(section).paddingBottom) || 84;
    var font = getComputedStyle(document.getElementById('ar-counter') || section).fontFamily.replace(/"/g, "'");
    var box = document.createElement('div'), label = document.createElement('span');
    box.setAttribute('style', 'position:absolute;left:0;right:0;bottom:' + Math.max(18, pad / 2 - 14) + 'px;z-index:3;text-align:center;margin:0;');
    label.setAttribute('style', 'display:inline-block;padding:5px 14px;border-radius:999px;background:rgba(255,253,248,.84);' +
      'color:#2c2824;font-size:12px;line-height:1.5;letter-spacing:.16em;font-family:' + font + ';');
    label.textContent = text;
    box.appendChild(label);
    return box;
  }

  var safari = /^((?!chrome|chromium|android|crios|fxios).)*safari/i.test(navigator.userAgent);

  function capture(section, options) {
    options = options || {};
    var w = section.clientWidth, h = section.clientHeight;
    if (!w || !h) return Promise.reject(new Error('hidden'));
    var W = WIDTH, H = Math.round(WIDTH * h / w);
    var backdrop = section.querySelector('canvas.backdrop');

    var clone = section.cloneNode(true);
    inline(section, clone, null);
    // The page as it stands: no fade, no scroll position, no scrollbar.
    clone.style.position = 'absolute';
    clone.style.left = '0'; clone.style.top = '0'; clone.style.right = 'auto'; clone.style.bottom = 'auto';
    clone.style.width = w + 'px'; clone.style.height = h + 'px';
    clone.style.opacity = '1'; clone.style.transform = 'none'; clone.style.transition = 'none'; clone.style.overflow = 'hidden';

    // Pictures first, while the clone's <img> list still lines up with the page's.
    return embedImages(section, clone).then(function () {
      // The painting goes in as a picture too, so the frosted cards have something to blur.
      var paintingCopy = clone.querySelector('canvas.backdrop');
      if (paintingCopy) {
        var data = '';
        try { data = backdrop.toDataURL('image/jpeg', 0.9); } catch (e) { /* it is drawn underneath anyway */ }
        if (data) {
          var picture = document.createElement('img');
          picture.setAttribute('style', (paintingCopy.getAttribute('style') || '') + ';object-fit:cover');
          picture.setAttribute('src', data);
          paintingCopy.parentNode.replaceChild(picture, paintingCopy);
        } else paintingCopy.parentNode.removeChild(paintingCopy);
      }
      if (options.footer) clone.appendChild(footer(section, options.footer));

      var wrapper = document.createElementNS(XHTML, 'div');
      wrapper.setAttribute('style', 'position:relative;width:' + w + 'px;height:' + h + 'px;overflow:hidden;margin:0;');
      wrapper.appendChild(clone);
      var markup = new XMLSerializer().serializeToString(wrapper);
      var svg = '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + w + ' ' + h + '">' +
        '<foreignObject x="0" y="0" width="' + w + '" height="' + h + '">' + markup + '</foreignObject></svg>';
      return loadImage('data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg));
    }).then(function (overlay) {
      var canvas = document.createElement('canvas');
      canvas.width = W; canvas.height = H;
      var ctx = canvas.getContext('2d');
      function compose() {
        ctx.fillStyle = '#f4eee3';
        ctx.fillRect(0, 0, W, H);
        if (backdrop && backdrop.width) drawCover(ctx, backdrop, W, H);
        ctx.drawImage(overlay, 0, 0, W, H);
      }
      compose();
      // Safari can leave pictures inside the overlay blank on its first draw.
      var ready = safari ? new Promise(function (r) { setTimeout(function () { compose(); r(); }, 120); }) : Promise.resolve();
      return ready.then(function () {
        return new Promise(function (resolve, reject) {
          try {
            canvas.toBlob(function (blob) { blob ? resolve(blob) : reject(new Error('empty')); }, 'image/jpeg', 0.92);
          } catch (e) { reject(e); }  // a browser that refuses to export the drawing
        });
      });
    });
  }

  window.SakiAnnualExport = { capture: capture };
})();

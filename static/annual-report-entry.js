/* Site-wide floating entry to the annual report.
 * Drag to move; it snaps to the nearest side and remembers its place so it can
 * be kept out of the way of chat input. A tap without dragging opens the report.
 */
(function () {
  var script = document.currentScript;
  if (!script || window.__sakiAnnualEntry) return;
  window.__sakiAnnualEntry = true;
  var url = script.dataset.url || '/annual-report';
  var label = script.dataset.label || 'Year in Review';
  var year = script.dataset.year || '';
  var KEY = 'saki-annual-entry-pos';

  function mount() {
    var style = document.createElement('style');
    style.textContent =
      '.saki-annual-entry{position:fixed;z-index:950;width:54px;height:54px;border-radius:50%;' +
      'display:flex;flex-direction:column;align-items:center;justify-content:center;gap:1px;' +
      'background:linear-gradient(145deg,var(--primary-light,#ffc4d6),var(--primary-color,#e88ca5));' +
      'color:#fff;text-decoration:none;box-shadow:0 6px 18px rgba(0,0,0,.18);touch-action:none;' +
      'user-select:none;-webkit-user-select:none;-webkit-tap-highlight-color:transparent;' +
      'font:600 11px/1 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;transition:left .2s,right .2s}' +
      '.saki-annual-entry.dragging{transition:none;opacity:.85}' +
      '.saki-annual-entry svg{width:22px;height:22px}' +
      '@media (prefers-reduced-motion:no-preference){.saki-annual-entry svg{animation:sakiAnnualPulse 2.8s ease-in-out infinite}}' +
      '@keyframes sakiAnnualPulse{0%,100%{transform:scale(1)}50%{transform:scale(1.12)}}';
    document.head.appendChild(style);

    var button = document.createElement('a');
    button.className = 'saki-annual-entry';
    button.href = url;
    button.setAttribute('aria-label', label);
    button.title = label;
    button.innerHTML =
      '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">' +
      '<path d="M12 2l2.2 6.1L20 9l-4.6 4 1.4 6.4L12 16.3 7.2 19.4 8.6 13 4 9l5.8-.9z"/></svg>' +
      '<span>' + String(year).replace(/[^0-9]/g, '') + '</span>';
    document.body.appendChild(button);

    var saved = {};
    try { saved = JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (e) { saved = {}; }
    var side = saved.side === 'left' ? 'left' : 'right';
    var ratio = typeof saved.top === 'number' ? saved.top : 0.62;

    function clampTop(px) {
      return Math.min(Math.max(px, 64), window.innerHeight - 54 - 72);
    }
    function place() {
      button.style.top = clampTop(ratio * window.innerHeight) + 'px';
      button.style.left = side === 'left' ? 'calc(10px + env(safe-area-inset-left, 0px))' : 'auto';
      button.style.right = side === 'right' ? 'calc(10px + env(safe-area-inset-right, 0px))' : 'auto';
    }
    place();
    window.addEventListener('resize', place);

    var start = null, moved = false;
    button.addEventListener('pointerdown', function (event) {
      start = { x: event.clientX, y: event.clientY, top: button.getBoundingClientRect().top };
      moved = false;
      button.setPointerCapture(event.pointerId);
    });
    button.addEventListener('pointermove', function (event) {
      if (!start) return;
      var dx = event.clientX - start.x, dy = event.clientY - start.y;
      if (!moved && Math.abs(dx) + Math.abs(dy) < 8) return;
      moved = true;
      button.classList.add('dragging');
      button.style.right = 'auto';
      button.style.left = Math.min(Math.max(event.clientX - 27, 0), window.innerWidth - 54) + 'px';
      button.style.top = clampTop(start.top + dy) + 'px';
    });
    function finish(event) {
      if (!start) return;
      start = null;
      button.classList.remove('dragging');
      if (!moved) return;
      var rect = button.getBoundingClientRect();
      side = rect.left + rect.width / 2 < window.innerWidth / 2 ? 'left' : 'right';
      ratio = rect.top / window.innerHeight;
      try { localStorage.setItem(KEY, JSON.stringify({ side: side, top: ratio })); } catch (e) {}
      place();
    }
    button.addEventListener('pointerup', finish);
    button.addEventListener('pointercancel', finish);
    button.addEventListener('click', function (event) {
      if (moved) { event.preventDefault(); moved = false; }
    });
  }

  if (document.body) mount();
  else document.addEventListener('DOMContentLoaded', mount);
})();

(function(global) {
  'use strict';
  function attach(panel) {
    const grid = panel.querySelector('.more-panel-inner');
    const update = () => panel.style.setProperty('--more-panel-height', Math.ceil(grid.getBoundingClientRect().height) + 'px');
    const observer = new ResizeObserver(update);
    observer.observe(grid); update();
  }
  global.SakiMorePanelLayout = Object.freeze({attach});
})(window);

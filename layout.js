/* 횟수권 A vs B — 데스크톱(>=1024px) 2단 실시간 레이아웃 보조 스크립트.
   계산 로직(app.js)은 그대로 두고, 공개 API(window.PassCalc)만 호출해
   왼쪽 입력값이 바뀔 때마다 오른쪽 sticky 결과 패널을 즉시 보여 준다.
   모바일(<1024px)에서는 기존 2스텝 흐름을 그대로 유지한다. */
(function () {
  'use strict';
  var MQ = '(min-width: 1024px)';
  var timer = 0;
  var bootTries = 0;

  function isDesktop() {
    return !!(window.matchMedia && window.matchMedia(MQ).matches);
  }

  function sync() {
    var P = window.PassCalc;
    if (!P) return;
    if (isDesktop()) {
      if (typeof P.desktopLive === 'function') P.desktopLive();
    } else if (typeof P.restoreStep === 'function') {
      P.restoreStep();
    }
  }

  function queue() {
    clearTimeout(timer);
    timer = setTimeout(sync, 0);
  }

  function waitReady() {
    var P = window.PassCalc;
    if (P && document.documentElement.classList.contains('ready')) { sync(); return; }
    if (++bootTries > 400) return;
    setTimeout(waitReady, 25);
  }

  document.addEventListener('input', queue);
  document.addEventListener('change', queue);
  document.addEventListener('click', queue);
  window.addEventListener('popstate', queue);

  var mq = window.matchMedia ? window.matchMedia(MQ) : null;
  if (mq) {
    if (mq.addEventListener) mq.addEventListener('change', queue);
    else if (mq.addListener) mq.addListener(queue);
  }

  waitReady();
})();

/* 결과 줄 아래에 횟수권 도장 칸을 그린다. 계산하지 않고 화면에 표시된 횟수만 읽는다. */
(function () {
  'use strict';
  var MAX = 60; /* shortcut: 60회를 넘으면 칸을 그리지 않는다, 더 큰 횟수권을 다루게 되면 묶음 표시로 바꾼다 */

  function read(id) {
    var m = document.getElementById(id).textContent.replace(/,/g, '').match(/\d+/);
    return m ? Number(m[0]) : null;
  }

  function draw(key) {
    var row = document.getElementById('card' + key);
    var box = row.querySelector('.punches');
    if (!box) {
      box = document.createElement('span');
      box.setAttribute('aria-hidden', 'true');
      row.appendChild(box);
    }
    var used = read('usable' + key);
    var lost = read('wasted' + key);
    var total = used + lost;
    box.hidden = used === null || lost === null || total < 1 || total > MAX;
    box.className = 'punches' + (total > 20 ? ' many' : '');
    box.textContent = '';
    for (var i = 0; !box.hidden && i < total; i++) {
      var dot = document.createElement('i');
      if (i >= used) dot.className = 'lost';
      box.appendChild(dot);
    }
  }

  ['A', 'B'].forEach(function (key) {
    ['usable', 'wasted'].forEach(function (name) {
      new MutationObserver(function () { draw(key); })
        .observe(document.getElementById(name + key), { childList: true, characterData: true, subtree: true });
    });
    draw(key);
  });
})();

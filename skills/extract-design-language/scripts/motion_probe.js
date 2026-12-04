// motion_probe.js: measure what an element actually does, frame by frame, inside a loaded page.
// Use it for motion that code does not declare in one place: JavaScript-driven animation, animation libraries,
// counters, and to confirm that a declared CSS curve is the one that really runs.
// Paste the whole file into the browser tool's JavaScript runner once (it defines two functions), then:
//
//   await __dlSample('.hero h1', 1500)
//       sample that element for 1500 ms starting now
//   await __dlSample('.hero h1', 1500, () => document.querySelector('.next').click())
//       start sampling, then run the trigger (a click, a class change, location.hash = ...), so frame 0 is before the move
//   __dlAnimations('.hero h1')        (or no argument, for the whole page)
//       CSS and Web Animations running or pending on it: exact keyframes, duration, delay, easing. No sampling needed.
//
// __dlSample returns { rows: [[t_ms, opacity, translateX, translateY, scale, x, y, width, height, number], ...], args: {...} }.
// `number` is the element's text read as a number (for counters). `args` holds each changing column as a ready-made
// argument string for:  dl fit <values> --times <times> --declared "cubic-bezier(...)" --dur <ms>
// The result also stays on window.__dlm. Nothing is sent anywhere.
// A tab or pane that is hidden gets no animation frames and slows its timers: keep the page visible while sampling.
(() => {
  const r2 = v => Math.round(v * 100) / 100;
  window.__dlSample = (selector, ms = 1500, trigger) => new Promise((resolve, reject) => {
    const el = typeof selector === 'string' ? document.querySelector(selector) : selector;
    if (!el) return reject(new Error('no element matches ' + selector));
    const rows = [], t0 = performance.now(), hidden = document.hidden;
    const read = () => {
      const cs = getComputedStyle(el), m = new DOMMatrixReadOnly(cs.transform === 'none' ? '' : cs.transform), b = el.getBoundingClientRect();
      const num = parseFloat((el.textContent || '').replace(/[^\d.-]/g, ''));
      rows.push([r2(performance.now() - t0), r2(+cs.opacity), r2(m.m41), r2(m.m42), r2(Math.hypot(m.a, m.b)), r2(b.x), r2(b.y), r2(b.width), r2(b.height), isNaN(num) ? null : num]);
    };
    const done = () => {
      const names = ['t', 'opacity', 'translateX', 'translateY', 'scale', 'x', 'y', 'width', 'height', 'number'], args = { times: rows.map(r => r[0]).join(' ') };
      names.forEach((n, i) => { if (i && new Set(rows.map(r => r[i])).size > 2) args[n] = rows.map(r => r[i]).join(' '); });
      const out = { selector: String(selector), frames: rows.length, ms: r2(performance.now() - t0), meanFrameMs: r2((performance.now() - t0) / Math.max(1, rows.length - 1)),
        warning: hidden ? 'the page was hidden: frames were sampled on a timer and animations may have been paused. Make the page visible and sample again.'
          : (performance.now() - t0) / Math.max(1, rows.length - 1) > 34 ? 'frames arrived unevenly (the page was throttled or busy). The times are still right, so pass them with --times; sample again for more points.' : undefined,
        columns: names, rows, args };
      window.__dlm = out; resolve(out);
    };
    const tick = () => { read(); if (performance.now() - t0 >= ms) return done(); hidden ? setTimeout(tick, 16) : requestAnimationFrame(tick); };
    read();
    if (trigger) trigger();
    hidden ? setTimeout(tick, 16) : requestAnimationFrame(tick);
  });
  window.__dlAnimations = selector => {
    const scope = selector ? [...document.querySelectorAll(selector)] : null;
    return document.getAnimations().filter(a => !scope || scope.some(el => el === a.effect?.target || el.contains(a.effect?.target))).slice(0, 60).map(a => {
      const tm = a.effect?.getTiming() || {}, tg = a.effect?.target;
      return { on: tg ? tg.tagName.toLowerCase() + (tg.className && typeof tg.className === 'string' ? '.' + tg.className.trim().split(/\s+/).join('.') : '') : null,
        name: a.animationName || a.transitionProperty || a.id || 'animation', duration: tm.duration, delay: tm.delay, easing: tm.easing, iterations: tm.iterations, fill: tm.fill,
        state: a.playState, keyframes: (a.effect?.getKeyframes?.() || []).map(k => { const { offset, easing, composite, computedOffset, ...props } = k; return { offset: computedOffset, easing, ...props }; }) };
    });
  };
  return 'ready: __dlSample(selector, ms, trigger) and __dlAnimations(selector)';
})()

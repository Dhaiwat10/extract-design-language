// site_probe.js: run inside a loaded page (a browser tool's "run JavaScript", or the devtools console).
// It reads what the page actually computes: colours, type, spacing, shape, motion, breakpoints, states, components.
// Nothing is sent anywhere. The result is returned and also kept on window.__dl, so if a tool cuts the
// output short you can read one section at a time: JSON.stringify(window.__dl.type)
// fontFaces lists @font-face rules the page can read; fonts from another origin's stylesheet show only in loadedFaces.
(() => {
  const CAP = 30, MAX_EL = 6000;
  const T = () => { const m = new Map(); return {
    add(k, w = 1, ex) { if (k == null || k === '' ) return; const e = m.get(k) || { n: 0 }; e.n += w; if (ex && !e.ex) e.ex = ex; m.set(k, e); },
    top(n = CAP) { return [...m].sort((a, b) => b[1].n - a[1].n).slice(0, n).map(([k, e]) => e.ex ? [k, Math.round(e.n), e.ex] : [k, Math.round(e.n)]); } }; };
  const cut = (s, n = 140) => (s = String(s).replace(/\s+/g, ' ').trim()).length > n ? s.slice(0, n) + '…' : s;
  const clear = c => !c || c === 'transparent' || /rgba?\([^)]*,\s*0\)$/.test(c) || /\/\s*0\)$/.test(c);
  const fam = f => f.split(',')[0].replace(/["']/g, '').trim();
  const t = { text: T(), bg: T(), bgArea: T(), border: T(), gradient: T(), type: T(), family: T(), space: T(), gap: T(), radius: T(), shadow: T(), textShadow: T(),
    borderW: T(), transition: T(), duration: T(), easing: T(), animation: T(), maxWidth: T(), grid: T(), effects: T(), opacity: T(), button: T(), input: T(), link: T(), heading: T() };
  const els = [...document.querySelectorAll('body, body *')].slice(0, MAX_EL);
  let seen = 0;
  for (const el of els) {
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height) continue;
    const cs = getComputedStyle(el);
    if (cs.visibility === 'hidden' || cs.display === 'none') continue;
    seen++;
    const tag = el.tagName.toLowerCase();
    const own = [...el.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join(' ').trim();
    if (own) {
      t.text.add(cs.color, 1, tag);
      t.family.add(fam(cs.fontFamily));
      const extra = [cs.textTransform !== 'none' && cs.textTransform, cs.fontStretch !== '100%' && cs.fontStretch !== 'normal' && 'stretch ' + cs.fontStretch,
        cs.fontVariationSettings !== 'normal' && cs.fontVariationSettings, cs.fontFeatureSettings !== 'normal' && cs.fontFeatureSettings, cs.fontStyle !== 'normal' && cs.fontStyle, cs.fontSizeAdjust && cs.fontSizeAdjust !== 'none' && 'size-adjust ' + cs.fontSizeAdjust].filter(Boolean).join(' ');
      t.type.add(`${fam(cs.fontFamily)} | ${cs.fontSize}/${cs.lineHeight} | ${cs.fontWeight} | ls ${cs.letterSpacing}${extra ? ' | ' + extra : ''}`, 1, `${tag}: ${cut(own, 40)}`);
      if (cs.textShadow !== 'none') t.textShadow.add(cut(cs.textShadow));
    }
    if (!clear(cs.backgroundColor)) { t.bg.add(cs.backgroundColor, 1, tag); t.bgArea.add(cs.backgroundColor, r.width * r.height / 1000); }
    if (cs.backgroundImage !== 'none' && /gradient/.test(cs.backgroundImage)) t.gradient.add(cut(cs.backgroundImage, 200));
    if (parseFloat(cs.borderTopWidth) > 0 && cs.borderTopStyle !== 'none' && !clear(cs.borderTopColor)) { t.border.add(cs.borderTopColor); t.borderW.add(cs.borderTopWidth); }
    if (cs.borderTopLeftRadius !== '0px') t.radius.add(cs.borderRadius, 1, `${tag} ${Math.round(r.width)}x${Math.round(r.height)}`);
    if (cs.boxShadow !== 'none') t.shadow.add(cut(cs.boxShadow, 200));
    for (const p of ['paddingTop', 'paddingRight', 'paddingBottom', 'paddingLeft', 'marginTop', 'marginBottom']) { const v = cs[p]; if (v !== '0px' && v !== 'auto' && !v.startsWith('-')) t.space.add(v); }
    for (const p of ['rowGap', 'columnGap']) { const v = cs[p]; if (v !== 'normal' && v !== '0px') t.gap.add(v); }
    if (cs.transitionDuration.split(',').some(d => parseFloat(d) > 0)) {
      t.transition.add(cut(`${cs.transitionProperty} | ${cs.transitionDuration} | ${cs.transitionTimingFunction}${/[1-9]/.test(cs.transitionDelay) ? ' | delay ' + cs.transitionDelay : ''}`, 220), 1, tag);
      cs.transitionDuration.split(',').forEach(d => parseFloat(d) > 0 && t.duration.add(d.trim()));
      (cs.transitionTimingFunction.match(/cubic-bezier\([^)]*\)|steps\([^)]*\)|linear\([^)]*\)|[a-z-]+/g) || []).forEach(e => t.easing.add(e));
    }
    if (cs.animationName !== 'none') {
      t.animation.add(cut(`${cs.animationName} | ${cs.animationDuration} | ${cs.animationTimingFunction} | x${cs.animationIterationCount}${/[1-9]/.test(cs.animationDelay) ? ' | delay ' + cs.animationDelay : ''}`, 220), 1, tag);
      cs.animationDuration.split(',').forEach(d => parseFloat(d) > 0 && t.duration.add(d.trim()));
      (cs.animationTimingFunction.match(/cubic-bezier\([^)]*\)|steps\([^)]*\)|linear\([^)]*\)|[a-z-]+/g) || []).forEach(e => t.easing.add(e));
    }
    if (cs.maxWidth !== 'none' && r.width > 300) t.maxWidth.add(cs.maxWidth);
    if (cs.display.includes('grid')) t.grid.add(cut(cs.gridTemplateColumns, 80));
    if (cs.backdropFilter && cs.backdropFilter !== 'none') t.effects.add('backdrop-filter: ' + cs.backdropFilter);
    if (cs.filter !== 'none') t.effects.add('filter: ' + cut(cs.filter, 80));
    if (cs.mixBlendMode !== 'normal') t.effects.add('mix-blend-mode: ' + cs.mixBlendMode);
    if (cs.opacity !== '1' && cs.opacity !== '0') t.opacity.add(cs.opacity);
    const sig = () => `h ${Math.round(r.height)} | pad ${cs.paddingTop} ${cs.paddingRight} | r ${cs.borderRadius} | bg ${clear(cs.backgroundColor) ? 'none' : cs.backgroundColor} | ${cs.color} | ${fam(cs.fontFamily)} ${cs.fontSize} ${cs.fontWeight}${parseFloat(cs.borderTopWidth) > 0 ? ' | border ' + cs.borderTopWidth + ' ' + cs.borderTopColor : ''}${cs.boxShadow !== 'none' ? ' | shadow' : ''}`;
    if (el.matches('button, [role=button], input[type=submit], input[type=button], a[class*=btn i], a[class*=button i]')) t.button.add(sig(), 1, cut(el.innerText || el.value || el.getAttribute('aria-label') || '', 30));
    else if (el.matches('input:not([type=hidden]):not([type=checkbox]):not([type=radio]), textarea, select')) t.input.add(sig(), 1, el.type || tag);
    else if (tag === 'a' && own) t.link.add(`${cs.color} | ${cs.textDecorationLine} | ${cs.fontWeight}`);
    if (/^h[1-6]$/.test(tag)) t.heading.add(`${tag} | ${fam(cs.fontFamily)} ${cs.fontSize}/${cs.lineHeight} ${cs.fontWeight} ls ${cs.letterSpacing} | ${cs.color}`, 1, cut(el.innerText, 40));
  }
  // Stylesheets: variables, breakpoints, keyframes, font faces, state rules. Cross-origin sheets cannot be read from the page.
  const vars = {}, media = T(), keyframes = [], faces = [], states = [], unreadable = [];
  const walk = rules => { for (const r of rules) {
    if (r.type === 1) {
      const sel = r.selectorText || '';
      for (const p of r.style) if (p.startsWith('--') && Object.keys(vars).length < 400) { const k = /^(:root|html|body)$/.test(sel.trim()) ? p : `${p} @ ${cut(sel, 40)}`; vars[k] = cut(r.style.getPropertyValue(p), 120); }
      if (/:(hover|focus|focus-visible|active|disabled)|\[aria-(selected|current|expanded|pressed)/.test(sel) && states.length < 60) states.push(cut(sel, 80) + ' { ' + cut(r.style.cssText, 200) + ' }');
    } else if (r.type === 4) { media.add(cut(r.conditionText || r.media.mediaText, 80)); walk(r.cssRules); }
    else if (r.type === 7) { if (keyframes.length < 40) keyframes.push(cut(r.cssText, 500)); }
    else if (r.type === 5) { if (faces.length < 60) faces.push(cut(['font-family', 'font-weight', 'font-style', 'font-stretch', 'unicode-range'].map(p => r.style.getPropertyValue(p)).filter(Boolean).join(' | ') + ' | ' + (r.style.getPropertyValue('src').match(/url\([^)]*\)/g) || []).map(u => u.split('/').pop().replace(/[")]/g, '')).join(', '), 220)); }
    else if (r.cssRules) walk(r.cssRules);
  } };
  for (const s of document.styleSheets) { try { walk(s.cssRules); } catch (e) { unreadable.push(s.href); } }
  const root = getComputedStyle(document.documentElement), body = getComputedStyle(document.body);
  const out = {
    meta: { url: location.origin + location.pathname, title: document.title, viewport: [innerWidth, innerHeight], dpr: devicePixelRatio, lang: document.documentElement.lang,
      rootFontSize: root.fontSize, bodyBg: body.backgroundColor, bodyColor: body.color, bodyFont: cut(body.fontFamily, 100), colorScheme: root.colorScheme,
      themeColor: document.querySelector('meta[name=theme-color]')?.content, elementsRead: seen, capped: els.length >= MAX_EL },
    colour: { text: t.text.top(), background: t.bg.top(), backgroundByArea: t.bgArea.top(12), border: t.border.top(12), gradients: t.gradient.top(10) },
    type: { families: t.family.top(10), styles: t.type.top(40), headings: t.heading.top(12), loadedFaces: [...new Set([...document.fonts].filter(f => f.status === 'loaded').map(f => `${f.family.replace(/["']/g, '')} ${f.weight} ${f.style}${f.stretch !== 'normal' ? ' ' + f.stretch : ''}`))].slice(0, 40), fontFaces: faces, textShadow: t.textShadow.top(6) },
    space: { paddingAndMargin: t.space.top(24), gap: t.gap.top(12), maxWidth: t.maxWidth.top(10), gridColumns: t.grid.top(10) },
    shape: { radius: t.radius.top(16), shadow: t.shadow.top(12), borderWidth: t.borderW.top(6), effects: t.effects.top(12), opacity: t.opacity.top(8) },
    motion: { transitions: t.transition.top(24), durations: t.duration.top(16), easings: t.easing.top(16), animations: t.animation.top(20), keyframes,
      runningNow: document.getAnimations().slice(0, 30).map(a => cut(`${a.animationName || a.transitionProperty || a.id || 'animation'} | ${a.effect?.getTiming().duration}ms | ${a.effect?.getTiming().easing} | ${a.playState}`, 120)) },
    components: { buttons: t.button.top(12), inputs: t.input.top(8), links: t.link.top(8) },
    states, breakpoints: media.top(20), variables: vars, unreadableStylesheets: unreadable,
  };
  window.__dl = out;
  return out;
})()

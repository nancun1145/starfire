// 星火 · 全局悬浮详卡系统（鼠标移入即显详情，让主界面卡片清爽少字、字号更大）
(function () {
  'use strict';

  let tipEl = null;
  let lastX = -999;
  let lastY = -999;
  let active = false;
  let hideTimer = null;
  let attrSourceEl = null;

  function ensureEl() {
    if (tipEl) return tipEl;
    tipEl = document.createElement('div');
    tipEl.id = 'sfFloatingTooltip';
    tipEl.className = 'sf-tooltip';
    tipEl.setAttribute('role', 'tooltip');
    tipEl.style.display = 'none';
    document.body.appendChild(tipEl);
    return tipEl;
  }

  function escHtml(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function positionTip(x, y) {
    if (!tipEl || !active) return;
    const vw = window.innerWidth || 1280;
    const vh = window.innerHeight || 800;
    const pad = 14;
    const offset = 16;

    // 先放可见但透明以便测量真实尺寸
    const rect = tipEl.getBoundingClientRect();
    const tw = rect.width || 280;
    const th = rect.height || 100;

    let left = x + offset;
    let top = y + offset;

    if (left + tw + pad > vw) {
      left = x - tw - offset;
    }
    if (left < pad) left = pad;

    if (top + th + pad > vh) {
      top = y - th - offset;
    }
    if (top < pad) top = pad;

    tipEl.style.left = Math.round(left) + 'px';
    tipEl.style.top = Math.round(top) + 'px';
  }

  function show(info, x, y) {
    if (!info || (!info.title && !info.desc && !info.body)) {
      hide();
      return;
    }
    if (hideTimer) { clearTimeout(hideTimer); hideTimer = null; }
    const el = ensureEl();

    const title = info.title ? escHtml(info.title) : '';
    const tag = info.tag ? `<span class="sf-tooltip-tag">${escHtml(info.tag)}</span>` : '';
    const desc = info.desc || info.body || '';
    const effect = info.effect ? `<div class="sf-tooltip-effect">${escHtml(info.effect)}</div>` : '';
    const extra = info.extra ? `<div class="sf-tooltip-extra">${escHtml(info.extra)}</div>` : '';
    const costHtml = info.costHtml ? `<div class="sf-tooltip-cost">${info.costHtml}</div>` : '';
    const linesHtml = Array.isArray(info.lines) && info.lines.length
      ? `<div class="sf-tooltip-lines">${info.lines.map(l => `<div>${escHtml(l)}</div>`).join('')}</div>`
      : '';

    el.innerHTML = `
      ${title ? `<div class="sf-tooltip-head"><span class="sf-tooltip-title">${title}</span>${tag}</div>` : ''}
      ${desc ? `<div class="sf-tooltip-body">${escHtml(desc)}</div>` : ''}
      ${effect}
      ${linesHtml}
      ${costHtml}
      ${extra}
    `;

    el.style.display = 'block';
    active = true;
    el.classList.add('is-visible');

    const px = typeof x === 'number' && x >= 0 ? x : (lastX >= 0 ? lastX : Math.round((window.innerWidth || 1280) * 0.5));
    const py = typeof y === 'number' && y >= 0 ? y : (lastY >= 0 ? lastY : Math.round((window.innerHeight || 800) * 0.35));
    positionTip(px, py);
  }

  function hide(immediate) {
    if (!tipEl) return;
    if (hideTimer) { clearTimeout(hideTimer); hideTimer = null; }
    active = false;
    attrSourceEl = null;
    if (immediate) {
      tipEl.classList.remove('is-visible');
      tipEl.style.display = 'none';
      return;
    }
    tipEl.classList.remove('is-visible');
    hideTimer = setTimeout(() => {
      if (!active && tipEl) tipEl.style.display = 'none';
    }, 90);
  }

  function onPointerMove(e) {
    lastX = e.clientX;
    lastY = e.clientY;
    if (active && tipEl) {
      positionTip(lastX, lastY);
    }
  }

  function onMouseOver(e) {
    const target = e.target && e.target.closest ? e.target.closest('[data-tip-title], [data-tip-body]') : null;
    if (!target) return;
    attrSourceEl = target;
    show({
      title: target.getAttribute('data-tip-title') || '',
      tag: target.getAttribute('data-tip-tag') || '',
      desc: target.getAttribute('data-tip-body') || '',
      effect: target.getAttribute('data-tip-effect') || '',
      extra: target.getAttribute('data-tip-extra') || ''
    }, e.clientX, e.clientY);
  }

  function onMouseOut(e) {
    if (!attrSourceEl) return;
    const rel = e.relatedTarget;
    if (rel && attrSourceEl.contains(rel)) return;
    if (e.target && attrSourceEl.contains(e.target)) {
      hide();
    }
  }

  function init() {
    window.addEventListener('pointermove', onPointerMove, { passive: true });
    document.addEventListener('mouseover', onMouseOver, { passive: true });
    document.addEventListener('mouseout', onMouseOut, { passive: true });
    window.addEventListener('scroll', () => { if (active) hide(true); }, { passive: true, capture: true });
    window.addEventListener('blur', () => hide(true));
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') hide(true); });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

  window.STARFIRE_TOOLTIP = {
    show,
    hide,
    isActive: () => active
  };
})();

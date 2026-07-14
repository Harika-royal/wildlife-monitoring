/**
 * WildVision AI — Main JavaScript
 * Handles sidebar toggle, auto-dismiss alerts, and UI helpers.
 */

document.addEventListener('DOMContentLoaded', function () {

  // ── Sidebar Toggle (mobile) ──────────────────────────────────────
  const sidebar  = document.getElementById('sidebar');
  const overlay  = document.getElementById('sidebarOverlay');
  const menuBtn  = document.getElementById('menuToggle');
  const closeBtn = document.getElementById('sidebarClose');

  function openSidebar() {
    sidebar?.classList.add('open');
    overlay?.classList.add('open');
    document.body.style.overflow = 'hidden';
  }

  function closeSidebar() {
    sidebar?.classList.remove('open');
    overlay?.classList.remove('open');
    document.body.style.overflow = '';
  }

  menuBtn?.addEventListener('click',  openSidebar);
  closeBtn?.addEventListener('click', closeSidebar);
  overlay?.addEventListener('click',  closeSidebar);

  // Close sidebar on ESC
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape') closeSidebar();
  });

  // ── Auto-dismiss Flash Alerts ───────────────────────────────────
  document.querySelectorAll('.alert').forEach(function (alert) {
    setTimeout(function () {
      alert.style.transition = 'opacity .4s ease';
      alert.style.opacity    = '0';
      setTimeout(() => alert.remove(), 400);
    }, 5000);
  });

  // ── Smooth bar animations on dashboard ─────────────────────────
  document.querySelectorAll('.sp-fill, .bar-fill, .confidence-fill').forEach(el => {
    const w = el.style.width;
    el.style.width = '0';
    requestAnimationFrame(() => {
      el.style.transition = 'width .7s ease';
      el.style.width = w;
    });
  });

  // ── Table row highlight on hover ────────────────────────────────
  document.querySelectorAll('.data-table tbody tr').forEach(row => {
    row.addEventListener('mouseenter', () => row.classList.add('hovered'));
    row.addEventListener('mouseleave', () => row.classList.remove('hovered'));
  });

  // ── Image lightbox (click thumbnail in history) ─────────────────
  document.querySelectorAll('.img-thumb-link').forEach(link => {
    link.addEventListener('click', function (e) {
      if (e.ctrlKey || e.metaKey) return; // let user open in new tab normally
      e.preventDefault();
      openLightbox(this.href, this.querySelector('img')?.alt || '');
    });
  });

  function openLightbox(src, alt) {
    const lb = document.createElement('div');
    lb.style.cssText = `
      position:fixed;inset:0;background:rgba(0,0,0,.9);
      z-index:999;display:flex;align-items:center;justify-content:center;cursor:zoom-out;
    `;
    lb.innerHTML = `
      <img src="${src}" alt="${alt}" style="max-width:90vw;max-height:90vh;border-radius:8px;box-shadow:0 8px 48px rgba(0,0,0,.6);" />
    `;
    lb.addEventListener('click', () => lb.remove());
    document.addEventListener('keydown', function esc(e) {
      if (e.key === 'Escape') { lb.remove(); document.removeEventListener('keydown', esc); }
    });
    document.body.appendChild(lb);
  }

  // ── Animate KPI numbers on dashboard ──────────────────────────
  document.querySelectorAll('.kpi-value, .stat-value').forEach(el => {
    const raw = el.textContent.trim();
    const num = parseFloat(raw.replace(/[^0-9.]/g, ''));
    if (!isNaN(num) && num > 0 && raw.length < 12) {
      const suffix = raw.replace(/[0-9.]/g, '').trim();
      let start    = 0;
      const dur    = 800;
      const begin  = performance.now();
      function tick(now) {
        const p = Math.min((now - begin) / dur, 1);
        const v = Math.round(num * p);
        el.textContent = v + (suffix ? ' ' + suffix : '');
        if (p < 1) requestAnimationFrame(tick);
        else el.textContent = raw;
      }
      requestAnimationFrame(tick);
    }
  });

});

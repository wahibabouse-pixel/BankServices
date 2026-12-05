/* =============================================================
   BNA — Shared animations, theme toggle, reveal-on-scroll
   ============================================================= */

(function () {
  "use strict";

  /* ---------- Theme (light / dark) ---------- */
  const THEME_KEY = "bna_theme_v1";

  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    try {
      localStorage.setItem(THEME_KEY, theme);
    } catch (_) {}
  }

  function currentTheme() {
    return document.documentElement.getAttribute("data-theme") || "light";
  }

  function toggleTheme() {
    document.documentElement.classList.add("theme-anim");
    const next = currentTheme() === "dark" ? "light" : "dark";
    applyTheme(next);
    setTimeout(() => document.documentElement.classList.remove("theme-anim"), 400);
  }

  /* Paint theme buttons */
  function paintThemeButtons() {
    document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
      const isDark = currentTheme() === "dark";
      btn.innerHTML = isDark
        ? `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>`
        : `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 12.8A9 9 0 1111.2 3a7 7 0 009.8 9.8z"/></svg>`;
      btn.onclick = toggleTheme;
    });
  }

  /* ---------- Hide balances ---------- */
  const HIDE_KEY = "bna_hide_bal";
  function applyHideBal() {
    const hide = localStorage.getItem(HIDE_KEY) === "1";
    document.documentElement.classList.toggle("hide-bal", hide);
    const btn = document.getElementById("hideBalBtn");
    if (btn) {
      btn.innerHTML = hide
        ? `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17.9 17.9A10 10 0 012.1 12M9.9 4.2A10 10 0 0121.9 12"/><path d="M1 1l22 22"/><circle cx="12" cy="12" r="3"/></svg>`
        : `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>`;
    }
  }

  function toggleHideBal() {
    const hide = localStorage.getItem(HIDE_KEY) !== "1";
    localStorage.setItem(HIDE_KEY, hide ? "1" : "0");
    applyHideBal();
  }

  /* ---------- Reveal on scroll ---------- */
  function setupReveal() {
    const els = document.querySelectorAll(".reveal");
    if (!els.length || !("IntersectionObserver" in window)) {
      els.forEach((el) => el.classList.add("is-visible"));
      return;
    }
    const io = new IntersectionObserver(
      (entries) => {
        entries.forEach((e) => {
          if (e.isIntersecting) {
            e.target.classList.add("is-visible");
            io.unobserve(e.target);
          }
        });
      },
      { threshold: 0.12 }
    );
    els.forEach((el) => io.observe(el));
  }

  /* ---------- Count-up numbers ---------- */
  function animateCounters() {
    document.querySelectorAll("[data-count]").forEach((el) => {
      const target = parseInt(el.getAttribute("data-count"), 10) || 0;
      const prefix = el.getAttribute("data-prefix") || "";
      const suffix = el.getAttribute("data-suffix") || "";
      const duration = 1200;
      const start = performance.now();
      function tick(now) {
        const p = Math.min(1, (now - start) / duration);
        const ease = 1 - Math.pow(1 - p, 3);
        el.textContent = prefix + Math.round(target * ease) + suffix;
        if (p < 1) requestAnimationFrame(tick);
      }
      requestAnimationFrame(tick);
    });
  }

  /* ---------- Password eye toggles ---------- */
  function setupEyes() {
    document.querySelectorAll(".toggle-eye[data-toggle]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.getAttribute("data-toggle");
        const input = document.getElementById(id);
        if (!input) return;
        const show = input.type === "password";
        input.type = show ? "text" : "password";
        btn.textContent = show ? "Masquer" : "Afficher";
      });
    });
  }

  /* ---------- Toast helper (global) ---------- */
  window.showToast = function (msg, type = "ok") {
    const el = document.getElementById("toast");
    if (!el) return;
    el.textContent = msg;
    el.className = "toast is-visible" + (type === "error" ? " toast--error" : type === "warn" ? " toast--warn" : "");
    clearTimeout(window.__toastTimer);
    window.__toastTimer = setTimeout(() => el.classList.remove("is-visible"), 3200);
  };

  /* ---------- Init ---------- */
  document.addEventListener("DOMContentLoaded", () => {
    paintThemeButtons();
    applyHideBal();
    const hideBtn = document.getElementById("hideBalBtn");
    if (hideBtn) hideBtn.addEventListener("click", toggleHideBal);
    setupReveal();
    animateCounters();
    setupEyes();
  });
})();

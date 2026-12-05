/* =============================================================
   BNA — connexion.html logic
   ============================================================= */

(function () {
  "use strict";

  let currentSpace = "CLIENT";

  /* ---------- Helpers ---------- */
  function setAlert(el, msg, type = "error") {
    if (!el) return;
    if (!msg) {
      el.innerHTML = "";
      return;
    }
    el.innerHTML = `<div class="alert alert--${type === "ok" ? "ok" : type === "warn" ? "warn" : "error"}">${msg}</div>`;
  }

  function switchSpace(space) {
    currentSpace = space;
    document.querySelectorAll(".profile-card, .tab").forEach((el) => {
      el.classList.toggle("is-active", el.dataset.space === space);
      if (el.getAttribute("role") === "tab") {
        el.setAttribute("aria-selected", el.dataset.space === space ? "true" : "false");
      }
    });

    const pinField = document.getElementById("pinField");
    const agentField = document.getElementById("agentField");
    const adminField = document.getElementById("adminField");
    if (pinField) pinField.hidden = space !== "CLIENT";
    if (agentField) agentField.hidden = space !== "AGENT";
    if (adminField) adminField.hidden = space !== "ADMIN";
  }

  /* ---------- Demo accounts ---------- */
  async function loadDemoAccounts() {
    const container = document.getElementById("demoAccounts");
    if (!container) return;
    try {
      const list = await Store.public.demoAccounts();
      container.innerHTML = list
        .map(
          (a) => `
        <button type="button" class="demo-account" data-email="${a.email}" data-password="${a.password || "ChangeMe!2026"}" data-space="${a.space}">
          <img src="${a.avatar || "https://ui-avatars.com/api/?name=" + encodeURIComponent(a.name) + "&background=0f6136&color=fff"}" alt="">
          <div class="da-info">
            <span class="da-name">${a.name}</span>
            <span class="da-mail">${a.email}</span>
          </div>
          <span class="badge badge--${a.space === "ADMIN" ? "gold" : a.space === "AGENT" ? "green" : "grey"}">${a.space}</span>
        </button>`
        )
        .join("");

      container.querySelectorAll(".demo-account").forEach((btn) => {
        btn.addEventListener("click", () => {
          document.getElementById("email").value = btn.dataset.email;
          document.getElementById("password").value = btn.dataset.password;
          switchSpace(btn.dataset.space);
        });
      });
    } catch (e) {
      container.innerHTML = `<p class="tiny muted">Impossible de charger les comptes de démo. Vérifiez que l'API est démarrée.</p>`;
    }
  }

  /* ---------- Login ---------- */
  async function handleLogin(e) {
    e.preventDefault();
    const alertEl = document.getElementById("authAlert");
    setAlert(alertEl, "");

    const email = document.getElementById("email").value;
    const password = document.getElementById("password").value;
    const pin = document.getElementById("pin")?.value || "";
    const agentCode = document.getElementById("agentCode")?.value || "";
    const adminCode = document.getElementById("adminCode")?.value || "";

    const btn = document.getElementById("loginBtn");
    btn.disabled = true;
    btn.textContent = "Connexion…";

    try {
      const data = await Store.login({
        email,
        password,
        space: currentSpace,
        pin,
        agentCode,
        adminCode,
      });

      setAlert(alertEl, "Connexion réussie. Redirection…", "ok");
      const role = data.user.role;
      setTimeout(() => {
        if (role === "CLIENT") window.location.href = "client.html";
        else window.location.href = "admin.html";
      }, 600);
    } catch (err) {
      setAlert(alertEl, err.message || "Identifiants incorrects");
      btn.disabled = false;
      btn.textContent = "Ouvrir ma session";
    }
  }

  /* ---------- Account request form ---------- */
  function updateRequestFields() {
    const role = document.getElementById("rqRole")?.value || "CLIENT";
    const isClient = role === "CLIENT";
    const isStaff = role === "AGENT" || role === "ADMIN";

    ["rqPinField", "rqNinField", "rqAccountFields"].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.hidden = !isClient;
    });
    const secret = document.getElementById("rqSecretField");
    if (secret) secret.hidden = !isStaff;
  }

  async function handleRequest(e) {
    e.preventDefault();
    const alertEl = document.getElementById("requestAlert");
    setAlert(alertEl, "");

    const role = document.getElementById("rqRole").value;
    const payload = {
      first_name: document.getElementById("rqFirst").value.trim(),
      last_name: document.getElementById("rqLast").value.trim(),
      email: document.getElementById("rqEmail").value.trim().toLowerCase(),
      phone: document.getElementById("rqPhone").value.trim() || null,
      role,
      password: document.getElementById("rqPassword").value,
      message: document.getElementById("rqMsg")?.value || null,
    };

    if (role === "CLIENT") {
      payload.pin = document.getElementById("rqPin").value;
      payload.national_id = document.getElementById("rqNin").value.trim();
      payload.account_type = document.getElementById("rqAccountType").value;
      payload.currency = document.getElementById("rqAccountCurrency").value;
    } else {
      payload.secret_code = document.getElementById("rqSecret").value;
    }

    try {
      await Store.public.submitRequest(payload);
      setAlert(alertEl, "Demande envoyée. Elle sera examinée par l'agence.", "ok");
      e.target.reset();
      updateRequestFields();
    } catch (err) {
      setAlert(alertEl, err.message || "Échec de l'envoi");
    }
  }

  /* ---------- Init ---------- */
  document.addEventListener("DOMContentLoaded", () => {
    // If already logged in, redirect
    const user = Store.getUser();
    if (user && Store.getToken()) {
      if (user.role === "CLIENT") window.location.href = "client.html";
      else window.location.href = "admin.html";
      return;
    }

    document.querySelectorAll(".profile-card, .tab").forEach((el) => {
      el.addEventListener("click", () => switchSpace(el.dataset.space));
    });

    document.getElementById("loginForm")?.addEventListener("submit", handleLogin);
    document.getElementById("requestForm")?.addEventListener("submit", handleRequest);
    document.getElementById("rqRole")?.addEventListener("change", updateRequestFields);
    updateRequestFields();
    loadDemoAccounts();
  });
})();

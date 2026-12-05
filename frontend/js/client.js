/* =============================================================
   BNA — client.html logic
   ============================================================= */

(function () {
  "use strict";

  const user = Store.requireAuth(["CLIENT"]);
  if (!user) return;

  /* ---------- Utils ---------- */
  function money(n, ccy = "DZD") {
    if (n == null || isNaN(n)) return "—";
    return (
      Number(n).toLocaleString("fr-DZ", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      }) +
      " " +
      ccy
    );
  }

  function fmtDate(iso) {
    if (!iso) return "—";
    return new Date(iso).toLocaleString("fr-DZ", {
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function setAlert(id, msg, type = "error") {
    const el = document.getElementById(id);
    if (!el) return;
    el.innerHTML = msg
      ? `<div class="alert alert--${type === "ok" ? "ok" : type === "warn" ? "warn" : "error"}">${msg}</div>`
      : "";
  }

  function fillSelect(sel, items, valueKey = "id", labelFn) {
    if (!sel) return;
    sel.innerHTML = items
      .map((it) => `<option value="${it[valueKey]}">${labelFn(it)}</option>`)
      .join("");
  }

  /* ---------- Navigation ---------- */
  const titles = {
    dash: ["Tableau de bord", "Vue d'ensemble de vos comptes"],
    comptes: ["Mes comptes", "Soldes et historique"],
    virements: ["Virements", "Transferts entre comptes BNA"],
    depot: ["Dépôt", "Créditer un compte"],
    retrait: ["Retrait", "Débiter un compte"],
    releve: ["Relevés & impression", "Relevé d'opérations"],
    profil: ["Mon profil", "Informations personnelles"],
    securite: ["Sécurité", "Protection de votre espace"],
  };

  function showView(name) {
    document.querySelectorAll(".section").forEach((s) => s.classList.remove("is-active"));
    document.getElementById("view-" + name)?.classList.add("is-active");
    document.querySelectorAll(".nav__item[data-view]").forEach((b) => {
      b.classList.toggle("is-active", b.dataset.view === name);
    });
    const t = titles[name] || ["", ""];
    document.getElementById("viewTitle").textContent = t[0];
    document.getElementById("viewSub").textContent = t[1];
  }

  /* ---------- Header user ---------- */
  function paintUser() {
    document.getElementById("userName").textContent = user.full_name || user.email;
    document.getElementById("userRole").textContent = "Client";
    document.getElementById("userAvatar").textContent = (user.full_name || user.email)
      .split(" ")
      .map((w) => w[0])
      .join("")
      .slice(0, 2)
      .toUpperCase();
  }

  /* ---------- Dashboard ---------- */
  async function loadDash() {
    try {
      const d = await Store.client.dashboard();
      document.getElementById("kpiTotalDzd").textContent = money(d.total_dzd, "DA");
      document.getElementById("kpiAccounts").textContent = d.accounts_count;
      document.getElementById("kpiTx").textContent = d.tx_30d;

      const cards = document.getElementById("dashCards");
      cards.innerHTML = (d.accounts || [])
        .map(
          (a) => `
        <div class="bank-card ${a.currency === "EUR" ? "bank-card--eur" : a.currency === "USD" ? "bank-card--usd" : ""}">
          <div class="flex between"><span class="bank-card__cur">${a.currency}</span><span class="bank-card__chip"></span></div>
          <div>
            <div class="bank-card__bal bal">${money(a.balance, a.currency)}</div>
            <div class="bank-card__num">${a.account_number}</div>
            <div class="bank-card__type">${a.account_type}</div>
          </div>
        </div>`
        )
        .join("");

      const tbody = document.getElementById("dashTx");
      tbody.innerHTML = (d.recent_tx || [])
        .map(
          (t) => `
        <tr>
          <td>${fmtDate(t.created_at)}</td>
          <td>${t.description || t.transaction_type}</td>
          <td class="right amount ${t.direction === "credit" ? "credit" : "debit"}">
            ${t.direction === "credit" ? "+" : "−"} ${money(t.amount, t.currency)}
          </td>
        </tr>`
        )
        .join("") || `<tr><td colspan="3" class="muted">Aucune opération récente</td></tr>`;

      // Simple bars
      const bars = document.getElementById("dashBars");
      const credit = d.credit_30d || 0;
      const debit = d.debit_30d || 0;
      const max = Math.max(credit, debit, 1);
      bars.innerHTML = `
        <div class="bar"><div class="bar__fill" style="height:${(credit / max) * 100}%"></div><span class="bar__label">Crédits</span></div>
        <div class="bar"><div class="bar__fill" style="height:${(debit / max) * 100}%;background:linear-gradient(180deg,#e04b62,#c8102e)"></div><span class="bar__label">Débits</span></div>
      `;
    } catch (e) {
      showToast(e.message, "error");
    }
  }

  /* ---------- Accounts ---------- */
  let accountsCache = [];

  async function loadAccounts() {
    try {
      accountsCache = await Store.client.accounts();
      const grid = document.getElementById("accountsGrid");
      grid.innerHTML = accountsCache
        .map(
          (a) => `
        <div class="bank-card ${a.currency === "EUR" ? "bank-card--eur" : a.currency === "USD" ? "bank-card--usd" : ""}" style="cursor:pointer" data-acc="${a.id}">
          <div class="flex between"><span class="bank-card__cur">${a.currency}</span><span class="badge badge--green">${a.status}</span></div>
          <div>
            <div class="bank-card__bal bal">${money(a.balance, a.currency)}</div>
            <div class="bank-card__num">${a.account_number}</div>
            <div class="bank-card__type">${a.account_type}</div>
          </div>
        </div>`
        )
        .join("");

      grid.querySelectorAll("[data-acc]").forEach((card) => {
        card.addEventListener("click", () => showAccountDetail(card.dataset.acc));
      });

      // Fill all selects that need accounts
      const label = (a) => `${a.account_number} · ${a.currency} · ${money(a.balance, a.currency)}`;
      ["trFrom", "trTo", "dpAccount", "wdAccount", "relAccount"].forEach((id) => {
        fillSelect(document.getElementById(id), accountsCache, "id", label);
      });
      fillSelect(
        document.getElementById("trTo"),
        accountsCache,
        "id",
        (a) => `${a.account_number} (${a.currency})`
      );

      // side tables for depot/retrait
      const row = (a) =>
        `<tr><td>${a.account_number}</td><td>${a.currency}</td><td class="right bal">${money(a.balance, a.currency)}</td></tr>`;
      document.getElementById("dpAccounts").innerHTML = accountsCache.map(row).join("");
      document.getElementById("wdAccounts").innerHTML = accountsCache.map(row).join("");
    } catch (e) {
      showToast(e.message, "error");
    }
  }

  async function showAccountDetail(id) {
    try {
      const detail = await Store.client.accountDetail(id);
      document.getElementById("accountDetail").hidden = false;
      document.getElementById("acdTitle").textContent = `Compte ${detail.account_number} · ${detail.currency}`;
      document.getElementById("acdTx").innerHTML = (detail.transactions || [])
        .map(
          (t) => `
        <tr>
          <td>${fmtDate(t.created_at)}</td>
          <td>${t.description || t.transaction_type}</td>
          <td>${t.transaction_type}</td>
          <td class="right amount ${t.direction === "credit" ? "credit" : "debit"}">
            ${t.direction === "credit" ? "+" : "−"} ${money(t.amount, t.currency)}
          </td>
        </tr>`
        )
        .join("") || `<tr><td colspan="4" class="muted">Aucune opération</td></tr>`;
    } catch (e) {
      showToast(e.message, "error");
    }
  }

  /* ---------- Transfer / Deposit / Withdraw ---------- */
  async function handleTransfer(e) {
    e.preventDefault();
    setAlert("trAlert", "");
    try {
      await Store.client.transfer({
        from_account_id: document.getElementById("trFrom").value,
        to_account_id: document.getElementById("trTo").value,
        amount: parseFloat(document.getElementById("trAmount").value),
        description: document.getElementById("trLabel").value,
      });
      setAlert("trAlert", "Virement exécuté avec succès.", "ok");
      e.target.reset();
      loadAccounts();
      loadDash();
    } catch (err) {
      setAlert("trAlert", err.message);
    }
  }

  async function handleDeposit(e) {
    e.preventDefault();
    setAlert("dpAlert", "");
    try {
      await Store.client.deposit({
        account_id: document.getElementById("dpAccount").value,
        amount: parseFloat(document.getElementById("dpAmount").value),
        description: document.getElementById("dpLabel").value,
      });
      setAlert("dpAlert", "Dépôt enregistré.", "ok");
      e.target.reset();
      loadAccounts();
      loadDash();
    } catch (err) {
      setAlert("dpAlert", err.message);
    }
  }

  async function handleWithdraw(e) {
    e.preventDefault();
    setAlert("wdAlert", "");
    try {
      await Store.client.withdraw({
        account_id: document.getElementById("wdAccount").value,
        amount: parseFloat(document.getElementById("wdAmount").value),
        description: document.getElementById("wdLabel").value,
      });
      setAlert("wdAlert", "Retrait effectué.", "ok");
      e.target.reset();
      loadAccounts();
      loadDash();
    } catch (err) {
      setAlert("wdAlert", err.message);
    }
  }

  /* ---------- Profile & Security ---------- */
  async function loadProfile() {
    // user object already has basic info; refresh from dashboard or a dedicated endpoint
    document.getElementById("pFirst").value = user.first_name || "";
    document.getElementById("pLast").value = user.last_name || "";
    document.getElementById("pPhone").value = user.phone || "";
    document.getElementById("pAddress").value = user.address || "";
    document.getElementById("pNin").value = user.national_id_masked || "••••••••";
    document.getElementById("pLang").value = user.preferred_language || "fr";
    document.getElementById("pCustNum").textContent = user.customer_number || "—";
  }

  async function handleProfile(e) {
    e.preventDefault();
    setAlert("profilAlert", "");
    try {
      await Store.client.updateProfile({
        first_name: document.getElementById("pFirst").value,
        last_name: document.getElementById("pLast").value,
        phone: document.getElementById("pPhone").value,
        address: document.getElementById("pAddress").value,
        preferred_language: document.getElementById("pLang").value,
      });
      setAlert("profilAlert", "Profil mis à jour.", "ok");
      showToast("Profil enregistré");
    } catch (err) {
      setAlert("profilAlert", err.message);
    }
  }

  async function handleDuress(e) {
    e.preventDefault();
    try {
      await Store.client.updateDuress(document.getElementById("pDuress").value);
      showToast("Code de détresse mis à jour");
      e.target.reset();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function handlePwd(e) {
    e.preventDefault();
    setAlert("pwdAlert", "");
    const cur = document.getElementById("pwdCur").value;
    const neu = document.getElementById("pwdNew").value;
    const conf = document.getElementById("pwdConf").value;
    if (neu !== conf) {
      setAlert("pwdAlert", "Les mots de passe ne correspondent pas.");
      return;
    }
    try {
      await Store.client.changePassword({ current_password: cur, new_password: neu });
      setAlert("pwdAlert", "Mot de passe changé.", "ok");
      e.target.reset();
    } catch (err) {
      setAlert("pwdAlert", err.message);
    }
  }

  async function loadSecLogs() {
    try {
      const logs = await Store.client.securityLogs();
      document.getElementById("secMyLogs").innerHTML = (logs || [])
        .map(
          (l) => `
        <tr>
          <td>${fmtDate(l.occurred_at)}</td>
          <td>${l.event_type}</td>
          <td>${l.details?.message || l.severity || "—"}</td>
        </tr>`
        )
        .join("") || `<tr><td colspan="3" class="muted">Aucune activité</td></tr>`;
      document.getElementById("secSince").textContent = user.last_login_at
        ? fmtDate(user.last_login_at)
        : "—";
    } catch (_) {}
  }

  /* ---------- Statement (relevé) ---------- */
  function fillDateSelects() {
    const now = new Date();
    const years = [];
    for (let y = now.getFullYear(); y >= now.getFullYear() - 5; y--) years.push(y);
    const months = [
      "Janvier",
      "Février",
      "Mars",
      "Avril",
      "Mai",
      "Juin",
      "Juillet",
      "Août",
      "Septembre",
      "Octobre",
      "Novembre",
      "Décembre",
    ];
    const days = Array.from({ length: 31 }, (_, i) => i + 1);

    function fill(prefix) {
      const d = document.getElementById(prefix + "D");
      const m = document.getElementById(prefix + "M");
      const y = document.getElementById(prefix + "Y");
      if (!d) return;
      d.innerHTML = `<option value="">—</option>` + days.map((x) => `<option value="${x}">${x}</option>`).join("");
      m.innerHTML =
        `<option value="">—</option>` +
        months.map((name, i) => `<option value="${i + 1}">${name}</option>`).join("");
      y.innerHTML = `<option value="">—</option>` + years.map((x) => `<option value="${x}">${x}</option>`).join("");
    }
    fill("relFrom");
    fill("relTo");
    // defaults: to = today
    document.getElementById("relToD").value = now.getDate();
    document.getElementById("relToM").value = now.getMonth() + 1;
    document.getElementById("relToY").value = now.getFullYear();
  }

  function readDate(prefix) {
    const d = document.getElementById(prefix + "D").value;
    const m = document.getElementById(prefix + "M").value;
    const y = document.getElementById(prefix + "Y").value;
    if (!d || !m || !y) return null;
    return `${y}-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
  }

  async function renderStatement(print = false) {
    setAlert("relAlert", "");
    const accountId = document.getElementById("relAccount").value;
    if (!accountId) {
      setAlert("relAlert", "Choisissez un compte.");
      return;
    }
    const from = readDate("relFrom");
    const to = readDate("relTo");
    try {
      const data = await Store.client.statement({
        account_id: accountId,
        from_date: from || "",
        to_date: to || "",
      });
      const sheet = document.getElementById("releveSheet");
      sheet.innerHTML = `
        <div class="rl-head">
          <div class="rl-bank">
            <span class="brand__logo" style="width:36px;height:36px;display:grid;place-items:center;border-radius:8px">
              <svg width="20" height="20" viewBox="0 0 24 24"><path d="M12 2l8 3v6c0 5-3.5 8.7-8 11-4.5-2.3-8-6-8-11V5l8-3z" fill="#C9A227"/><path d="M12 6.4l1.4 3 3.25.36-2.43 2.22.67 3.2L12 13.5l-2.89 1.68.67-3.2L7.35 9.76l3.25-.36L12 6.4z" fill="#06351f"/></svg>
            </span>
            <div>
              <div class="rl-ar">Banque Nationale d'Algérie</div>
              <div class="rl-sm">Agence Centrale — Alger · ALG-001</div>
            </div>
          </div>
          <div class="rl-sm right">Émis le ${new Date().toLocaleDateString("fr-DZ")}</div>
        </div>
        <div class="rl-title">RELEVÉ D'OPÉRATIONS</div>
        <div class="rl-meta">
          <span>Compte : <b>${data.account_number}</b> (${data.currency})</span>
          <span>Période : ${data.from_date || "ouverture"} → ${data.to_date || "aujourd'hui"}</span>
        </div>
        <div class="rl-client">
          <div><b>${data.customer_name}</b></div>
          <div>N° client : ${data.customer_number}</div>
          <div>${data.address || ""}</div>
        </div>
        <table class="rl-table">
          <thead>
            <tr><th>Date</th><th>Libellé</th><th class="r">Débit</th><th class="r">Crédit</th><th class="r">Solde</th></tr>
          </thead>
          <tbody>
            ${(data.lines || [])
              .map(
                (l) => `
              <tr>
                <td>${fmtDate(l.date)}</td>
                <td>${l.label}</td>
                <td class="r">${l.debit ? money(l.debit, "") : ""}</td>
                <td class="r">${l.credit ? money(l.credit, "") : ""}</td>
                <td class="r">${money(l.balance, "")}</td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
        <div class="rl-total" style="margin-top:12px">
          <div></div>
          <div class="r"><b>Solde final</b></div>
          <div class="r"><b>${money(data.closing_balance, data.currency)}</b></div>
        </div>
        <div class="rl-foot">
          <div>Document généré automatiquement — démonstration pédagogique.</div>
        </div>
      `;
      if (print) {
        window.print();
      }
    } catch (err) {
      setAlert("relAlert", err.message);
    }
  }

  /* ---------- Init ---------- */
  document.addEventListener("DOMContentLoaded", () => {
    paintUser();
    document.querySelectorAll(".nav__item[data-view]").forEach((btn) => {
      btn.addEventListener("click", () => {
        showView(btn.dataset.view);
        if (btn.dataset.view === "dash") loadDash();
        if (btn.dataset.view === "comptes") loadAccounts();
        if (btn.dataset.view === "profil") loadProfile();
        if (btn.dataset.view === "securite") loadSecLogs();
      });
    });

    document.getElementById("logoutBtn")?.addEventListener("click", async () => {
      await Store.logout();
      window.location.href = "connexion.html";
    });

    document.getElementById("transferForm")?.addEventListener("submit", handleTransfer);
    document.getElementById("depositForm")?.addEventListener("submit", handleDeposit);
    document.getElementById("withdrawForm")?.addEventListener("submit", handleWithdraw);
    document.getElementById("profileForm")?.addEventListener("submit", handleProfile);
    document.getElementById("pinForm")?.addEventListener("submit", handleDuress);
    document.getElementById("pwdForm")?.addEventListener("submit", handlePwd);
    document.getElementById("previewReleveBtn")?.addEventListener("click", () => renderStatement(false));
    document.getElementById("printReleveBtn")?.addEventListener("click", () => renderStatement(true));
    document.getElementById("printTxBtn")?.addEventListener("click", () => window.print());

    fillDateSelects();
    loadDash();
    loadAccounts();
  });
})();

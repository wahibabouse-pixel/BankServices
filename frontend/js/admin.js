/* =============================================================
   BNA — admin.html logic (Agent + Admin)
   ============================================================= */

(function () {
  "use strict";

  const user = Store.requireAuth(["AGENT", "ADMIN"]);
  if (!user) return;

  const isAdmin = user.role === "ADMIN";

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

  function badge(status) {
    const map = {
      ACTIVE: "green",
      PENDING: "gold",
      APPROVED: "green",
      REJECTED: "red",
      FROZEN: "red",
      SUSPENDED: "red",
      CLOSED: "grey",
    };
    return `<span class="badge badge--${map[status] || "grey"}">${status}</span>`;
  }

  /* ---------- Navigation ---------- */
  const titles = {
    dash: ["Tableau de bord", "Supervision de l'agence"],
    clients: ["Clients", "Dossiers clients"],
    comptes: ["Comptes", "Comptes de l'agence"],
    operations: ["Opérations", "Guichet & historique"],
    demandes: ["Demandes", "Ouverture de compte"],
    securite: ["Alertes & Accès", "Journal de sécurité"],
    analyse: ["Analyse", "Flux et concentration"],
    staff: ["Personnel", "Comptes agents & administrateurs"],
    parametres: ["Paramètres", "Sécurité et système"],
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

    if (name === "dash") loadDash();
    if (name === "clients") loadClients();
    if (name === "comptes") loadAccounts();
    if (name === "operations") loadOperations();
    if (name === "demandes") loadRequests();
    if (name === "securite") loadLogs();
    if (name === "analyse") loadAnalysis();
    if (name === "staff") loadStaff();
    if (name === "parametres") loadParams();
  }

  function paintUser() {
    document.getElementById("userName").textContent = user.full_name || user.email;
    document.getElementById("userRole").textContent = user.role;
    document.getElementById("userAvatar").textContent = (user.full_name || user.email)
      .split(" ")
      .map((w) => w[0])
      .join("")
      .slice(0, 2)
      .toUpperCase();
    document.getElementById("staffBadge").textContent =
      user.role === "ADMIN" ? "Administrateur" : "Agent de guichet";
  }

  /* ---------- Dashboard ---------- */
  async function loadDash() {
    try {
      const d = await Store.admin.dashboard();
      document.getElementById("kpiClients").textContent = d.clients_count;
      document.getElementById("kpiAccounts").textContent = d.accounts_count;
      document.getElementById("kpiTotal").textContent = money(d.total_deposits_dzd, "DA");
      document.getElementById("kpiAlerts").textContent = d.alerts_count;
      document.getElementById("kpiDuress").textContent = d.duress_count;
      document.getElementById("requestCountBadge").textContent = d.pending_requests || 0;
      document.getElementById("alertCountBadge").textContent = d.alerts_count || 0;

      // donut
      const cats = d.by_category || {};
      const total = Object.values(cats).reduce((a, b) => a + b, 0) || 1;
      let angle = 0;
      const colors = ["#17a866", "#c9a227", "#16508c", "#c8102e", "#55d69b", "#0f6136"];
      const legend = document.getElementById("catLegend");
      legend.innerHTML = Object.entries(cats)
        .map(([k, v], i) => {
          return `<div class="legend__row"><span class="legend__dot" style="background:${colors[i % colors.length]}"></span>${k} <span class="muted" style="margin-left:auto">${v}</span></div>`;
        })
        .join("");
      const ring = document.getElementById("donutRing");
      if (ring) {
        const pct = Math.round((Object.values(cats)[0] / total) * 100) || 0;
        ring.style.setProperty("--p", pct);
        ring.querySelector("span").textContent = pct + "%";
      }

      document.getElementById("dashLogs").innerHTML = (d.recent_logs || [])
        .map(
          (l) =>
            `<tr><td>${fmtDate(l.occurred_at)}</td><td>${badge(l.severity)}</td><td>${l.message || l.event_type}</td></tr>`
        )
        .join("") || `<tr><td colspan="3" class="muted">Aucun événement</td></tr>`;

      document.getElementById("dashOps").innerHTML = (d.recent_ops || [])
        .map(
          (o) =>
            `<tr><td>${fmtDate(o.created_at)}</td><td>${o.client_name}</td><td>${o.description || o.transaction_type}</td><td class="right">${money(o.amount, o.currency)}</td></tr>`
        )
        .join("") || `<tr><td colspan="4" class="muted">Aucune opération</td></tr>`;
    } catch (e) {
      showToast(e.message, "error");
    }
  }

  /* ---------- Clients ---------- */
  async function loadClients(q = "") {
    try {
      const list = await Store.admin.clients(q);
      document.getElementById("clientsTable").innerHTML = list
        .map(
          (c) => `
        <tr>
          <td>${c.customer_number}</td>
          <td>${c.first_name} ${c.last_name}</td>
          <td>${c.email}</td>
          <td>${c.phone || "—"}</td>
          <td>${c.accounts_count}</td>
          <td>${badge(c.kyc_status)}</td>
          <td><button class="btn btn--ghost btn--sm" data-client="${c.id}">Voir</button></td>
        </tr>`
        )
        .join("") || `<tr><td colspan="7" class="muted">Aucun client</td></tr>`;

      document.querySelectorAll("[data-client]").forEach((btn) => {
        btn.addEventListener("click", () => openClientModal(btn.dataset.client));
      });
    } catch (e) {
      showToast(e.message, "error");
    }
  }

  async function openClientModal(id) {
    try {
      const c = await Store.admin.clientDetail(id);
      document.getElementById("modalBody").innerHTML = `
        <p><b>${c.first_name} ${c.last_name}</b> · ${c.customer_number}</p>
        <p class="small muted">${c.email} · ${c.phone || ""}</p>
        <p class="small">KYC : ${c.kyc_status} · Risque : ${c.risk_rating}</p>
        <h4 class="mt">Comptes</h4>
        <div class="table-wrap"><table class="tbl"><thead><tr><th>N°</th><th>Type</th><th>Devise</th><th class="right">Solde</th><th>Statut</th></tr></thead>
        <tbody>${(c.accounts || [])
          .map(
            (a) =>
              `<tr><td>${a.account_number}</td><td>${a.account_type}</td><td>${a.currency}</td><td class="right bal">${money(a.balance, a.currency)}</td><td>${badge(a.status)}</td></tr>`
          )
          .join("")}</tbody></table></div>
      `;
      document.getElementById("clientModal").classList.add("is-open");
    } catch (e) {
      showToast(e.message, "error");
    }
  }

  /* ---------- Accounts ---------- */
  async function loadAccounts() {
    try {
      const list = await Store.admin.accounts();
      document.getElementById("accountsTable").innerHTML = list
        .map(
          (a) => `
        <tr>
          <td>${a.account_number}</td>
          <td>${a.holder_name}</td>
          <td>${a.account_type}</td>
          <td>${a.currency}</td>
          <td class="right bal">${money(a.balance, a.currency)}</td>
          <td>${badge(a.status)}</td>
          <td>
            ${
              a.status === "ACTIVE"
                ? `<button class="btn btn--ghost btn--sm" data-freeze="${a.id}">Geler</button>`
                : a.status === "FROZEN"
                ? `<button class="btn btn--ghost btn--sm" data-unfreeze="${a.id}">Réactiver</button>`
                : ""
            }
          </td>
        </tr>`
        )
        .join("");

      document.querySelectorAll("[data-freeze]").forEach((b) =>
        b.addEventListener("click", async () => {
          await Store.admin.setAccountStatus(b.dataset.freeze, "FROZEN");
          loadAccounts();
        })
      );
      document.querySelectorAll("[data-unfreeze]").forEach((b) =>
        b.addEventListener("click", async () => {
          await Store.admin.setAccountStatus(b.dataset.unfreeze, "ACTIVE");
          loadAccounts();
        })
      );

      // fill opAccount select
      const sel = document.getElementById("opAccount");
      if (sel) {
        sel.innerHTML = list
          .filter((a) => a.status === "ACTIVE")
          .map((a) => `<option value="${a.id}">${a.account_number} · ${a.holder_name} (${a.currency})</option>`)
          .join("");
      }
      const oa = document.getElementById("oaClient");
      // clients for open account will be loaded separately if needed
    } catch (e) {
      showToast(e.message, "error");
    }
  }

  /* ---------- Operations ---------- */
  function updateOpFields() {
    const type = document.getElementById("opType").value;
    document.getElementById("opTargetField").hidden = type !== "VIREMENT";
    document.getElementById("opChqField").hidden = !["CHQ_RETOUR", "RET_CHQ"].includes(type);
    document.getElementById("opAgiosField").hidden = type !== "AGIOS";
  }

  async function loadOperations(filter = "") {
    try {
      const list = await Store.admin.operations(filter ? { category: filter } : {});
      document.getElementById("opsTable").innerHTML = list
        .map(
          (o) => `
        <tr>
          <td>${fmtDate(o.created_at)}</td>
          <td>${o.client_name || "—"}</td>
          <td>${o.account_number || "—"}</td>
          <td>${o.description || o.transaction_type}</td>
          <td>${o.transaction_type}</td>
          <td class="right">${money(o.amount, o.currency)}</td>
        </tr>`
        )
        .join("") || `<tr><td colspan="6" class="muted">Aucune opération</td></tr>`;
    } catch (e) {
      showToast(e.message, "error");
    }
  }

  async function handleOp(e) {
    e.preventDefault();
    setAlert("opAlert", "");
    const payload = {
      type: document.getElementById("opType").value,
      account_id: document.getElementById("opAccount").value,
      amount: parseFloat(document.getElementById("opAmount").value),
      description: document.getElementById("opLabel").value || null,
      target_account_number: document.getElementById("opTarget").value || null,
      cheque_number: document.getElementById("opChqNum").value || null,
    };
    try {
      await Store.admin.createOperation(payload);
      setAlert("opAlert", "Opération enregistrée.", "ok");
      e.target.reset();
      updateOpFields();
      loadOperations();
      loadDash();
    } catch (err) {
      setAlert("opAlert", err.message);
    }
  }

  async function handleOpenAcc(e) {
    e.preventDefault();
    setAlert("openAccAlert", "");
    try {
      await Store.admin.openAccount({
        customer_id: document.getElementById("oaClient").value,
        account_type: document.getElementById("oaType").value,
        currency: document.getElementById("oaCurrency").value,
        initial_balance: parseFloat(document.getElementById("oaInitial").value) || 0,
      });
      setAlert("openAccAlert", "Compte ouvert.", "ok");
      e.target.reset();
      loadAccounts();
    } catch (err) {
      setAlert("openAccAlert", err.message);
    }
  }

  /* ---------- Requests ---------- */
  async function loadRequests() {
    try {
      const list = await Store.admin.requests();
      document.getElementById("requestsTable").innerHTML = list
        .map(
          (r) => `
        <tr>
          <td>${fmtDate(r.created_at)}</td>
          <td>${r.first_name} ${r.last_name}</td>
          <td>${r.email}</td>
          <td>${r.phone || "—"}</td>
          <td>${r.account_type || r.role} ${r.currency || ""}</td>
          <td>${badge(r.status)}</td>
          <td>
            ${
              r.status === "PENDING" && isAdmin
                ? `<button class="btn btn--sm" data-approve="${r.id}">Approuver</button>
                   <button class="btn btn--ghost btn--sm" data-reject="${r.id}">Rejeter</button>`
                : ""
            }
          </td>
        </tr>`
        )
        .join("") || `<tr><td colspan="7" class="muted">Aucune demande</td></tr>`;

      document.querySelectorAll("[data-approve]").forEach((b) =>
        b.addEventListener("click", async () => {
          await Store.admin.decideRequest(b.dataset.approve, "APPROVE");
          loadRequests();
          loadDash();
        })
      );
      document.querySelectorAll("[data-reject]").forEach((b) =>
        b.addEventListener("click", async () => {
          await Store.admin.decideRequest(b.dataset.reject, "REJECT");
          loadRequests();
        })
      );
    } catch (e) {
      showToast(e.message, "error");
    }
  }

  async function handleStaffReq(e) {
    e.preventDefault();
    setAlert("staffReqAlert", "");
    try {
      await Store.admin.createRequest({
        first_name: document.getElementById("srFirst").value,
        last_name: document.getElementById("srLast").value,
        email: document.getElementById("srEmail").value,
        phone: document.getElementById("srPhone").value,
        account_type: document.getElementById("srType").value,
        currency: document.getElementById("srCurrency").value,
        national_id: document.getElementById("srNin").value,
        message: document.getElementById("srMessage").value,
      });
      setAlert("staffReqAlert", "Demande enregistrée.", "ok");
      e.target.reset();
      loadRequests();
    } catch (err) {
      setAlert("staffReqAlert", err.message);
    }
  }

  /* ---------- Logs ---------- */
  async function loadLogs(filter = "") {
    try {
      const list = await Store.admin.logs(filter);
      document.getElementById("logsTable").innerHTML = list
        .map(
          (l) => `
        <tr>
          <td>${fmtDate(l.occurred_at)}</td>
          <td>${l.event_type}</td>
          <td>${badge(l.severity)}</td>
          <td>${l.email || "—"}</td>
          <td>${l.message || (l.details && l.details.message) || "—"}</td>
        </tr>`
        )
        .join("") || `<tr><td colspan="5" class="muted">Aucun log</td></tr>`;
    } catch (e) {
      showToast(e.message, "error");
    }
  }

  /* ---------- Analysis ---------- */
  async function loadAnalysis() {
    try {
      const d = await Store.admin.analysis();
      const max = Math.max(...(d.bars || []).map((b) => b.value), 1);
      document.getElementById("anaBars").innerHTML = (d.bars || [])
        .map(
          (b) =>
            `<div class="bar"><div class="bar__fill" style="height:${(b.value / max) * 100}%"></div><span class="bar__label">${b.label}</span></div>`
        )
        .join("");
      document.getElementById("anaClients").innerHTML = (d.concentration || [])
        .map(
          (c) =>
            `<div class="flex between" style="margin-bottom:8px"><span>${c.name}</span><span class="bal">${money(c.balance, "DZD")}</span></div>
             <div class="progress"><i style="width:${c.pct}%"></i></div>`
        )
        .join("");
      document.getElementById("anaAvg").textContent = money(d.avg_op, "DA");
      document.getElementById("anaTop").textContent = d.top_account || "—";
      document.getElementById("anaAlertRate").textContent = (d.alert_rate || 0) + " %";
    } catch (e) {
      showToast(e.message, "error");
    }
  }

  /* ---------- Staff ---------- */
  async function loadStaff() {
    if (!isAdmin) {
      document.getElementById("staffTable").innerHTML =
        `<tr><td colspan="7" class="muted">Réservé à l'administrateur</td></tr>`;
      return;
    }
    try {
      const list = await Store.admin.staff();
      document.getElementById("staffTable").innerHTML = list
        .map(
          (s) => `
        <tr>
          <td>${s.employee_number}</td>
          <td>${s.full_name}</td>
          <td>${s.email}</td>
          <td>${s.job_title}</td>
          <td>${s.role}</td>
          <td>${badge(s.status)}</td>
          <td>
            ${
              s.status === "ACTIVE"
                ? `<button class="btn btn--ghost btn--sm" data-suspend="${s.id}">Suspendre</button>`
                : `<button class="btn btn--ghost btn--sm" data-reactivate="${s.id}">Réactiver</button>`
            }
          </td>
        </tr>`
        )
        .join("");

      document.querySelectorAll("[data-suspend]").forEach((b) =>
        b.addEventListener("click", async () => {
          await Store.admin.setStaffStatus(b.dataset.suspend, "SUSPENDED");
          loadStaff();
        })
      );
      document.querySelectorAll("[data-reactivate]").forEach((b) =>
        b.addEventListener("click", async () => {
          await Store.admin.setStaffStatus(b.dataset.reactivate, "ACTIVE");
          loadStaff();
        })
      );
    } catch (e) {
      showToast(e.message, "error");
    }
  }

  /* ---------- Parameters ---------- */
  async function loadParams() {
    try {
      if (isAdmin) {
        const codes = await Store.admin.getCodes();
        document.getElementById("curAgentCode").textContent = codes.agent_code_hint || "••••••";
        document.getElementById("curAdminCode").textContent = codes.admin_code_hint || "••••••";
      } else {
        document.getElementById("codeFormsCard")?.remove();
      }
    } catch (_) {}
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
      await Store.admin.changePassword({ current_password: cur, new_password: neu });
      setAlert("pwdAlert", "Mot de passe changé.", "ok");
      e.target.reset();
    } catch (err) {
      setAlert("pwdAlert", err.message);
    }
  }

  /* ---------- Init ---------- */
  document.addEventListener("DOMContentLoaded", () => {
    paintUser();

    // Hide admin-only sections for agents
    if (!isAdmin) {
      document.querySelector('[data-view="staff"]')?.style && (document.querySelector('[data-view="staff"]').style.display = "none");
    }

    document.querySelectorAll(".nav__item[data-view]").forEach((btn) => {
      btn.addEventListener("click", () => showView(btn.dataset.view));
    });
    document.querySelectorAll("[data-goto]").forEach((btn) => {
      btn.addEventListener("click", () => showView(btn.dataset.goto));
    });

    document.getElementById("logoutBtn")?.addEventListener("click", async () => {
      await Store.logout();
      window.location.href = "connexion.html";
    });

    document.getElementById("clientSearch")?.addEventListener("input", (e) => {
      clearTimeout(window.__cs);
      window.__cs = setTimeout(() => loadClients(e.target.value), 300);
    });

    document.getElementById("opType")?.addEventListener("change", updateOpFields);
    updateOpFields();
    document.getElementById("opForm")?.addEventListener("submit", handleOp);
    document.getElementById("openAccForm")?.addEventListener("submit", handleOpenAcc);
    document.getElementById("opFilter")?.addEventListener("change", (e) => loadOperations(e.target.value));
    document.getElementById("staffReqForm")?.addEventListener("submit", handleStaffReq);
    document.getElementById("pwdForm")?.addEventListener("submit", handlePwd);

    document.querySelectorAll("[data-logfilter]").forEach((p) => {
      p.addEventListener("click", () => {
        document.querySelectorAll("[data-logfilter]").forEach((x) => x.classList.remove("is-active"));
        p.classList.add("is-active");
        loadLogs(p.dataset.logfilter);
      });
    });

    document.getElementById("closeModal")?.addEventListener("click", () => {
      document.getElementById("clientModal").classList.remove("is-open");
    });

    document.getElementById("agentCodeForm")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await Store.admin.updateAgentCode(document.getElementById("newAgentCode").value);
        showToast("Code agent mis à jour");
        loadParams();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
    document.getElementById("adminCodeForm")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await Store.admin.updateAdminCode(document.getElementById("newAdminCode").value);
        showToast("Code administrateur mis à jour");
        loadParams();
      } catch (err) {
        showToast(err.message, "error");
      }
    });

    document.getElementById("exportDbBtn")?.addEventListener("click", async () => {
      try {
        const data = await Store.admin.exportDb();
        const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = "bna-export.json";
        a.click();
      } catch (err) {
        showToast(err.message, "error");
      }
    });

    // Load clients for open-account select
    Store.admin.clients().then((list) => {
      const sel = document.getElementById("oaClient");
      if (sel) {
        sel.innerHTML = list
          .map((c) => `<option value="${c.id}">${c.first_name} ${c.last_name} (${c.customer_number})</option>`)
          .join("");
      }
    }).catch(() => {});

    loadDash();
  });
})();

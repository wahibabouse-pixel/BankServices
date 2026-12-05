/* =============================================================
   BNA — API client & auth store
   ============================================================= */

const API_BASE = window.BNA_API_BASE || "/api";

const Store = (() => {
  const TOKEN_KEY = "bna_token";
  const USER_KEY = "bna_user";

  function getToken() {
    return localStorage.getItem(TOKEN_KEY);
  }

  function getUser() {
    try {
      return JSON.parse(localStorage.getItem(USER_KEY) || "null");
    } catch {
      return null;
    }
  }

  function setSession(token, user) {
    localStorage.setItem(TOKEN_KEY, token);
    localStorage.setItem(USER_KEY, JSON.stringify(user));
  }

  function clearSession() {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
  }

  async function request(path, options = {}) {
    const headers = {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    };
    const token = getToken();
    if (token) headers["Authorization"] = `Bearer ${token}`;

    const res = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers,
    });

    let data = null;
    const ct = res.headers.get("content-type") || "";
    if (ct.includes("application/json")) {
      data = await res.json();
    } else {
      data = await res.text();
    }

    if (!res.ok) {
      const msg =
        (data && (data.detail || data.message || data.error)) ||
        (typeof data === "string" ? data : "Erreur serveur");
      const err = new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
      err.status = res.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  /* ---------- Auth ---------- */
  async function login({ email, password, space, pin, agentCode, adminCode }) {
    const body = {
      email: email.trim().toLowerCase(),
      password,
      space: space || "CLIENT",
    };
    if (space === "CLIENT" && pin) body.pin = pin;
    if (space === "AGENT") body.agent_code = agentCode;
    if (space === "ADMIN") body.admin_code = adminCode;

    const data = await request("/auth/login", {
      method: "POST",
      body: JSON.stringify(body),
    });
    setSession(data.access_token, data.user);
    return data;
  }

  async function logout() {
    try {
      await request("/auth/logout", { method: "POST" });
    } catch (_) {}
    clearSession();
  }

  function requireAuth(expectedRoles = null) {
    const user = getUser();
    const token = getToken();
    if (!user || !token) {
      window.location.href = "connexion.html";
      return null;
    }
    if (expectedRoles && !expectedRoles.includes(user.role)) {
      window.location.href = "connexion.html";
      return null;
    }
    return user;
  }

  /* ---------- Client API ---------- */
  const client = {
    dashboard: () => request("/client/dashboard"),
    accounts: () => request("/client/accounts"),
    accountDetail: (id) => request(`/client/accounts/${id}`),
    transactions: (params = {}) => {
      const q = new URLSearchParams(params).toString();
      return request(`/client/transactions${q ? "?" + q : ""}`);
    },
    transfer: (payload) =>
      request("/client/transfer", { method: "POST", body: JSON.stringify(payload) }),
    deposit: (payload) =>
      request("/client/deposit", { method: "POST", body: JSON.stringify(payload) }),
    withdraw: (payload) =>
      request("/client/withdraw", { method: "POST", body: JSON.stringify(payload) }),
    beneficiaries: () => request("/client/beneficiaries"),
    updateProfile: (payload) =>
      request("/client/profile", { method: "PUT", body: JSON.stringify(payload) }),
    updateDuress: (pin) =>
      request("/client/duress-pin", { method: "PUT", body: JSON.stringify({ pin }) }),
    changePassword: (payload) =>
      request("/client/change-password", { method: "POST", body: JSON.stringify(payload) }),
    securityLogs: () => request("/client/security-logs"),
    statement: (params) => {
      const q = new URLSearchParams(params).toString();
      return request(`/client/statement?${q}`);
    },
  };

  /* ---------- Admin / Agent API ---------- */
  const admin = {
    dashboard: () => request("/admin/dashboard"),
    clients: (q = "") => request(`/admin/clients${q ? "?q=" + encodeURIComponent(q) : ""}`),
    clientDetail: (id) => request(`/admin/clients/${id}`),
    accounts: () => request("/admin/accounts"),
    setAccountStatus: (id, status) =>
      request(`/admin/accounts/${id}/status`, {
        method: "PUT",
        body: JSON.stringify({ status }),
      }),
    operations: (params = {}) => {
      const q = new URLSearchParams(params).toString();
      return request(`/admin/operations${q ? "?" + q : ""}`);
    },
    createOperation: (payload) =>
      request("/admin/operations", { method: "POST", body: JSON.stringify(payload) }),
    openAccount: (payload) =>
      request("/admin/accounts", { method: "POST", body: JSON.stringify(payload) }),
    requests: () => request("/admin/requests"),
    decideRequest: (id, decision) =>
      request(`/admin/requests/${id}`, {
        method: "PUT",
        body: JSON.stringify({ decision }),
      }),
    createRequest: (payload) =>
      request("/admin/requests", { method: "POST", body: JSON.stringify(payload) }),
    logs: (filter = "") =>
      request(`/admin/logs${filter ? "?filter=" + filter : ""}`),
    analysis: () => request("/admin/analysis"),
    staff: () => request("/admin/staff"),
    setStaffStatus: (id, status) =>
      request(`/admin/staff/${id}/status`, {
        method: "PUT",
        body: JSON.stringify({ status }),
      }),
    changePassword: (payload) =>
      request("/admin/change-password", { method: "POST", body: JSON.stringify(payload) }),
    getCodes: () => request("/admin/codes"),
    updateAgentCode: (code) =>
      request("/admin/codes/agent", { method: "PUT", body: JSON.stringify({ code }) }),
    updateAdminCode: (code) =>
      request("/admin/codes/admin", { method: "PUT", body: JSON.stringify({ code }) }),
    exportDb: () => request("/admin/export"),
  };

  /* ---------- Public ---------- */
  const publicApi = {
    demoAccounts: () => request("/auth/demo-accounts"),
    submitRequest: (payload) =>
      request("/auth/account-request", { method: "POST", body: JSON.stringify(payload) }),
  };

  return {
    getToken,
    getUser,
    setSession,
    clearSession,
    request,
    login,
    logout,
    requireAuth,
    client,
    admin,
    public: publicApi,
  };
})();

window.Store = Store;

/**
 * Shared Navigation Bar, Global Debounced Search, Theme Toggle, Auth Modal, and Watchlist Sync.
 */

import { api } from "./api.js";
import {
  coinDetailUrl,
  escapeHtml,
  getGuestWatchlist,
  getPageBasePath,
  initTheme,
  showToast,
  toggleGuestWatchlist,
  toggleTheme,
} from "./utils.js";

let cachedUserWatchlist = null;

export async function getActiveWatchlistIds() {
  if (!api.isAuthenticated()) {
    return getGuestWatchlist();
  }
  if (cachedUserWatchlist !== null) return cachedUserWatchlist;
  try {
    const res = await api.get("/watchlist?include_market_data=false");
    cachedUserWatchlist = res.coin_ids || [];
    return cachedUserWatchlist;
  } catch {
    return getGuestWatchlist();
  }
}

export async function toggleWatchlistCoin(coinId) {
  if (!api.isAuthenticated()) {
    const added = toggleGuestWatchlist(coinId);
    showToast(
      added ? `Added ${coinId} to guest watchlist` : `Removed ${coinId} from guest watchlist`,
      "info"
    );
    return added;
  }
  const current = await getActiveWatchlistIds();
  const exists = current.includes(coinId);
  if (exists) {
    const res = await api.delete(`/watchlist/${encodeURIComponent(coinId)}`);
    cachedUserWatchlist = res.coin_ids || [];
    showToast(`Removed ${coinId} from watchlist`, "info");
    return false;
  } else {
    const res = await api.post("/watchlist", { coin_id: coinId });
    cachedUserWatchlist = res.coin_ids || [];
    showToast(`Added ${coinId} to watchlist`, "success");
    return true;
  }
}

export function renderNavbar(activePage = "dashboard") {
  initTheme();
  const base = getPageBasePath();
  const navContainer = document.getElementById("cp-navbar-root");
  if (!navContainer) return;

  const user = api.getUser();
  const currentTheme = document.documentElement.getAttribute("data-theme") || "dark";

  const links = [
    { key: "dashboard", label: "Dashboard", href: `${base}/index.html` },
    { key: "markets", label: "Cryptocurrencies", href: `${base}/pages/markets.html` },
    { key: "watchlist", label: "Watchlist", href: `${base}/pages/watchlist.html` },
    { key: "trending", label: "Trending", href: `${base}/pages/trending.html` },
    { key: "analytics", label: "Analytics", href: `${base}/pages/analytics.html` },
    { key: "portfolio", label: "Portfolio", href: `${base}/pages/portfolio.html` },
    { key: "alerts", label: "Alerts", href: `${base}/pages/alerts.html` },
  ];

  navContainer.innerHTML = `
    <nav class="navbar navbar-expand-xl cp-navbar sticky-top">
      <div class="container-fluid px-3 px-lg-4">
        <a class="navbar-brand d-flex align-items-center gap-2" href="${base}/index.html">
          <span class="cp-brand-icon"><i class="fa-solid fa-chart-line"></i></span>
          <span>CryptoPulse</span>
        </a>

        <button class="navbar-toggler border-0 text-secondary" type="button" data-bs-toggle="collapse" data-bs-target="#cpMainNav" aria-label="Toggle navigation">
          <i class="fa-solid fa-bars"></i>
        </button>

        <div class="collapse navbar-collapse" id="cpMainNav">
          <ul class="navbar-nav me-auto mb-2 mb-xl-0 gap-1">
            ${links
              .map(
                (l) => `
              <li class="nav-item">
                <a class="nav-link ${activePage === l.key ? "active" : ""}" href="${l.href}">${l.label}</a>
              </li>`
              )
              .join("")}
          </ul>

          <div class="d-flex flex-column flex-xl-row align-items-stretch align-items-xl-center gap-2">
            <div class="cp-search-wrap">
              <i class="fa-solid fa-magnifying-glass cp-search-icon"></i>
              <input
                type="search"
                id="cp-global-search"
                class="form-control cp-search-input"
                placeholder="Search BTC, ETH, Solana..."
                autocomplete="off"
                aria-label="Search cryptocurrencies"
              />
              <div id="cp-search-dropdown" class="cp-search-dropdown" role="listbox"></div>
            </div>

            <div class="d-flex align-items-center gap-2">
              <button id="cp-theme-btn" class="btn btn-outline-secondary btn-sm rounded-3" title="Toggle theme" aria-label="Toggle color theme">
                <i class="fa-solid ${currentTheme === "dark" ? "fa-sun" : "fa-moon"}"></i>
              </button>

              ${
                user
                  ? `
                <div class="dropdown">
                  <button class="btn btn-primary btn-sm rounded-3 dropdown-toggle d-flex align-items-center gap-2" data-bs-toggle="dropdown">
                    <i class="fa-solid fa-user-circle"></i>
                    <span>${escapeHtml(user.username)}</span>
                  </button>
                  <ul class="dropdown-menu dropdown-menu-end bg-dark border-secondary">
                    <li><a class="dropdown-item text-light" href="${base}/pages/portfolio.html"><i class="fa-solid fa-wallet me-2"></i>Portfolio</a></li>
                    <li><a class="dropdown-item text-light" href="${base}/pages/alerts.html"><i class="fa-solid fa-bell me-2"></i>Price Alerts</a></li>
                    <li><hr class="dropdown-divider border-secondary"></li>
                    <li><button id="cp-logout-btn" class="dropdown-item text-danger"><i class="fa-solid fa-right-from-bracket me-2"></i>Logout</button></li>
                  </ul>
                </div>`
                  : `
                <button id="cp-open-auth-btn" class="btn btn-primary btn-sm rounded-3 px-3">
                  <i class="fa-solid fa-right-to-bracket me-1"></i> Sign In
                </button>`
              }
            </div>
          </div>
        </div>
      </div>
    </nav>
  `;

  _attachThemeHandler();
  _attachGlobalSearch();
  _ensureAuthModal(activePage);

  const logoutBtn = document.getElementById("cp-logout-btn");
  if (logoutBtn) {
    logoutBtn.addEventListener("click", () => {
      cachedUserWatchlist = null;
      api.clearSession();
      showToast("Signed out successfully", "info");
      renderNavbar(activePage);
    });
  }

  const openAuthBtn = document.getElementById("cp-open-auth-btn");
  if (openAuthBtn) {
    openAuthBtn.addEventListener("click", () => {
      const modalEl = document.getElementById("cpAuthModal");
      if (modalEl && window.bootstrap) {
        window.bootstrap.Modal.getOrCreateInstance(modalEl).show();
      }
    });
  }
}

function _attachThemeHandler() {
  const btn = document.getElementById("cp-theme-btn");
  if (!btn) return;
  btn.addEventListener("click", () => {
    const next = toggleTheme();
    btn.innerHTML = `<i class="fa-solid ${next === "dark" ? "fa-sun" : "fa-moon"}"></i>`;
  });
}

function _attachGlobalSearch() {
  const input = document.getElementById("cp-global-search");
  const dropdown = document.getElementById("cp-search-dropdown");
  if (!input || !dropdown) return;

  let timer = null;
  let activeIdx = -1;
  let results = [];

  function renderResults() {
    if (!results.length) {
      dropdown.innerHTML = `<div class="p-3 text-secondary small text-center">No matching cryptocurrencies found.</div>`;
      dropdown.classList.add("show");
      return;
    }
    dropdown.innerHTML = results
      .map(
        (c, idx) => `
        <a href="${coinDetailUrl(c.id)}" class="cp-search-item ${idx === activeIdx ? "active" : ""}" data-idx="${idx}">
          <div class="d-flex align-items-center gap-2">
            <img src="${escapeHtml(c.thumb || c.large || "")}" alt="${escapeHtml(c.symbol)}" width="22" height="22" class="rounded-circle" onerror="this.style.display='none'">
            <div>
              <div class="fw-semibold small">${escapeHtml(c.name)}</div>
              <div class="text-secondary" style="font-size:0.72rem">${escapeHtml(c.symbol)}</div>
            </div>
          </div>
          <span class="badge bg-secondary bg-opacity-25 text-secondary">${c.market_cap_rank ? `#${c.market_cap_rank}` : "—"}</span>
        </a>`
      )
      .join("");
    dropdown.classList.add("show");
  }

  input.addEventListener("input", () => {
    const q = input.value.trim();
    clearTimeout(timer);
    activeIdx = -1;
    if (q.length < 2) {
      dropdown.classList.remove("show");
      return;
    }
    timer = setTimeout(async () => {
      try {
        const res = await api.get(`/coins/search?q=${encodeURIComponent(q)}`);
        results = (res.coins || []).slice(0, 8);
        renderResults();
      } catch {
        dropdown.classList.remove("show");
      }
    }, 320);
  });

  input.addEventListener("keydown", (e) => {
    if (!dropdown.classList.contains("show") || !results.length) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      activeIdx = (activeIdx + 1) % results.length;
      renderResults();
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      activeIdx = (activeIdx - 1 + results.length) % results.length;
      renderResults();
    } else if (e.key === "Enter" && activeIdx >= 0) {
      e.preventDefault();
      window.location.href = coinDetailUrl(results[activeIdx].id);
    } else if (e.key === "Escape") {
      dropdown.classList.remove("show");
    }
  });

  document.addEventListener("click", (e) => {
    if (!input.contains(e.target) && !dropdown.contains(e.target)) {
      dropdown.classList.remove("show");
    }
  });
}

function _ensureAuthModal(activePage) {
  if (document.getElementById("cpAuthModal")) return;
  const wrapper = document.createElement("div");
  wrapper.innerHTML = `
    <div class="modal fade" id="cpAuthModal" tabindex="-1" aria-labelledby="cpAuthModalLabel" aria-hidden="true">
      <div class="modal-dialog modal-dialog-centered">
        <div class="modal-content rounded-4">
          <div class="modal-header">
            <h5 class="modal-title fw-bold" id="cpAuthModalLabel">Account Access</h5>
            <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button>
          </div>
          <div class="modal-body">
            <ul class="nav nav-pills nav-fill mb-3" role="tablist">
              <li class="nav-item">
                <button class="nav-link active" data-bs-toggle="pill" data-bs-target="#cpLoginTab" type="button">Sign In</button>
              </li>
              <li class="nav-item">
                <button class="nav-link" data-bs-toggle="pill" data-bs-target="#cpRegisterTab" type="button">Create Account</button>
              </li>
            </ul>
            <div class="tab-content">
              <div class="tab-pane fade show active" id="cpLoginTab">
                <form id="cp-login-form">
                  <div class="mb-3">
                    <label class="form-label small text-secondary">Email or Username</label>
                    <input type="text" class="form-control" name="identifier" required minlength="3">
                  </div>
                  <div class="mb-3">
                    <label class="form-label small text-secondary">Password</label>
                    <input type="password" class="form-control" name="password" required>
                  </div>
                  <div id="cp-login-error" class="text-danger small mb-2 d-none"></div>
                  <button type="submit" class="btn btn-primary w-100">Sign In</button>
                </form>
              </div>
              <div class="tab-pane fade" id="cpRegisterTab">
                <form id="cp-register-form">
                  <div class="mb-3">
                    <label class="form-label small text-secondary">Username</label>
                    <input type="text" class="form-control" name="username" required minlength="3" maxlength="32" pattern="^[a-zA-Z0-9_-]+$">
                  </div>
                  <div class="mb-3">
                    <label class="form-label small text-secondary">Email</label>
                    <input type="email" class="form-control" name="email" required>
                  </div>
                  <div class="mb-3">
                    <label class="form-label small text-secondary">Password (min 8 chars)</label>
                    <input type="password" class="form-control" name="password" required minlength="8">
                  </div>
                  <div id="cp-register-error" class="text-danger small mb-2 d-none"></div>
                  <button type="submit" class="btn btn-primary w-100">Create Account</button>
                </form>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  `;
  document.body.appendChild(wrapper.firstElementChild);

  async function handleAuthSuccess(res) {
    api.setSession(res.access_token, res.user);
    cachedUserWatchlist = null;
    const guestIds = getGuestWatchlist();
    if (guestIds.length) {
      try {
        await api.post("/watchlist/sync", { coin_ids: guestIds });
      } catch {
        // Ignore sync error if any
      }
    }
    const modal = window.bootstrap?.Modal.getInstance(document.getElementById("cpAuthModal"));
    modal?.hide();
    showToast(`Welcome, ${res.user.username}!`, "success");
    renderNavbar(activePage);
  }

  document.getElementById("cp-login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const errEl = document.getElementById("cp-login-error");
    errEl.classList.add("d-none");
    const fd = new FormData(e.target);
    try {
      const res = await api.post("/auth/login", {
        identifier: fd.get("identifier"),
        password: fd.get("password"),
      });
      await handleAuthSuccess(res);
    } catch (err) {
      errEl.textContent = err.message;
      errEl.classList.remove("d-none");
    }
  });

  document.getElementById("cp-register-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const errEl = document.getElementById("cp-register-error");
    errEl.classList.add("d-none");
    const fd = new FormData(e.target);
    try {
      const res = await api.post("/auth/register", {
        username: fd.get("username"),
        email: fd.get("email"),
        password: fd.get("password"),
      });
      await handleAuthSuccess(res);
    } catch (err) {
      errEl.textContent = err.message;
      errEl.classList.remove("d-none");
    }
  });
}

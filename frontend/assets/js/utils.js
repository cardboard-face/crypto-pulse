/**
 * Shared formatting, UI, theme, toast, sparkline, and localStorage helpers.
 */

const THEME_KEY = "cp_theme";
const GUEST_WATCHLIST_KEY = "cp_guest_watchlist";
const RECENT_COINS_KEY = "cp_recent_coins";

export function formatCurrency(value, compact = false) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  const num = Number(value);
  if (compact) {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: "USD",
      notation: "compact",
      maximumFractionDigits: 2,
    }).format(num);
  }
  const abs = Math.abs(num);
  let maxFrac = 2;
  if (abs > 0 && abs < 0.01) maxFrac = 6;
  else if (abs > 0 && abs < 1) maxFrac = 4;
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: maxFrac,
  }).format(num);
}

export function formatNumber(value, compact = false) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  return new Intl.NumberFormat("en-US", {
    notation: compact ? "compact" : "standard",
    maximumFractionDigits: 2,
  }).format(Number(value));
}

export function formatPercent(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  const num = Number(value);
  const sign = num > 0 ? "+" : "";
  return `${sign}${num.toFixed(2)}%`;
}

export function changeClass(value) {
  if (value === null || value === undefined) return "text-secondary";
  return Number(value) >= 0 ? "cp-change-pos" : "cp-change-neg";
}

export function pillClass(value) {
  if (value === null || value === undefined) return "badge bg-secondary";
  return Number(value) >= 0 ? "cp-pill-pos" : "cp-pill-neg";
}

export function formatDateTime(isoOrMs) {
  if (!isoOrMs) return "—";
  const d = new Date(isoOrMs);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function escapeHtml(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

/**
 * Render an inline SVG 7-day sparkline.
 */
export function renderSparklineSvg(prices, width = 120, height = 34) {
  if (!Array.isArray(prices) || prices.length < 2) {
    return `<span class="text-muted small">—</span>`;
  }
  const min = Math.min(...prices);
  const max = Math.max(...prices);
  const range = max - min || 1;
  const stepX = width / (prices.length - 1);
  const points = prices
    .map((p, i) => {
      const x = (i * stepX).toFixed(1);
      const y = (height - 3 - ((p - min) / range) * (height - 6)).toFixed(1);
      return `${x},${y}`;
    })
    .join(" ");
  const isUp = prices[prices.length - 1] >= prices[0];
  const color = isUp ? "#10b981" : "#ef4444";
  return `
    <svg width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" aria-label="7d sparkline">
      <polyline fill="none" stroke="${color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" points="${points}" />
    </svg>
  `;
}

/**
 * Theme management (dark default, optional light).
 */
export function initTheme() {
  const saved = localStorage.getItem(THEME_KEY) || "dark";
  document.documentElement.setAttribute("data-theme", saved);
  return saved;
}

export function toggleTheme() {
  const current = document.documentElement.getAttribute("data-theme") || "dark";
  const next = current === "dark" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", next);
  localStorage.setItem(THEME_KEY, next);
  window.dispatchEvent(new CustomEvent("cp:theme-changed", { detail: { theme: next } }));
  return next;
}

/**
 * Toast notifications.
 */
export function showToast(message, type = "info") {
  let container = document.getElementById("cp-toast-container");
  if (!container) {
    container = document.createElement("div");
    container.id = "cp-toast-container";
    container.className = "cp-toast-container";
    document.body.appendChild(container);
  }

  const colorMap = {
    success: "bg-success text-white",
    danger: "bg-danger text-white",
    warning: "bg-warning text-dark",
    info: "bg-primary text-white",
  };
  const toastEl = document.createElement("div");
  toastEl.className = `toast show align-items-center border-0 shadow ${colorMap[type] || colorMap.info}`;
  toastEl.setAttribute("role", "alert");
  toastEl.innerHTML = `
    <div class="d-flex">
      <div class="toast-body small fw-medium">${escapeHtml(message)}</div>
      <button type="button" class="btn-close btn-close-white me-2 m-auto" aria-label="Close"></button>
    </div>
  `;
  toastEl.querySelector(".btn-close").addEventListener("click", () => toastEl.remove());
  container.appendChild(toastEl);
  setTimeout(() => toastEl.remove(), 4500);
}

/**
 * Guest watchlist in localStorage.
 */
export function getGuestWatchlist() {
  try {
    const raw = localStorage.getItem(GUEST_WATCHLIST_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function setGuestWatchlist(coinIds) {
  localStorage.setItem(GUEST_WATCHLIST_KEY, JSON.stringify([...new Set(coinIds)]));
}

export function toggleGuestWatchlist(coinId) {
  const list = getGuestWatchlist();
  const idx = list.indexOf(coinId);
  if (idx >= 0) {
    list.splice(idx, 1);
    setGuestWatchlist(list);
    return false;
  }
  list.push(coinId);
  setGuestWatchlist(list);
  return true;
}

/**
 * Recently viewed coins in localStorage.
 */
export function addRecentlyViewedCoin(coin) {
  if (!coin || !coin.id) return;
  const list = getRecentlyViewedCoins().filter((c) => c.id !== coin.id);
  list.unshift({
    id: coin.id,
    name: coin.name,
    symbol: coin.symbol,
    image: coin.image,
    price: coin.price ?? null,
    change_24h: coin.change_24h ?? null,
  });
  localStorage.setItem(RECENT_COINS_KEY, JSON.stringify(list.slice(0, 8)));
}

export function getRecentlyViewedCoins() {
  try {
    const raw = localStorage.getItem(RECENT_COINS_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function getPageBasePath() {
  return window.location.pathname.includes("/pages/") ? ".." : ".";
}

export function coinDetailUrl(coinId) {
  const base = getPageBasePath();
  return `${base}/pages/coin.html?id=${encodeURIComponent(coinId)}`;
}

export function renderFreshnessBadge(meta) {
  if (!meta || !meta.last_updated) return "";
  const delayedText = meta.cached ? "Cached (Delayed)" : "Live API";
  return `
    <span class="cp-freshness-badge" title="Provider: ${escapeHtml(meta.provider)}">
      <i class="fa-regular fa-clock text-primary"></i>
      <span>${delayedText} · ${escapeHtml(meta.provider)} · Updated ${formatDateTime(meta.last_updated)}</span>
    </span>
  `;
}

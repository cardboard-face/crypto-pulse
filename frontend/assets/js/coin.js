/**
 * Individual Coin Details Page Controller.
 */

import { api } from "./api.js";
import { getActiveWatchlistIds, renderNavbar, toggleWatchlistCoin } from "./navbar.js";
import {
  addRecentlyViewedCoin,
  changeClass,
  coinDetailUrl,
  escapeHtml,
  formatCurrency,
  formatDateTime,
  formatNumber,
  formatPercent,
  pillClass,
  renderFreshnessBadge,
  showToast,
} from "./utils.js";

renderNavbar("");

const params = new URLSearchParams(window.location.search);
const coinId = (params.get("id") || "bitcoin").trim().toLowerCase();

let chartInstance = null;
let currentDays = "7d";
let currentChartType = "area";
let lastChartPayload = null;
let currentCoinPrice = 0;

function renderChart(payload) {
  const ctx = document.getElementById("cp-coin-chart");
  if (!ctx || !window.Chart || !payload?.prices?.length) return;

  const labels = payload.prices.map(([ts]) => {
    const d = new Date(ts);
    if (currentDays === "1h" || currentDays === "24h") {
      return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    }
    return d.toLocaleDateString([], { month: "short", day: "numeric" });
  });
  const values = payload.prices.map(([, p]) => p);
  const isUp = values[values.length - 1] >= values[0];
  const color = isUp ? "#10b981" : "#ef4444";

  if (chartInstance) chartInstance.destroy();
  chartInstance = new window.Chart(ctx, {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: `${coinId.toUpperCase()} Price (USD)`,
          data: values,
          borderColor: color,
          backgroundColor: currentChartType === "area" ? color + "26" : "transparent",
          borderWidth: 2.2,
          fill: currentChartType === "area",
          tension: 0.25,
          pointRadius: 0,
          pointHoverRadius: 5,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: (ctxItem) => ` ${formatCurrency(ctxItem.parsed.y)}`,
          },
        },
      },
      scales: {
        x: {
          ticks: { color: "#94a3b8", maxTicksLimit: 8 },
          grid: { display: false },
        },
        y: {
          ticks: {
            color: "#94a3b8",
            callback: (v) => formatCurrency(v, v >= 10000),
          },
          grid: { color: "rgba(148,163,184,0.09)" },
        },
      },
    },
  });
}

async function loadChart(days) {
  currentDays = days;
  const loadingEl = document.getElementById("cp-chart-loading");
  const wrapEl = document.getElementById("cp-chart-wrap");
  const noteEl = document.getElementById("cp-chart-note");

  loadingEl.classList.remove("d-none");
  wrapEl.classList.add("d-none");
  noteEl.classList.add("d-none");

  try {
    const res = await api.get(`/coins/${encodeURIComponent(coinId)}/market-chart?days=${encodeURIComponent(days)}`);
    lastChartPayload = res;
    if (res.meta?.note) {
      noteEl.textContent = res.meta.note;
      noteEl.classList.remove("d-none");
    }
    loadingEl.classList.add("d-none");
    wrapEl.classList.remove("d-none");
    renderChart(res);
  } catch (err) {
    loadingEl.classList.add("d-none");
    wrapEl.classList.remove("d-none");
    showToast(`Chart unavailable: ${err.message}`, "warning");
  }
}

async function loadCoinDetails() {
  try {
    const [res, watchlistIds] = await Promise.all([
      api.get(`/coins/${encodeURIComponent(coinId)}`),
      getActiveWatchlistIds(),
    ]);
    const coin = res.data;
    const md = coin.market_data || {};
    currentCoinPrice = md.current_price || 0;
    document.title = `${coin.name} (${coin.symbol}) | CryptoPulse`;

    addRecentlyViewedCoin({
      id: coin.id,
      name: coin.name,
      symbol: coin.symbol,
      image: coin.image,
      price: md.current_price,
      change_24h: md.price_change_percentage_24h,
    });

    const isWatchlisted = watchlistIds.includes(coin.id);

    document.getElementById("cp-coin-header").innerHTML = `
      <div class="d-flex flex-wrap justify-content-between align-items-center gap-3">
        <div class="d-flex align-items-center gap-3">
          <img src="${escapeHtml(coin.image || "")}" alt="${escapeHtml(coin.symbol)}" width="52" height="52" class="rounded-circle">
          <div>
            <div class="d-flex align-items-center gap-2">
              <h1 class="h3 fw-bold mb-0">${escapeHtml(coin.name)}</h1>
              <span class="badge bg-secondary bg-opacity-25 text-secondary">${escapeHtml(coin.symbol)}</span>
              ${coin.market_cap_rank ? `<span class="badge bg-primary bg-opacity-25 text-primary">Rank #${coin.market_cap_rank}</span>` : ""}
            </div>
            <div class="mt-1">${renderFreshnessBadge(res.meta)}</div>
          </div>
        </div>

        <div class="d-flex flex-wrap align-items-center gap-3">
          <div class="text-end">
            <div class="h2 fw-bold mb-0 tabular-nums">${formatCurrency(md.current_price)}</div>
            <span class="${pillClass(md.price_change_percentage_24h)} tabular-nums">
              ${formatPercent(md.price_change_percentage_24h)} (24h)
            </span>
          </div>
          <div class="d-flex gap-2">
            <button id="cp-coin-watchlist-btn" class="btn ${isWatchlisted ? "btn-warning" : "btn-outline-warning"} rounded-3">
              <i class="${isWatchlisted ? "fa-solid" : "fa-regular"} fa-star me-1"></i>
              ${isWatchlisted ? "Watchlisted" : "Watchlist"}
            </button>
            <button id="cp-coin-portfolio-btn" class="btn btn-primary rounded-3">
              <i class="fa-solid fa-plus me-1"></i>Add to Portfolio
            </button>
          </div>
        </div>
      </div>
    `;

    document.getElementById("cp-coin-watchlist-btn").addEventListener("click", async (e) => {
      const btn = e.currentTarget;
      const added = await toggleWatchlistCoin(coin.id);
      btn.className = `btn ${added ? "btn-warning" : "btn-outline-warning"} rounded-3`;
      btn.innerHTML = `<i class="${added ? "fa-solid" : "fa-regular"} fa-star me-1"></i>${added ? "Watchlisted" : "Watchlist"}`;
    });

    document.getElementById("cp-coin-portfolio-btn").addEventListener("click", () => {
      if (!api.isAuthenticated()) {
        showToast("Please sign in to add holdings to your portfolio.", "warning");
        const modalEl = document.getElementById("cpAuthModal");
        if (modalEl && window.bootstrap) window.bootstrap.Modal.getOrCreateInstance(modalEl).show();
        return;
      }
      document.getElementById("cp-qp-price").value = currentCoinPrice || "";
      document.getElementById("cp-qp-date").value = new Date().toISOString().slice(0, 16);
      window.bootstrap.Modal.getOrCreateInstance(document.getElementById("cpQuickPortfolioModal")).show();
    });

    // Performance grid
    const perfItems = [
      { label: "1H", val: md.price_change_percentage_1h },
      { label: "24H", val: md.price_change_percentage_24h },
      { label: "7D", val: md.price_change_percentage_7d },
      { label: "30D", val: md.price_change_percentage_30d },
      { label: "1Y", val: md.price_change_percentage_1y },
    ];
    document.getElementById("cp-perf-grid").innerHTML = perfItems
      .map(
        (p) => `
        <div class="col">
          <div class="p-2 rounded-3" style="background: var(--bg-input);">
            <div class="small text-secondary">${p.label}</div>
            <div class="fw-bold tabular-nums ${changeClass(p.val)}">${formatPercent(p.val)}</div>
          </div>
        </div>`
      )
      .join("");

    // Stats
    const statRows = [
      ["Market Cap", formatCurrency(md.market_cap, true)],
      ["Fully Diluted Valuation", formatCurrency(md.fully_diluted_valuation, true)],
      ["24h Trading Volume", formatCurrency(md.total_volume, true)],
      ["24h High / Low", `${formatCurrency(md.high_24h)} / ${formatCurrency(md.low_24h)}`],
      ["Circulating Supply", `${formatNumber(md.circulating_supply, true)} ${coin.symbol}`],
      ["Total Supply", md.total_supply ? formatNumber(md.total_supply, true) : "—"],
      ["Max Supply", md.max_supply ? formatNumber(md.max_supply, true) : "Unlimited / N/A"],
      ["All-Time High", `${formatCurrency(md.ath)} (${formatDateTime(md.ath_date)})`],
      ["All-Time Low", `${formatCurrency(md.atl)} (${formatDateTime(md.atl_date)})`],
    ];
    document.getElementById("cp-coin-stats").innerHTML = statRows
      .map(
        ([label, val]) => `
        <div class="d-flex justify-content-between py-2 border-bottom" style="border-color: var(--border-color) !important;">
          <span class="small text-secondary">${label}</span>
          <span class="small fw-semibold tabular-nums text-end">${escapeHtml(val)}</span>
        </div>`
      )
      .join("");

    // Links
    const links = coin.links || {};
    const linkBtns = [];
    if (links.homepage) linkBtns.push(`<a href="${escapeHtml(links.homepage)}" target="_blank" rel="noopener" class="btn btn-sm btn-outline-secondary rounded-3"><i class="fa-solid fa-globe me-1"></i>Website</a>`);
    if (links.twitter) linkBtns.push(`<a href="${escapeHtml(links.twitter)}" target="_blank" rel="noopener" class="btn btn-sm btn-outline-secondary rounded-3"><i class="fa-brands fa-x-twitter me-1"></i>X / Twitter</a>`);
    if (links.subreddit) linkBtns.push(`<a href="${escapeHtml(links.subreddit)}" target="_blank" rel="noopener" class="btn btn-sm btn-outline-secondary rounded-3"><i class="fa-brands fa-reddit me-1"></i>Reddit</a>`);
    if (links.github) linkBtns.push(`<a href="${escapeHtml(links.github)}" target="_blank" rel="noopener" class="btn btn-sm btn-outline-secondary rounded-3"><i class="fa-brands fa-github me-1"></i>GitHub</a>`);
    document.getElementById("cp-coin-links").innerHTML = linkBtns.length ? linkBtns.join("") : `<span class="small text-secondary">No official links listed.</span>`;

    // Description (strip HTML tags safely)
    document.getElementById("cp-about-name").textContent = coin.name;
    const rawDesc = coin.description || "No description available from provider.";
    const plainDesc = rawDesc.replace(/<[^>]*>/g, "");
    document.getElementById("cp-coin-description").textContent = plainDesc;

    // Related coins
    api.get("/market/coins?per_page=8&page=1&sparkline=false").then((topRes) => {
      const related = (topRes.data || []).filter((c) => c.id !== coin.id).slice(0, 5);
      document.getElementById("cp-related-coins").innerHTML = related
        .map(
          (r) => `
          <a href="${coinDetailUrl(r.id)}" class="d-flex justify-content-between align-items-center text-decoration-none p-2 rounded-3" style="background: var(--bg-input);">
            <div class="d-flex align-items-center gap-2">
              <img src="${escapeHtml(r.image || "")}" width="22" height="22" class="rounded-circle">
              <span class="small fw-semibold text-body">${escapeHtml(r.name)}</span>
            </div>
            <span class="small tabular-nums ${changeClass(r.price_change_percentage_24h)}">${formatCurrency(r.current_price)}</span>
          </a>`
        )
        .join("");
    });
  } catch (err) {
    const errEl = document.getElementById("cp-coin-error");
    errEl.textContent = `Failed to load coin details: ${err.message}`;
    errEl.classList.remove("d-none");
  }
}

document.getElementById("cp-timeframe-group").addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-days]");
  if (!btn) return;
  document.querySelectorAll("#cp-timeframe-group button").forEach((b) => b.classList.remove("active"));
  btn.classList.add("active");
  loadChart(btn.dataset.days);
});

document.getElementById("cp-chart-type-group").addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-type]");
  if (!btn) return;
  document.querySelectorAll("#cp-chart-type-group button").forEach((b) => b.classList.remove("active"));
  btn.classList.add("active");
  currentChartType = btn.dataset.type;
  if (lastChartPayload) renderChart(lastChartPayload);
});

document.getElementById("cp-quick-portfolio-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  try {
    await api.post("/portfolio/transactions", {
      coin_id: coinId,
      transaction_type: fd.get("transaction_type"),
      quantity: fd.get("quantity"),
      price_per_coin: fd.get("price_per_coin"),
      fee: "0",
      transaction_date: new Date(fd.get("transaction_date")).toISOString(),
    });
    window.bootstrap.Modal.getInstance(document.getElementById("cpQuickPortfolioModal"))?.hide();
    showToast(`Added ${coinId} transaction to portfolio`, "success");
  } catch (err) {
    showToast(err.message, "danger");
  }
});

loadCoinDetails();
loadChart("7d");

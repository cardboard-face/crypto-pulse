/**
 * Main Dashboard Controller.
 */

import { api } from "./api.js";
import { getActiveWatchlistIds, renderNavbar, toggleWatchlistCoin } from "./navbar.js";
import {
  changeClass,
  coinDetailUrl,
  escapeHtml,
  formatCurrency,
  formatNumber,
  formatPercent,
  getRecentlyViewedCoins,
  pillClass,
  renderFreshnessBadge,
  renderSparklineSvg,
} from "./utils.js";

renderNavbar("dashboard");

let btcChartInstance = null;
let ethChartInstance = null;
let domChartInstance = null;

function renderSparkChart(canvasId, prices, color) {
  const ctx = document.getElementById(canvasId);
  if (!ctx || !window.Chart || !prices?.length) return null;

  const labels = prices.map((_, idx) => idx);
  return new window.Chart(ctx, {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          data: prices,
          borderColor: color,
          backgroundColor: color + "22",
          borderWidth: 2,
          fill: true,
          tension: 0.3,
          pointRadius: 0,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false }, tooltip: { mode: "index", intersect: false } },
      scales: {
        x: { display: false },
        y: {
          ticks: {
            color: "#94a3b8",
            maxTicksLimit: 4,
            callback: (v) => formatCurrency(v, v >= 1000),
          },
          grid: { color: "rgba(148,163,184,0.08)" },
        },
      },
    },
  });
}

function renderDominanceChart(btcDom, ethDom) {
  const ctx = document.getElementById("cp-dominance-chart");
  if (!ctx || !window.Chart) return;
  const btc = Number(btcDom || 0);
  const eth = Number(ethDom || 0);
  const others = Math.max(0, 100 - btc - eth);

  if (domChartInstance) domChartInstance.destroy();
  domChartInstance = new window.Chart(ctx, {
    type: "doughnut",
    data: {
      labels: ["Bitcoin", "Ethereum", "Altcoins"],
      datasets: [
        {
          data: [btc.toFixed(1), eth.toFixed(1), others.toFixed(1)],
          backgroundColor: ["#f59e0b", "#6366f1", "#3b82f6"],
          borderWidth: 0,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: "66%",
      plugins: {
        legend: { position: "right", labels: { color: "#94a3b8", boxWidth: 12 } },
      },
    },
  });
}

function renderMoverRows(containerId, coins, isTrending = false) {
  const el = document.getElementById(containerId);
  if (!el) return;
  if (!coins?.length) {
    el.innerHTML = `<div class="text-secondary small text-center py-4">No data available right now.</div>`;
    return;
  }
  el.innerHTML = coins
    .slice(0, 5)
    .map((c) => {
      const pct = c.price_change_percentage_24h;
      const priceVal = typeof c.price === "number" ? c.price : c.current_price;
      const logo = c.image || c.thumb || c.small || "";
      return `
        <a href="${coinDetailUrl(c.id)}" class="d-flex align-items-center justify-content-between text-decoration-none p-2 rounded-3" style="background: var(--bg-input);">
          <div class="d-flex align-items-center gap-2">
            <img src="${escapeHtml(logo)}" alt="${escapeHtml(c.symbol)}" width="24" height="24" class="rounded-circle" onerror="this.style.display='none'">
            <div>
              <div class="fw-semibold small text-body">${escapeHtml(c.name)}</div>
              <div class="text-secondary" style="font-size:0.72rem">${escapeHtml(c.symbol)} ${c.market_cap_rank ? `· #${c.market_cap_rank}` : ""}</div>
            </div>
          </div>
          <div class="text-end">
            <div class="fw-semibold small tabular-nums text-body">${priceVal !== null && priceVal !== undefined ? formatCurrency(priceVal) : "—"}</div>
            <div class="small tabular-nums ${changeClass(pct)}">${formatPercent(pct)}</div>
          </div>
        </a>
      `;
    })
    .join("");
}

function renderRecentlyViewed() {
  const recent = getRecentlyViewedCoins();
  const sec = document.getElementById("cp-recent-section");
  const list = document.getElementById("cp-recent-list");
  if (!recent.length || !sec || !list) return;

  sec.classList.remove("d-none");
  list.innerHTML = recent
    .map(
      (c) => `
      <a href="${coinDetailUrl(c.id)}" class="btn btn-sm btn-outline-secondary rounded-3 d-inline-flex align-items-center gap-2">
        <img src="${escapeHtml(c.image || "")}" width="18" height="18" class="rounded-circle" onerror="this.style.display='none'">
        <span>${escapeHtml(c.symbol)}</span>
      </a>`
    )
    .join("");
}

async function loadDashboard() {
  renderRecentlyViewed();

  try {
    const [globalRes, coinsRes, trendingRes, gainersRes, losersRes, watchlistIds] = await Promise.all([
      api.get("/market/global"),
      api.get("/market/coins?per_page=15&page=1&sparkline=true"),
      api.get("/market/trending").catch(() => null),
      api.get("/market/gainers?limit=5").catch(() => null),
      api.get("/market/losers?limit=5").catch(() => null),
      getActiveWatchlistIds(),
    ]);

    const g = globalRes.data;
    document.getElementById("cp-dashboard-freshness").innerHTML = renderFreshnessBadge(globalRes.meta);

    document.getElementById("cp-global-cards").innerHTML = `
      <div class="col-6 col-md-4 col-xl-2">
        <div class="cp-card p-3 h-100">
          <div class="cp-metric-label mb-1">Market Cap</div>
          <div class="cp-metric-value tabular-nums">${formatCurrency(g.total_market_cap_usd, true)}</div>
          <div class="small tabular-nums ${changeClass(g.market_cap_change_percentage_24h_usd)}">${formatPercent(g.market_cap_change_percentage_24h_usd)} (24h)</div>
        </div>
      </div>
      <div class="col-6 col-md-4 col-xl-2">
        <div class="cp-card p-3 h-100">
          <div class="cp-metric-label mb-1">24h Volume</div>
          <div class="cp-metric-value tabular-nums">${formatCurrency(g.total_volume_24h_usd, true)}</div>
          <div class="small text-secondary">Global spot &amp; derivs</div>
        </div>
      </div>
      <div class="col-6 col-md-4 col-xl-2">
        <div class="cp-card p-3 h-100">
          <div class="cp-metric-label mb-1">BTC Dominance</div>
          <div class="cp-metric-value tabular-nums">${g.btc_dominance ? g.btc_dominance.toFixed(1) + "%" : "—"}</div>
          <div class="small text-warning">Bitcoin share</div>
        </div>
      </div>
      <div class="col-6 col-md-4 col-xl-2">
        <div class="cp-card p-3 h-100">
          <div class="cp-metric-label mb-1">ETH Dominance</div>
          <div class="cp-metric-value tabular-nums">${g.eth_dominance ? g.eth_dominance.toFixed(1) + "%" : "—"}</div>
          <div class="small text-primary">Ethereum share</div>
        </div>
      </div>
      <div class="col-6 col-md-4 col-xl-2">
        <div class="cp-card p-3 h-100">
          <div class="cp-metric-label mb-1">Tracked Coins</div>
          <div class="cp-metric-value tabular-nums">${formatNumber(g.active_cryptocurrencies)}</div>
          <div class="small text-secondary">Active assets</div>
        </div>
      </div>
      <div class="col-6 col-md-4 col-xl-2">
        <div class="cp-card p-3 h-100">
          <div class="cp-metric-label mb-1">Market Trend</div>
          <div class="cp-metric-value">${(g.market_cap_change_percentage_24h_usd || 0) >= 0 ? '<span class="text-success">Bullish</span>' : '<span class="text-danger">Bearish</span>'}</div>
          <div class="small text-secondary">${formatNumber(g.markets)} markets</div>
        </div>
      </div>
    `;

    renderDominanceChart(g.btc_dominance, g.eth_dominance);

    const coins = coinsRes.data || [];
    const btc = coins.find((c) => c.id === "bitcoin");
    const eth = coins.find((c) => c.id === "ethereum");

    if (btc) {
      document.getElementById("cp-btc-price").textContent = formatCurrency(btc.current_price);
      const btcChg = document.getElementById("cp-btc-change");
      btcChg.className = pillClass(btc.price_change_percentage_24h);
      btcChg.textContent = formatPercent(btc.price_change_percentage_24h);
      if (btcChartInstance) btcChartInstance.destroy();
      btcChartInstance = renderSparkChart("cp-btc-chart", btc.sparkline_7d, "#f59e0b");
    }

    if (eth) {
      document.getElementById("cp-eth-price").textContent = formatCurrency(eth.current_price);
      const ethChg = document.getElementById("cp-eth-change");
      ethChg.className = pillClass(eth.price_change_percentage_24h);
      ethChg.textContent = formatPercent(eth.price_change_percentage_24h);
      if (ethChartInstance) ethChartInstance.destroy();
      ethChartInstance = renderSparkChart("cp-eth-chart", eth.sparkline_7d, "#6366f1");
    }

    renderMoverRows("cp-trending-list", trendingRes?.data?.coins || [], true);
    renderMoverRows("cp-gainers-list", gainersRes?.data || []);
    renderMoverRows("cp-losers-list", losersRes?.data || []);

    const tbody = document.getElementById("cp-top-coins-tbody");
    tbody.innerHTML = coins
      .map((c) => {
        const starred = watchlistIds.includes(c.id);
        return `
          <tr>
            <td>
              <button class="cp-star-btn ${starred ? "active" : ""}" data-coin-id="${escapeHtml(c.id)}" title="Toggle watchlist">
                <i class="${starred ? "fa-solid" : "fa-regular"} fa-star"></i>
              </button>
            </td>
            <td class="text-secondary tabular-nums">${c.market_cap_rank ?? "—"}</td>
            <td>
              <a href="${coinDetailUrl(c.id)}" class="cp-coin-link">
                <img src="${escapeHtml(c.image || "")}" alt="${escapeHtml(c.symbol)}" class="cp-coin-logo" onerror="this.style.display='none'">
                <div>
                  <span class="fw-semibold">${escapeHtml(c.name)}</span>
                  <span class="text-secondary small ms-1">${escapeHtml(c.symbol)}</span>
                </div>
              </a>
            </td>
            <td class="text-end fw-semibold tabular-nums">${formatCurrency(c.current_price)}</td>
            <td class="text-end tabular-nums ${changeClass(c.price_change_percentage_1h)}">${formatPercent(c.price_change_percentage_1h)}</td>
            <td class="text-end tabular-nums ${changeClass(c.price_change_percentage_24h)}">${formatPercent(c.price_change_percentage_24h)}</td>
            <td class="text-end tabular-nums ${changeClass(c.price_change_percentage_7d)}">${formatPercent(c.price_change_percentage_7d)}</td>
            <td class="text-end tabular-nums">${formatCurrency(c.market_cap, true)}</td>
            <td class="text-end tabular-nums">${formatCurrency(c.total_volume, true)}</td>
            <td class="text-end">${renderSparklineSvg(c.sparkline_7d)}</td>
          </tr>
        `;
      })
      .join("");

    tbody.querySelectorAll(".cp-star-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const coinId = btn.dataset.coinId;
        const added = await toggleWatchlistCoin(coinId);
        btn.classList.toggle("active", added);
        btn.querySelector("i").className = `${added ? "fa-solid" : "fa-regular"} fa-star`;
      });
    });
  } catch (err) {
    document.getElementById("cp-global-cards").innerHTML = `
      <div class="col-12">
        <div class="alert alert-danger mb-0">
          <i class="fa-solid fa-triangle-exclamation me-2"></i>
          Failed to load market overview: ${escapeHtml(err.message)}. Ensure the FastAPI backend is running on port 8000.
        </div>
      </div>
    `;
  }
}

loadDashboard();

/**
 * Market Analytics Controller.
 */

import { api } from "./api.js";
import { renderNavbar } from "./navbar.js";
import {
  changeClass,
  coinDetailUrl,
  escapeHtml,
  formatCurrency,
  formatPercent,
  renderFreshnessBadge,
} from "./utils.js";

renderNavbar("analytics");

function renderBarChart(canvasId, labels, values, color, labelName) {
  const ctx = document.getElementById(canvasId);
  if (!ctx || !window.Chart) return;
  new window.Chart(ctx, {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: labelName,
          data: values,
          backgroundColor: color,
          borderRadius: 6,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: { label: (c) => ` ${formatCurrency(c.parsed.y, true)}` },
        },
      },
      scales: {
        x: { ticks: { color: "#94a3b8" }, grid: { display: false } },
        y: {
          ticks: { color: "#94a3b8", callback: (v) => formatCurrency(v, true) },
          grid: { color: "rgba(148,163,184,0.08)" },
        },
      },
    },
  });
}

function renderMoversTable(tbodyId, coins) {
  document.getElementById(tbodyId).innerHTML = (coins || [])
    .map(
      (c) => `
      <tr>
        <td>
          <a href="${coinDetailUrl(c.id)}" class="cp-coin-link">
            <img src="${escapeHtml(c.image || "")}" width="22" height="22" class="rounded-circle" onerror="this.style.display='none'">
            <span class="fw-semibold">${escapeHtml(c.name)}</span>
            <span class="text-secondary small">${escapeHtml(c.symbol)}</span>
          </a>
        </td>
        <td class="text-end tabular-nums">${formatCurrency(c.current_price)}</td>
        <td class="text-end tabular-nums ${changeClass(c.price_change_percentage_24h)}">${formatPercent(c.price_change_percentage_24h)}</td>
        <td class="text-end tabular-nums">${formatCurrency(c.total_volume, true)}</td>
      </tr>`
    )
    .join("");
}

async function loadAnalytics() {
  try {
    const [globalRes, top10Res, gainersRes, losersRes, catsRes, sentimentRes] = await Promise.all([
      api.get("/market/global"),
      api.get("/market/coins?per_page=10&page=1&sparkline=false"),
      api.get("/market/gainers?limit=10"),
      api.get("/market/losers?limit=10"),
      api.get("/market/categories?limit=15").catch(() => ({ data: [] })),
      api.get("/market/sentiment").catch(() => ({ data: { available: false } })),
    ]);

    document.getElementById("cp-analytics-freshness").innerHTML = renderFreshnessBadge(globalRes.meta);
    const g = globalRes.data;
    const fng = sentimentRes.data || {};

    document.getElementById("cp-analytics-kpis").innerHTML = `
      <div class="col-6 col-md-3">
        <div class="cp-card p-3 h-100">
          <div class="cp-metric-label mb-1">Total Market Cap</div>
          <div class="cp-metric-value tabular-nums">${formatCurrency(g.total_market_cap_usd, true)}</div>
          <div class="small tabular-nums ${changeClass(g.market_cap_change_percentage_24h_usd)}">${formatPercent(g.market_cap_change_percentage_24h_usd)} (24h)</div>
        </div>
      </div>
      <div class="col-6 col-md-3">
        <div class="cp-card p-3 h-100">
          <div class="cp-metric-label mb-1">24h Global Volume</div>
          <div class="cp-metric-value tabular-nums">${formatCurrency(g.total_volume_24h_usd, true)}</div>
          <div class="small text-secondary">Across tracked markets</div>
        </div>
      </div>
      <div class="col-6 col-md-3">
        <div class="cp-card p-3 h-100">
          <div class="cp-metric-label mb-1">BTC / ETH Dominance</div>
          <div class="cp-metric-value tabular-nums">${g.btc_dominance ? g.btc_dominance.toFixed(1) + "%" : "—"} / ${g.eth_dominance ? g.eth_dominance.toFixed(1) + "%" : "—"}</div>
          <div class="small text-secondary">Market cap share</div>
        </div>
      </div>
      <div class="col-6 col-md-3">
        <div class="cp-card p-3 h-100">
          <div class="cp-metric-label mb-1">Fear &amp; Greed Index</div>
          <div class="cp-metric-value tabular-nums">${fng.available ? `${fng.value}/100 (${escapeHtml(fng.classification)})` : "Unavailable"}</div>
          <div class="small text-secondary">${escapeHtml(fng.provider_attribution || "Alternative.me")}</div>
        </div>
      </div>
    `;

    const top10 = top10Res.data || [];
    renderBarChart(
      "cp-top10-mcap-chart",
      top10.map((c) => c.symbol),
      top10.map((c) => c.market_cap || 0),
      "#3b82f6",
      "Market Cap"
    );
    renderBarChart(
      "cp-top10-vol-chart",
      top10.map((c) => c.symbol),
      top10.map((c) => c.total_volume || 0),
      "#6366f1",
      "24h Volume"
    );

    renderMoversTable("cp-analytics-gainers", gainersRes.data);
    renderMoversTable("cp-analytics-losers", losersRes.data);

    document.getElementById("cp-analytics-categories").innerHTML = (catsRes.data || [])
      .map(
        (cat) => `
        <tr>
          <td class="fw-semibold">${escapeHtml(cat.name)}</td>
          <td class="text-end tabular-nums">${formatCurrency(cat.market_cap, true)}</td>
          <td class="text-end tabular-nums ${changeClass(cat.market_cap_change_24h)}">${formatPercent(cat.market_cap_change_24h)}</td>
          <td class="text-end tabular-nums">${formatCurrency(cat.volume_24h, true)}</td>
        </tr>`
      )
      .join("");
  } catch (err) {
    document.getElementById("cp-analytics-kpis").innerHTML = `<div class="col-12"><div class="alert alert-danger">${escapeHtml(err.message)}</div></div>`;
  }
}

loadAnalytics();

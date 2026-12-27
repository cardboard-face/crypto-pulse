/**
 * Trending & Categories Controller.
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

renderNavbar("trending");

async function loadTrendingAndCategories() {
  try {
    const [trendingRes, categoriesRes] = await Promise.all([
      api.get("/market/trending"),
      api.get("/market/categories?limit=25"),
    ]);

    document.getElementById("cp-trending-freshness").innerHTML = renderFreshnessBadge(trendingRes.meta);
    if (trendingRes.data?.provider_notice) {
      document.getElementById("cp-trending-notice").textContent = trendingRes.data.provider_notice;
    }

    const coins = trendingRes.data?.coins || [];
    const cardsEl = document.getElementById("cp-trending-cards");
    if (!coins.length) {
      cardsEl.innerHTML = `<div class="col-12 text-secondary">No trending coins returned.</div>`;
    } else {
      cardsEl.innerHTML = coins
        .map(
          (c, idx) => `
          <div class="col-sm-6 col-lg-4 col-xl-3">
            <a href="${coinDetailUrl(c.id)}" class="cp-card cp-card-interactive p-3 d-block text-decoration-none h-100">
              <div class="d-flex justify-content-between align-items-start mb-2">
                <div class="d-flex align-items-center gap-2">
                  <img src="${escapeHtml(c.large || c.small || c.thumb || "")}" width="32" height="32" class="rounded-circle" onerror="this.style.display='none'">
                  <div>
                    <div class="fw-bold text-body">${escapeHtml(c.name)}</div>
                    <div class="small text-secondary">${escapeHtml(c.symbol)} ${c.market_cap_rank ? `· Rank #${c.market_cap_rank}` : ""}</div>
                  </div>
                </div>
                <span class="badge bg-warning bg-opacity-25 text-warning">#${idx + 1} Trending</span>
              </div>
              <div class="d-flex justify-content-between align-items-center mt-3">
                <span class="fw-semibold tabular-nums text-body">${typeof c.price === "number" ? formatCurrency(c.price) : "—"}</span>
                <span class="small tabular-nums ${changeClass(c.price_change_percentage_24h)}">${formatPercent(c.price_change_percentage_24h)}</span>
              </div>
            </a>
          </div>`
        )
        .join("");
    }

    const cats = categoriesRes.data || [];
    document.getElementById("cp-categories-tbody").innerHTML = cats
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
    document.getElementById("cp-trending-cards").innerHTML = `<div class="col-12"><div class="alert alert-danger">${escapeHtml(err.message)}</div></div>`;
  }
}

loadTrendingAndCategories();

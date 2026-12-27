/**
 * Cryptocurrency Market Table Controller.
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
  renderFreshnessBadge,
  renderSparklineSvg,
} from "./utils.js";

renderNavbar("markets");

const urlParams = new URLSearchParams(window.location.search);
const state = {
  page: 1,
  per_page: 50,
  sort_by: null,
  sort_dir: "desc",
  search: "",
  min_price: "",
  max_price: "",
  min_market_cap: "",
  trend: urlParams.get("trend") || "",
};

if (state.trend) {
  document.getElementById("filter-trend").value = state.trend;
}

async function loadMarkets() {
  const tbody = document.getElementById("cp-markets-tbody");
  tbody.innerHTML = `<tr><td colspan="11" class="p-4"><div class="cp-skeleton" style="height:280px"></div></td></tr>`;

  const params = new URLSearchParams({
    page: String(state.page),
    per_page: String(state.per_page),
    sparkline: "true",
  });
  if (state.sort_by) {
    params.set("sort_by", state.sort_by);
    params.set("sort_dir", state.sort_dir);
  }
  if (state.search) params.set("search", state.search);
  if (state.min_price) params.set("min_price", state.min_price);
  if (state.max_price) params.set("max_price", state.max_price);
  if (state.min_market_cap) params.set("min_market_cap", state.min_market_cap);
  if (state.trend) params.set("trend", state.trend);

  try {
    const [res, watchlistIds] = await Promise.all([
      api.get(`/market/coins?${params.toString()}`),
      getActiveWatchlistIds(),
    ]);

    document.getElementById("cp-markets-freshness").innerHTML = renderFreshnessBadge(res.meta);
    const coins = res.data || [];

    if (!coins.length) {
      tbody.innerHTML = `
        <tr>
          <td colspan="11" class="text-center py-5 text-secondary">
            <i class="fa-solid fa-filter-circle-xmark fs-3 mb-2 d-block"></i>
            No cryptocurrencies match your filters.
          </td>
        </tr>`;
    } else {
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
              <td class="text-end tabular-nums small text-secondary">${formatNumber(c.circulating_supply, true)} ${escapeHtml(c.symbol)}</td>
              <td class="text-end">${renderSparklineSvg(c.sparkline_7d)}</td>
            </tr>
          `;
        })
        .join("");

      tbody.querySelectorAll(".cp-star-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const added = await toggleWatchlistCoin(btn.dataset.coinId);
          btn.classList.toggle("active", added);
          btn.querySelector("i").className = `${added ? "fa-solid" : "fa-regular"} fa-star`;
        });
      });
    }

    document.getElementById("cp-pagination-info").textContent =
      `Page ${res.pagination.page} · Showing ${res.pagination.total_returned} coins`;
    document.getElementById("cp-prev-page").disabled = state.page <= 1;
    document.getElementById("cp-next-page").disabled = !res.pagination.has_next;
  } catch (err) {
    tbody.innerHTML = `
      <tr>
        <td colspan="11" class="text-center py-4 text-danger">
          <i class="fa-solid fa-triangle-exclamation me-2"></i>${escapeHtml(err.message)}
        </td>
      </tr>`;
  }
}

document.getElementById("cp-markets-filter-form").addEventListener("submit", (e) => {
  e.preventDefault();
  state.page = 1;
  state.search = document.getElementById("filter-search").value.trim();
  state.min_price = document.getElementById("filter-min-price").value;
  state.max_price = document.getElementById("filter-max-price").value;
  state.min_market_cap = document.getElementById("filter-min-mcap").value;
  state.trend = document.getElementById("filter-trend").value;
  state.per_page = Number(document.getElementById("filter-per-page").value);
  loadMarkets();
});

document.getElementById("filter-reset").addEventListener("click", () => {
  document.getElementById("cp-markets-filter-form").reset();
  Object.assign(state, {
    page: 1,
    per_page: 50,
    sort_by: null,
    sort_dir: "desc",
    search: "",
    min_price: "",
    max_price: "",
    min_market_cap: "",
    trend: "",
  });
  loadMarkets();
});

document.querySelectorAll(".cp-sortable").forEach((th) => {
  th.addEventListener("click", () => {
    const col = th.dataset.sort;
    if (state.sort_by === col) {
      state.sort_dir = state.sort_dir === "desc" ? "asc" : "desc";
    } else {
      state.sort_by = col;
      state.sort_dir = col === "rank" ? "asc" : "desc";
    }
    state.page = 1;
    loadMarkets();
  });
});

document.getElementById("cp-prev-page").addEventListener("click", () => {
  if (state.page > 1) {
    state.page -= 1;
    loadMarkets();
  }
});

document.getElementById("cp-next-page").addEventListener("click", () => {
  state.page += 1;
  loadMarkets();
});

loadMarkets();

/**
 * Watchlist Page Controller (MongoDB for authenticated users, localStorage for guests).
 */

import { api } from "./api.js";
import { renderNavbar, toggleWatchlistCoin } from "./navbar.js";
import {
  changeClass,
  coinDetailUrl,
  escapeHtml,
  formatCurrency,
  formatPercent,
  getGuestWatchlist,
  renderSparklineSvg,
} from "./utils.js";

renderNavbar("watchlist");

async function loadWatchlist() {
  const modeNote = document.getElementById("cp-watchlist-mode-note");
  const tbody = document.getElementById("cp-watchlist-tbody");
  const isAuth = api.isAuthenticated();

  modeNote.textContent = isAuth
    ? "Synced to your account in MongoDB."
    : "Guest mode: saved in browser localStorage. Sign in to sync across devices.";

  try {
    let coins = [];
    if (isAuth) {
      const res = await api.get("/watchlist?include_market_data=true");
      coins = res.coins || [];
    } else {
      const guestIds = getGuestWatchlist();
      if (guestIds.length) {
        const res = await api.get(`/market/coins?ids=${encodeURIComponent(guestIds.join(","))}&per_page=100&sparkline=true`);
        coins = res.data || [];
      }
    }

    if (!coins.length) {
      tbody.innerHTML = `
        <tr>
          <td colspan="8" class="text-center py-5 text-secondary">
            <i class="fa-regular fa-star fs-2 mb-2 d-block text-warning"></i>
            Your watchlist is empty. Star any coin from the Markets page to track it here.
          </td>
        </tr>`;
      return;
    }

    tbody.innerHTML = coins
      .map(
        (c) => `
        <tr>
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
          <td class="text-end tabular-nums ${changeClass(c.price_change_percentage_24h)}">${formatPercent(c.price_change_percentage_24h)}</td>
          <td class="text-end tabular-nums ${changeClass(c.price_change_percentage_7d)}">${formatPercent(c.price_change_percentage_7d)}</td>
          <td class="text-end tabular-nums">${formatCurrency(c.market_cap, true)}</td>
          <td class="text-end">${renderSparklineSvg(c.sparkline_7d)}</td>
          <td class="text-end">
            <button class="btn btn-sm btn-outline-danger rounded-3 cp-remove-wl" data-coin-id="${escapeHtml(c.id)}">
              <i class="fa-solid fa-trash-can"></i>
            </button>
          </td>
        </tr>`
      )
      .join("");

    tbody.querySelectorAll(".cp-remove-wl").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await toggleWatchlistCoin(btn.dataset.coinId);
        loadWatchlist();
      });
    });
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="8" class="text-center py-4 text-danger">${escapeHtml(err.message)}</td></tr>`;
  }
}

window.addEventListener("cp:auth-changed", loadWatchlist);
loadWatchlist();

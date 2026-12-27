/**
 * Portfolio Tracker Controller.
 */

import { api } from "./api.js";
import { renderNavbar } from "./navbar.js";
import {
  changeClass,
  coinDetailUrl,
  escapeHtml,
  formatCurrency,
  formatDateTime,
  formatPercent,
  showToast,
} from "./utils.js";

renderNavbar("portfolio");

let allocChart = null;
let perfChart = null;

function renderAllocationChart(holdings) {
  const ctx = document.getElementById("cp-alloc-chart");
  if (!ctx || !window.Chart) return;
  if (allocChart) allocChart.destroy();
  if (!holdings.length) return;

  const palette = ["#3b82f6", "#10b981", "#f59e0b", "#6366f1", "#ec4899", "#14b8a6", "#8b5cf6"];
  allocChart = new window.Chart(ctx, {
    type: "doughnut",
    data: {
      labels: holdings.map((h) => h.symbol),
      datasets: [
        {
          data: holdings.map((h) => Number(h.current_value || 0)),
          backgroundColor: holdings.map((_, i) => palette[i % palette.length]),
          borderWidth: 0,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: "65%",
      plugins: { legend: { position: "right", labels: { color: "#94a3b8", boxWidth: 12 } } },
    },
  });
}

function renderPerformanceChart(series) {
  const ctx = document.getElementById("cp-perf-chart");
  if (!ctx || !window.Chart) return;
  if (perfChart) perfChart.destroy();
  if (!series?.length) return;

  perfChart = new window.Chart(ctx, {
    type: "line",
    data: {
      labels: series.map((p) => p.date.slice(5, 10)),
      datasets: [
        {
          label: "Portfolio Value (USD)",
          data: series.map((p) => Number(p.value_usd)),
          borderColor: "#3b82f6",
          backgroundColor: "rgba(59,130,246,0.16)",
          borderWidth: 2,
          fill: true,
          tension: 0.25,
          pointRadius: 0,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { color: "#94a3b8", maxTicksLimit: 8 }, grid: { display: false } },
        y: {
          ticks: { color: "#94a3b8", callback: (v) => formatCurrency(v, v >= 10000) },
          grid: { color: "rgba(148,163,184,0.08)" },
        },
      },
    },
  });
}

async function loadPortfolio() {
  const authWall = document.getElementById("cp-portfolio-auth-wall");
  const content = document.getElementById("cp-portfolio-content");

  if (!api.isAuthenticated()) {
    authWall.classList.remove("d-none");
    content.classList.add("d-none");
    return;
  }

  authWall.classList.add("d-none");
  content.classList.remove("d-none");

  try {
    const [portRes, perfRes] = await Promise.all([
      api.get("/portfolio"),
      api.get("/portfolio/performance?days=30").catch(() => ({ series: [] })),
    ]);

    document.getElementById("cp-portfolio-disclaimer").textContent = portRes.valuation_disclaimer;

    document.getElementById("cp-portfolio-summary").innerHTML = `
      <div class="col-6 col-lg-3">
        <div class="cp-card p-3">
          <div class="cp-metric-label mb-1">Current Value</div>
          <div class="cp-metric-value tabular-nums">${formatCurrency(portRes.total_current_value)}</div>
        </div>
      </div>
      <div class="col-6 col-lg-3">
        <div class="cp-card p-3">
          <div class="cp-metric-label mb-1">Total Invested</div>
          <div class="cp-metric-value tabular-nums">${formatCurrency(portRes.total_invested)}</div>
        </div>
      </div>
      <div class="col-6 col-lg-3">
        <div class="cp-card p-3">
          <div class="cp-metric-label mb-1">Unrealized P/L</div>
          <div class="cp-metric-value tabular-nums ${changeClass(portRes.total_unrealized_pnl)}">
            ${formatCurrency(portRes.total_unrealized_pnl)}
            <span class="fs-6">(${formatPercent(portRes.total_unrealized_pnl_pct)})</span>
          </div>
        </div>
      </div>
      <div class="col-6 col-lg-3">
        <div class="cp-card p-3">
          <div class="cp-metric-label mb-1">Realized P/L</div>
          <div class="cp-metric-value tabular-nums ${changeClass(portRes.total_realized_pnl)}">${formatCurrency(portRes.total_realized_pnl)}</div>
        </div>
      </div>
    `;

    renderAllocationChart(portRes.holdings || []);
    renderPerformanceChart(perfRes.series || []);

    const holdingsBody = document.getElementById("cp-holdings-tbody");
    if (!portRes.holdings.length) {
      holdingsBody.innerHTML = `<tr><td colspan="9" class="text-center py-4 text-secondary">No holdings yet. Add a buy transaction to get started.</td></tr>`;
    } else {
      holdingsBody.innerHTML = portRes.holdings
        .map(
          (h) => `
          <tr>
            <td>
              <a href="${coinDetailUrl(h.coin_id)}" class="cp-coin-link">
                <img src="${escapeHtml(h.image || "")}" width="24" height="24" class="rounded-circle" onerror="this.style.display='none'">
                <span class="fw-semibold">${escapeHtml(h.name)}</span>
                <span class="text-secondary small">${escapeHtml(h.symbol)}</span>
              </a>
            </td>
            <td class="text-end tabular-nums">${escapeHtml(h.quantity)}</td>
            <td class="text-end tabular-nums">${formatCurrency(h.average_buy_price)}</td>
            <td class="text-end tabular-nums">${formatCurrency(h.current_price)}</td>
            <td class="text-end tabular-nums">${formatCurrency(h.total_invested)}</td>
            <td class="text-end fw-semibold tabular-nums">${formatCurrency(h.current_value)}</td>
            <td class="text-end tabular-nums ${changeClass(h.unrealized_pnl)}">
              ${formatCurrency(h.unrealized_pnl)} (${formatPercent(h.unrealized_pnl_pct)})
            </td>
            <td class="text-end tabular-nums ${changeClass(h.realized_pnl)}">${formatCurrency(h.realized_pnl)}</td>
            <td class="text-end tabular-nums">${h.allocation_pct ? h.allocation_pct + "%" : "—"}</td>
          </tr>`
        )
        .join("");
    }

    const txBody = document.getElementById("cp-tx-tbody");
    if (!portRes.transactions.length) {
      txBody.innerHTML = `<tr><td colspan="8" class="text-center py-4 text-secondary">No transactions recorded.</td></tr>`;
    } else {
      txBody.innerHTML = portRes.transactions
        .map(
          (t) => `
          <tr>
            <td class="small text-secondary">${formatDateTime(t.transaction_date)}</td>
            <td class="fw-semibold">${escapeHtml(t.coin_id)}</td>
            <td><span class="badge ${t.transaction_type === "buy" ? "bg-success" : "bg-danger"}">${t.transaction_type.toUpperCase()}</span></td>
            <td class="text-end tabular-nums">${escapeHtml(t.quantity)}</td>
            <td class="text-end tabular-nums">${formatCurrency(t.price_per_coin)}</td>
            <td class="text-end tabular-nums">${formatCurrency(t.fee)}</td>
            <td class="text-end fw-semibold tabular-nums">${formatCurrency(t.total_cost)}</td>
            <td class="text-end">
              <button class="btn btn-sm btn-outline-secondary me-1 cp-edit-tx" data-tx='${escapeHtml(JSON.stringify(t))}'><i class="fa-solid fa-pen"></i></button>
              <button class="btn btn-sm btn-outline-danger cp-del-tx" data-id="${escapeHtml(t.id)}"><i class="fa-solid fa-trash"></i></button>
            </td>
          </tr>`
        )
        .join("");

      txBody.querySelectorAll(".cp-edit-tx").forEach((btn) => {
        btn.addEventListener("click", () => {
          const t = JSON.parse(btn.dataset.tx);
          document.getElementById("cpTxModalTitle").textContent = "Edit Transaction";
          document.getElementById("tx-id").value = t.id;
          document.getElementById("tx-coin-id").value = t.coin_id;
          document.getElementById("tx-type").value = t.transaction_type;
          document.getElementById("tx-qty").value = t.quantity;
          document.getElementById("tx-price").value = t.price_per_coin;
          document.getElementById("tx-fee").value = t.fee;
          document.getElementById("tx-date").value = new Date(t.transaction_date).toISOString().slice(0, 16);
          document.getElementById("tx-notes").value = t.notes || "";
          window.bootstrap.Modal.getOrCreateInstance(document.getElementById("cpTxModal")).show();
        });
      });

      txBody.querySelectorAll(".cp-del-tx").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            await api.delete(`/portfolio/transactions/${encodeURIComponent(btn.dataset.id)}`);
            showToast("Transaction deleted", "info");
            loadPortfolio();
          } catch (err) {
            showToast(err.message, "danger");
          }
        });
      });
    }
  } catch (err) {
    showToast(err.message, "danger");
  }
}

document.getElementById("cp-add-tx-btn").addEventListener("click", () => {
  if (!api.isAuthenticated()) {
    window.bootstrap.Modal.getOrCreateInstance(document.getElementById("cpAuthModal")).show();
    return;
  }
  document.getElementById("cpTxModalTitle").textContent = "Add Transaction";
  document.getElementById("cp-tx-form").reset();
  document.getElementById("tx-id").value = "";
  document.getElementById("tx-date").value = new Date().toISOString().slice(0, 16);
  window.bootstrap.Modal.getOrCreateInstance(document.getElementById("cpTxModal")).show();
});

document.getElementById("cp-portfolio-signin-btn").addEventListener("click", () => {
  window.bootstrap.Modal.getOrCreateInstance(document.getElementById("cpAuthModal")).show();
});

document.getElementById("cp-tx-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  const txId = fd.get("tx_id");
  const body = {
    coin_id: fd.get("coin_id"),
    transaction_type: fd.get("transaction_type"),
    quantity: fd.get("quantity"),
    price_per_coin: fd.get("price_per_coin"),
    fee: fd.get("fee") || "0",
    transaction_date: new Date(fd.get("transaction_date")).toISOString(),
    notes: fd.get("notes") || null,
  };
  try {
    if (txId) {
      await api.put(`/portfolio/transactions/${encodeURIComponent(txId)}`, body);
      showToast("Transaction updated", "success");
    } else {
      await api.post("/portfolio/transactions", body);
      showToast("Transaction added", "success");
    }
    window.bootstrap.Modal.getInstance(document.getElementById("cpTxModal"))?.hide();
    loadPortfolio();
  } catch (err) {
    showToast(err.message, "danger");
  }
});

window.addEventListener("cp:auth-changed", loadPortfolio);
loadPortfolio();

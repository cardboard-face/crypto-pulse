/**
 * Price Alerts Controller.
 */

import { api } from "./api.js";
import { renderNavbar } from "./navbar.js";
import { escapeHtml, formatCurrency, formatDateTime, showToast } from "./utils.js";

renderNavbar("alerts");

const CONDITION_LABELS = {
  above: "Price >= ",
  below: "Price <= ",
  pct_change_above: "24h % >= ",
  pct_change_below: "24h % <= ",
};

function formatTarget(condition, val) {
  return condition.startsWith("pct") ? `${val}%` : formatCurrency(val);
}

async function loadAlerts() {
  const authWall = document.getElementById("cp-alerts-auth-wall");
  const content = document.getElementById("cp-alerts-content");

  if (!api.isAuthenticated()) {
    authWall.classList.remove("d-none");
    content.classList.add("d-none");
    return;
  }

  authWall.classList.add("d-none");
  content.classList.remove("d-none");

  try {
    const alerts = await api.get("/alerts");
    const active = alerts.filter((a) => a.status === "active");
    const triggered = alerts.filter((a) => a.status === "triggered");

    const banner = document.getElementById("cp-triggered-banner");
    if (triggered.length) {
      banner.innerHTML = `<i class="fa-solid fa-bell me-2"></i>You have <strong>${triggered.length}</strong> triggered price alert(s).`;
      banner.classList.remove("d-none");
    } else {
      banner.classList.add("d-none");
    }

    const activeBody = document.getElementById("cp-active-alerts-tbody");
    activeBody.innerHTML = active.length
      ? active
          .map(
            (a) => `
            <tr>
              <td class="fw-semibold">${escapeHtml(a.coin_id)}</td>
              <td class="small text-secondary">${CONDITION_LABELS[a.condition] || a.condition}</td>
              <td class="text-end tabular-nums fw-semibold">${formatTarget(a.condition, a.target_value)}</td>
              <td class="text-end">
                <button class="btn btn-sm btn-outline-danger cp-del-alert" data-id="${escapeHtml(a.id)}"><i class="fa-solid fa-trash"></i></button>
              </td>
            </tr>`
          )
          .join("")
      : `<tr><td colspan="4" class="text-center py-4 text-secondary">No active alerts.</td></tr>`;

    const trigBody = document.getElementById("cp-triggered-alerts-tbody");
    trigBody.innerHTML = triggered.length
      ? triggered
          .map(
            (a) => `
            <tr>
              <td class="fw-semibold">${escapeHtml(a.coin_id)}</td>
              <td class="small text-secondary">${CONDITION_LABELS[a.condition] || a.condition} ${formatTarget(a.condition, a.target_value)}</td>
              <td class="text-end tabular-nums text-success fw-semibold">${formatCurrency(a.triggered_price)}</td>
              <td class="text-end small text-secondary">${formatDateTime(a.triggered_at)}</td>
              <td class="text-end">
                <button class="btn btn-sm btn-outline-danger cp-del-alert" data-id="${escapeHtml(a.id)}"><i class="fa-solid fa-trash"></i></button>
              </td>
            </tr>`
          )
          .join("")
      : `<tr><td colspan="5" class="text-center py-4 text-secondary">No triggered alerts yet.</td></tr>`;

    document.querySelectorAll(".cp-del-alert").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await api.delete(`/alerts/${encodeURIComponent(btn.dataset.id)}`);
          showToast("Alert deleted", "info");
          loadAlerts();
        } catch (err) {
          showToast(err.message, "danger");
        }
      });
    });
  } catch (err) {
    showToast(err.message, "danger");
  }
}

document.getElementById("cp-new-alert-btn").addEventListener("click", () => {
  if (!api.isAuthenticated()) {
    window.bootstrap.Modal.getOrCreateInstance(document.getElementById("cpAuthModal")).show();
    return;
  }
  document.getElementById("cp-alert-form").reset();
  window.bootstrap.Modal.getOrCreateInstance(document.getElementById("cpAlertModal")).show();
});

document.getElementById("cp-alerts-signin-btn").addEventListener("click", () => {
  window.bootstrap.Modal.getOrCreateInstance(document.getElementById("cpAuthModal")).show();
});

document.getElementById("cp-alert-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  try {
    await api.post("/alerts", {
      coin_id: fd.get("coin_id"),
      condition: fd.get("condition"),
      target_value: Number(fd.get("target_value")),
      note: fd.get("note") || null,
    });
    window.bootstrap.Modal.getInstance(document.getElementById("cpAlertModal"))?.hide();
    showToast("Price alert created", "success");
    loadAlerts();
  } catch (err) {
    showToast(err.message, "danger");
  }
});

window.addEventListener("cp:auth-changed", loadAlerts);
loadAlerts();

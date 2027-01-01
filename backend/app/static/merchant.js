// Merchant Growth Dashboard Client Script (Dynamic Metrics & Approvals)

const MerchantAPI = {
  async getMetrics() {
    const res = await fetch("/api/v1/merchant/metrics");
    if (!res.ok) {
      throw new Error(`HTTP ${res.status} (${res.statusText})`);
    }
    return res.json();
  },
  async getSettings() {
    const res = await fetch("/api/v1/merchant/settings");
    if (!res.ok) {
      throw new Error(`HTTP ${res.status} (${res.statusText})`);
    }
    return res.json();
  },
  async updateSettings(settings) {
    const res = await fetch("/api/v1/merchant/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(settings)
    });
    if (!res.ok) {
      throw new Error(`HTTP ${res.status} (${res.statusText})`);
    }
    return res.json();
  },
  async getApprovals() {
    const res = await fetch("/api/v1/merchant/approvals");
    if (!res.ok) {
      throw new Error(`HTTP ${res.status} (${res.statusText})`);
    }
    return res.json();
  },
  async resolveApproval(requestId, action, notes = "") {
    const res = await fetch(`/api/v1/merchant/approvals/${requestId}/resolve?action=${action}&notes=${encodeURIComponent(notes)}`, {
      method: "POST"
    });
    if (!res.ok) {
      throw new Error(`HTTP ${res.status} (${res.statusText})`);
    }
    return res.json();
  },
  async getAuditEntries(limit = 20) {
    const res = await fetch(`/api/v1/merchant/audit-ledger?limit=${limit}`);
    if (!res.ok) {
      throw new Error(`HTTP ${res.status} (${res.statusText})`);
    }
    return res.json();
  }
};

function showToast(message, type = "info") {
  const container = document.getElementById("toast-container");
  if (!container) return;
  const toast = document.createElement("div");
  const colors = {
    info: "bg-slate-900 text-white border-slate-800",
    success: "bg-emerald-800 text-white border-emerald-700",
    warning: "bg-amber-800 text-white border-amber-700",
    error: "bg-rose-800 text-white border-rose-700"
  };

  toast.className = `px-4 py-3 rounded-xl border text-xs font-medium shadow-lg flex items-center gap-2 transform transition-all duration-200 translate-y-2 opacity-0 ${colors[type] || colors.info}`;
  toast.innerHTML = `<span>${message}</span>`;
  container.appendChild(toast);

  setTimeout(() => toast.classList.remove("translate-y-2", "opacity-0"), 10);
  setTimeout(() => {
    toast.classList.add("opacity-0", "translate-y-2");
    setTimeout(() => toast.remove(), 250);
  }, 3500);
}

// Animate numbers smoothly
function animateValue(id, start, end, duration, formatFn) {
  const obj = document.getElementById(id);
  if (!obj) return;
  
  if (duration === 0) {
    obj.textContent = formatFn(end);
    return;
  }

  let startTimestamp = null;
  const step = (timestamp) => {
    if (!startTimestamp) startTimestamp = timestamp;
    const progress = Math.min((timestamp - startTimestamp) / duration, 1);
    const current = start + (end - start) * progress;
    obj.textContent = formatFn(current);
    if (progress < 1) {
      window.requestAnimationFrame(step);
    }
  };
  window.requestAnimationFrame(step);
}

async function loadMetrics() {
  try {
    const m = await MerchantAPI.getMetrics();
    
    // Animate revenue & telemetry metrics
    animateValue("metric-total-rev", 0, m.total_revenue, 400, (v) => `₹${v.toLocaleString('en-IN', {minimumFractionDigits: 2, maximumFractionDigits: 2})}`);
    const totOrdersEl = document.getElementById("metric-total-orders");
    if (totOrdersEl) totOrdersEl.textContent = m.total_orders_count;
    
    animateValue("metric-ai-aov", 0, m.ai_upsold_aov, 400, (v) => `₹${v.toLocaleString('en-IN', {minimumFractionDigits: 2, maximumFractionDigits: 2})}`);
    const stdAovEl = document.getElementById("metric-std-aov");
    if (stdAovEl) stdAovEl.textContent = `₹${m.standard_aov.toLocaleString('en-IN', {minimumFractionDigits: 2})}`;
    
    const liftBadge = document.getElementById("metric-aov-lift-badge");
    if (liftBadge) {
      liftBadge.textContent = `${m.aov_lift_pct >= 0 ? '+' : ''}${m.aov_lift_pct.toFixed(1)}% Lift`;
      if (m.aov_lift_pct >= 0) {
        liftBadge.className = "px-2 py-0.5 rounded-md bg-emerald-50 text-emerald-700 border border-emerald-200 text-[11px] font-bold font-mono";
      } else {
        liftBadge.className = "px-2 py-0.5 rounded-md bg-rose-50 text-rose-700 border border-rose-200 text-[11px] font-bold font-mono";
      }
    }

    animateValue("metric-ai-rev", 0, m.ai_attributed_revenue, 400, (v) => `₹${v.toLocaleString('en-IN', {minimumFractionDigits: 2, maximumFractionDigits: 2})}`);
    const aiOrdersEl = document.getElementById("metric-ai-orders-count");
    if (aiOrdersEl) aiOrdersEl.textContent = m.ai_upsold_orders_count;

    const recRateEl = document.getElementById("metric-recovery-rate");
    if (recRateEl) recRateEl.textContent = `${m.recovery_rate_pct.toFixed(1)}%`;
    const recCountEl = document.getElementById("metric-recovered-count");
    if (recCountEl) recCountEl.textContent = m.recovered_payments_count;
    const failCountEl = document.getElementById("metric-failures-count");
    if (failCountEl) failCountEl.textContent = m.payment_failures_count;

    const lastCalcEl = document.getElementById("last-calculated-at");
    if (lastCalcEl) lastCalcEl.textContent = `Updated: ${new Date(m.calculated_at).toLocaleTimeString()}`;
  } catch (err) {
    console.error("[MerchantDashboard] loadMetrics error:", err);
    showToast("Unable to load live telemetry: " + err.message, "error");
  }
}

async function loadSettings() {
  try {
    const s = await MerchantAPI.getSettings();
    const maxDiscInput = document.getElementById("input-max-discount");
    const maxDiscLabel = document.getElementById("label-max-discount");
    if (maxDiscInput) maxDiscInput.value = s.max_discount_pct;
    if (maxDiscLabel) maxDiscLabel.textContent = `${s.max_discount_pct.toFixed(1)}%`;

    const minMarginInput = document.getElementById("input-min-margin");
    const minMarginLabel = document.getElementById("label-min-margin");
    if (minMarginInput) minMarginInput.value = s.min_gross_margin_pct;
    if (minMarginLabel) minMarginLabel.textContent = `${s.min_gross_margin_pct.toFixed(1)}%`;

    const highValInput = document.getElementById("input-high-value");
    const highValLabel = document.getElementById("label-high-value");
    if (highValInput) highValInput.value = s.high_value_threshold_inr;
    if (highValLabel) highValLabel.textContent = `₹${s.high_value_threshold_inr.toLocaleString('en-IN')}`;

    const recDiscInput = document.getElementById("input-recovery-discount");
    const recDiscLabel = document.getElementById("label-recovery-discount");
    if (recDiscInput) recDiscInput.value = s.recovery_discount_pct;
    if (recDiscLabel) recDiscLabel.textContent = `${s.recovery_discount_pct.toFixed(1)}%`;
  } catch (err) {
    console.error("[MerchantDashboard] loadSettings error:", err);
    showToast("Unable to load settings: " + err.message, "error");
  }
}

async function loadApprovals() {
  try {
    const approvals = await MerchantAPI.getApprovals();
    const container = document.getElementById("approvals-container");
    const badge = document.getElementById("approvals-count-badge");
    if (!container) return;
    
    const pendingList = (approvals || []).filter(a => a.status === "PENDING");
    if (badge) badge.textContent = `${pendingList.length} Pending`;

    if (pendingList.length === 0) {
      container.innerHTML = `
        <div class="py-14 text-center text-slate-400 space-y-2 animate-fade-in">
          <i data-lucide="check-circle" class="w-6 h-6 mx-auto text-emerald-500"></i>
          <p class="text-xs font-medium text-slate-600">No pending approvals</p>
          <p class="text-xs text-slate-400">All customer carts are operating safely within automated guardrails.</p>
        </div>
      `;
      window.lucide?.createIcons();
      return;
    }

    container.innerHTML = pendingList.map((a, i) => `
      <div class="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3 animate-slide-up" style="animation-delay: ${i * 50}ms;">
        <div class="flex items-center justify-between">
          <div class="flex items-center gap-2">
            <span class="px-2 py-0.5 rounded bg-amber-50 text-amber-700 border border-amber-200 text-[10px] font-bold font-mono">
              HIGH-VALUE GATING
            </span>
            <span class="text-xs text-slate-600 font-mono font-semibold">${a.request_id}</span>
          </div>
          <span class="text-[11px] text-slate-400 font-mono">${new Date(a.created_at).toLocaleTimeString()}</span>
        </div>

        <div class="grid grid-cols-2 sm:grid-cols-4 gap-2 bg-white p-3 rounded-lg border border-slate-200/80 text-xs font-mono text-slate-700">
          <div>
            <div class="text-slate-400 text-[10px] font-sans">Cart Total:</div>
            <div class="font-bold text-slate-900">₹${a.original_total.toLocaleString('en-IN')}</div>
          </div>
          <div>
            <div class="text-slate-400 text-[10px] font-sans">Proposed Discount:</div>
            <div class="font-bold text-amber-600">${a.decision_slip.approved_discount_pct.toFixed(1)}%</div>
          </div>
          <div>
            <div class="text-slate-400 text-[10px] font-sans">Final Price:</div>
            <div class="font-bold text-[#0c6cf2]">₹${a.decision_slip.final_total.toLocaleString('en-IN')}</div>
          </div>
          <div>
            <div class="text-slate-400 text-[10px] font-sans">Resulting Margin:</div>
            <div class="font-bold text-emerald-600">${a.decision_slip.gross_margin_pct.toFixed(1)}%</div>
          </div>
        </div>

        <div class="text-xs text-slate-600 bg-white p-2.5 rounded border border-slate-200">
          <strong class="text-slate-800">Items:</strong> ${a.cart_items.map(i => `${i.product_name} (x${i.quantity})`).join(', ')}
        </div>

        <div class="flex items-center justify-end gap-2 pt-1 border-t border-slate-200/60">
          <button 
            onclick="handleResolveApproval('${a.request_id}', 'REJECT')" 
            class="px-3.5 py-1.5 rounded-lg bg-white hover:bg-slate-100 border border-slate-200 text-slate-700 text-xs font-semibold transition-all active:scale-95"
          >
            Reject
          </button>
          <button 
            onclick="handleResolveApproval('${a.request_id}', 'APPROVE')" 
            class="px-4 py-1.5 rounded-lg bg-[#0c6cf2] hover:bg-[#0a58c7] text-white text-xs font-semibold shadow-xs transition-all active:scale-95"
          >
            Approve Order
          </button>
        </div>
      </div>
    `).join('');

    window.lucide?.createIcons();
  } catch (err) {
    console.error("[MerchantDashboard] loadApprovals error:", err);
    showToast("Unable to load approvals: " + err.message, "error");
  }
}

async function handleResolveApproval(requestId, action) {
  try {
    const res = await MerchantAPI.resolveApproval(requestId, action, "Resolved via Merchant Copilot UI");
    if (res.success) {
      showToast(`Approval request ${action.toLowerCase()}d!`, "success");
      await loadApprovals();
      await loadMetrics();
      await loadTransactions();
    }
  } catch (err) {
    showToast("Failed to resolve approval: " + err.message, "error");
  }
}

async function loadTransactions() {
  try {
    const entries = await MerchantAPI.getAuditEntries(15);
    const tbody = document.getElementById("transactions-tbody");
    if (!tbody) return;

    const orderEntries = (entries || []).filter(e => 
      e.event_type === "ORDER_CREATED" || 
      e.event_type === "PAYMENT_CAPTURED" || 
      e.event_type === "PAYMENT_FAILED" ||
      e.event_type === "RECOVERY_LINK_ISSUED"
    );

    if (orderEntries.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" class="p-6 text-center text-slate-400">No recent transactions recorded.</td></tr>`;
      return;
    }

    tbody.innerHTML = orderEntries.map(e => {
      const p = e.payload || {};
      const orderId = p.order_id || p.original_order_id || e.entry_id;
      const isAi = p.is_ai_upsold ? "AI-Upsold Bundle" : "Standard Direct";
      const discount = (p.decision_slip && p.decision_slip.approved_discount_pct) ? `${p.decision_slip.approved_discount_pct.toFixed(1)}%` : "0.0%";
      const amt = p.amount || p.final_amount || (p.decision_slip && p.decision_slip.final_total) || 0;

      let statusBadge = `<span class="px-2 py-0.5 rounded bg-slate-100 text-slate-700 border border-slate-200 text-[10px] font-semibold">${e.event_type}</span>`;
      if (e.event_type === "PAYMENT_CAPTURED") {
        statusBadge = `<span class="px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 text-[10px] font-semibold">CAPTURED</span>`;
      } else if (e.event_type === "PAYMENT_FAILED") {
        statusBadge = `<span class="px-2 py-0.5 rounded bg-rose-50 text-rose-700 border border-rose-200 text-[10px] font-semibold">FAILED / DROPPED</span>`;
      } else if (e.event_type === "RECOVERY_LINK_ISSUED") {
        statusBadge = `<span class="px-2 py-0.5 rounded bg-amber-50 text-amber-700 border border-amber-200 text-[10px] font-semibold">RECOVERY LINK</span>`;
      }

      return `
        <tr class="hover:bg-slate-50 transition-colors">
          <td class="p-3 font-semibold text-slate-900">${orderId}</td>
          <td class="p-3 text-slate-600 font-sans">${isAi}</td>
          <td class="p-3 text-emerald-600 font-bold">${discount}</td>
          <td class="p-3 font-bold text-slate-900">₹${amt.toLocaleString('en-IN', {minimumFractionDigits: 2})}</td>
          <td class="p-3">${statusBadge}</td>
          <td class="p-3 text-slate-400 font-sans">${new Date(e.timestamp).toLocaleTimeString()}</td>
        </tr>
      `;
    }).join('');

  } catch (err) {
    console.error("[MerchantDashboard] loadTransactions error:", err);
    showToast("Unable to load transactions: " + err.message, "error");
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  await loadMetrics();
  await loadSettings();
  await loadApprovals();
  await loadTransactions();

  // Sliders
  const inMaxDisc = document.getElementById("input-max-discount");
  if (inMaxDisc) {
    inMaxDisc.addEventListener("input", (e) => {
      document.getElementById("label-max-discount").textContent = `${parseFloat(e.target.value).toFixed(1)}%`;
    });
  }

  const inMinMargin = document.getElementById("input-min-margin");
  if (inMinMargin) {
    inMinMargin.addEventListener("input", (e) => {
      document.getElementById("label-min-margin").textContent = `${parseFloat(e.target.value).toFixed(1)}%`;
    });
  }

  const inHighVal = document.getElementById("input-high-value");
  if (inHighVal) {
    inHighVal.addEventListener("input", (e) => {
      document.getElementById("label-high-value").textContent = `₹${parseFloat(e.target.value || 0).toLocaleString('en-IN')}`;
    });
  }

  const inRecDisc = document.getElementById("input-recovery-discount");
  if (inRecDisc) {
    inRecDisc.addEventListener("input", (e) => {
      document.getElementById("label-recovery-discount").textContent = `${parseFloat(e.target.value).toFixed(1)}%`;
    });
  }

  // Save policy form
  const guardrailsForm = document.getElementById("guardrails-form");
  if (guardrailsForm) {
    guardrailsForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const btn = document.getElementById("save-policy-btn");
      if (btn) {
        btn.disabled = true;
        btn.innerHTML = `<span class="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin"></span> Saving...`;
      }

      try {
        const updated = {
          max_discount_pct: parseFloat(document.getElementById("input-max-discount").value),
          min_gross_margin_pct: parseFloat(document.getElementById("input-min-margin").value),
          high_value_threshold_inr: parseFloat(document.getElementById("input-high-value").value),
          recovery_discount_pct: parseFloat(document.getElementById("input-recovery-discount").value),
          auto_recovery_enabled: true
        };

        await MerchantAPI.updateSettings(updated);
        showToast("Policy guardrails successfully updated and persisted!", "success");
      } catch (err) {
        showToast("Failed to update policy: " + err.message, "error");
      } finally {
        if (btn) {
          btn.disabled = false;
          btn.innerHTML = `<i data-lucide="check" class="w-3.5 h-3.5"></i> Update Policy Guardrails`;
          window.lucide?.createIcons();
        }
      }
    });
  }

  // Refresh button
  const refreshBtn = document.getElementById("refresh-metrics-btn");
  if (refreshBtn) {
    refreshBtn.addEventListener("click", async () => {
      await loadMetrics();
      await loadApprovals();
      await loadTransactions();
      showToast("Telemetry refreshed", "info");
    });
  }

  window.lucide?.createIcons();
});

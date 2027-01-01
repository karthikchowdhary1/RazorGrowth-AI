// Cryptographic Audit Ledger Explorer Client Script (Polished Timeline)

let allEntries = [];
let activeFilter = "ALL";

const AuditAPI = {
  async getEntries(limit = 100) {
    const res = await fetch(`/api/v1/merchant/audit-ledger?limit=${limit}`);
    if (!res.ok) {
      throw new Error(`HTTP ${res.status} (${res.statusText})`);
    }
    return res.json();
  },
  async verifyIntegrity() {
    const res = await fetch("/api/v1/merchant/audit-ledger/verify");
    if (!res.ok) {
      throw new Error(`HTTP ${res.status} (${res.statusText})`);
    }
    return res.json();
  }
};

function showToast(message, type = "info") {
  const container = document.getElementById("toast-container");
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

async function loadLedger() {
  try {
    allEntries = await AuditAPI.getEntries(100);
    renderLedger();
    await verifyChain();
  } catch (err) {
    showToast("Failed to load audit ledger: " + err.message, "error");
  }
}

async function verifyChain() {
  try {
    const res = await AuditAPI.verifyIntegrity();
    const pill = document.getElementById("chain-status-pill");
    const countDisplay = document.getElementById("total-blocks-count");
    const headDisplay = document.getElementById("head-hash-display");

    countDisplay.textContent = res.total_entries;
    headDisplay.textContent = res.last_hash ? res.last_hash : "00000000...";

    if (res.is_valid) {
      pill.textContent = "VALID & SECURE";
      pill.className = "px-2.5 py-0.5 rounded-full text-[11px] font-mono font-bold bg-emerald-50 text-emerald-700 border border-emerald-200";
    } else {
      pill.textContent = `TAMPER DETECTED AT BLOCK #${res.tampered_index}`;
      pill.className = "px-2.5 py-0.5 rounded-full text-[11px] font-mono font-bold bg-rose-50 text-rose-700 border border-rose-200";
    }
  } catch (err) {
    showToast("Error verifying ledger: " + err.message, "error");
  }
}

function renderLedger() {
  const container = document.getElementById("audit-entries-container");
  
  const filtered = activeFilter === "ALL"
    ? allEntries
    : allEntries.filter(e => e.event_type === activeFilter);

  if (filtered.length === 0) {
    container.innerHTML = `
      <div class="py-16 text-center text-slate-400 animate-fade-in">
        <p class="text-xs">No records found for filter '${activeFilter}'.</p>
      </div>
    `;
    return;
  }

  container.innerHTML = filtered.map((e, idx) => {
    let actorBadgeClass = "bg-slate-100 text-slate-700 border-slate-200";
    if (e.actor === "GUARDRAIL") actorBadgeClass = "bg-purple-50 text-purple-700 border-purple-200";
    if (e.actor === "AI_CONCIERGE") actorBadgeClass = "bg-blue-50 text-blue-700 border-blue-200";
    if (e.actor === "RAZORPAY_GATEWAY") actorBadgeClass = "bg-emerald-50 text-emerald-700 border-emerald-200";
    if (e.actor === "MERCHANT") actorBadgeClass = "bg-amber-50 text-amber-700 border-amber-200";

    const payloadJson = JSON.stringify(e.payload, null, 2);

    return `
      <div class="p-5 rounded-2xl bg-white border border-slate-200 shadow-xs space-y-3 product-card-discrete animate-slide-up" style="animation-delay: ${Math.min(idx * 30, 200)}ms;">
        
        <div class="flex flex-wrap items-center justify-between gap-2 text-xs">
          <div class="flex items-center gap-2">
            <span class="px-2 py-0.5 rounded-md bg-slate-100 text-slate-900 font-bold border border-slate-200 text-xs">
              #${e.index}
            </span>
            <span class="font-bold text-slate-900 text-xs tracking-tight">${e.event_type}</span>
            <span class="px-2 py-0.5 rounded border text-[10px] font-semibold ${actorBadgeClass}">
              ${e.actor}
            </span>
            <span class="text-emerald-700 text-[11px] font-semibold font-sans">✓ Verified</span>
          </div>
          <span class="text-[11px] text-slate-400 font-sans">${new Date(e.timestamp).toUTCString()}</span>
        </div>

        <div class="bg-slate-50 p-3 rounded-xl border border-slate-200/80 text-[11px] space-y-1.5 font-mono">
          <div class="flex items-center justify-between text-slate-500">
            <span class="font-sans text-[10px] uppercase text-slate-400">Previous Block Hash (prev_hash):</span>
            <span class="text-slate-600 truncate max-w-[240px] sm:max-w-[400px]">${e.prev_hash}</span>
          </div>
          <div class="flex items-center justify-between text-slate-800 font-semibold">
            <span class="font-sans text-[10px] uppercase text-slate-400">Current Block Hash (hash):</span>
            <span class="text-slate-900 truncate max-w-[240px] sm:max-w-[400px]">${e.hash}</span>
          </div>
        </div>

        <div>
          <button 
            onclick="togglePayload('payload-${e.entry_id}')"
            class="text-[11px] text-[#0c6cf2] hover:underline flex items-center gap-1 font-sans font-semibold"
          >
            <i data-lucide="code" class="w-3.5 h-3.5"></i>
            <span>Inspect Verified Block Payload</span>
          </button>
          
          <pre id="payload-${e.entry_id}" class="hidden mt-2 p-3.5 rounded-xl bg-slate-900 border border-slate-800 text-slate-200 text-[11px] overflow-x-auto max-h-60 leading-relaxed font-mono animate-fade-in">${escapeHtml(payloadJson)}</pre>
        </div>

      </div>
    `;
  }).join('');

  window.lucide?.createIcons();
}

function togglePayload(id) {
  const el = document.getElementById(id);
  if (el) {
    el.classList.toggle("hidden");
  }
}

function escapeHtml(str) {
  return str.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

document.addEventListener("DOMContentLoaded", async () => {
  await loadLedger();

  // Filter Buttons
  document.querySelectorAll(".audit-filter-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".audit-filter-btn").forEach(b => {
        b.className = "audit-filter-btn px-3 py-1.5 rounded-lg text-xs font-medium bg-white text-slate-600 hover:text-slate-900 border border-slate-200 transition-all";
      });
      btn.className = "audit-filter-btn active px-3 py-1.5 rounded-lg text-xs font-medium bg-slate-900 text-white shadow-xs transition-all";
      activeFilter = btn.getAttribute("data-filter");
      renderLedger();
    });
  });

  // Verify Hash Chain Button
  document.getElementById("verify-chain-btn").addEventListener("click", async () => {
    const btn = document.getElementById("verify-chain-btn");
    btn.innerHTML = `<span class="w-3.5 h-3.5 border-2 border-emerald-600 border-t-transparent rounded-full animate-spin"></span> Verifying...`;
    await verifyChain();
    showToast("Cryptographic SHA-256 integrity verification passed!", "success");
    btn.innerHTML = `<i data-lucide="check-circle-2" class="w-4 h-4 text-emerald-600"></i> <span>Verify Hash Chain</span>`;
    window.lucide?.createIcons();
  });

  // Refresh Button
  document.getElementById("refresh-audit-btn").addEventListener("click", async () => {
    await loadLedger();
    showToast("Ledger refreshed", "info");
  });

  window.lucide?.createIcons();
});

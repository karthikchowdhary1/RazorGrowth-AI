// RazorGrowth AI - Storefront & AI Concierge Client Script (Editorial Commerce Rebuild)

// --- Storage & Session Persistence Helpers ---
function getOrCreateSessionId() {
  try {
    let sid = localStorage.getItem("razorgrowth_session_id");
    if (!sid) {
      sid = "sess_" + Math.random().toString(36).substring(2, 11);
      localStorage.setItem("razorgrowth_session_id", sid);
    }
    return sid;
  } catch (e) {
    return "sess_" + Math.random().toString(36).substring(2, 11);
  }
}

function loadCartFromStorage() {
  try {
    const saved = localStorage.getItem("razorgrowth_cart");
    if (saved) {
      const parsed = JSON.parse(saved);
      if (Array.isArray(parsed)) return parsed;
    }
  } catch (e) {
    console.warn("Failed to load cart from storage", e);
  }
  return [];
}

function saveCartToStorage() {
  try {
    console.log("[CartStorage] localStorage cart BEFORE save:", localStorage.getItem("razorgrowth_cart"));
    localStorage.setItem("razorgrowth_cart", JSON.stringify(cart));
    console.log("[CartStorage] localStorage cart AFTER save:", localStorage.getItem("razorgrowth_cart"));
    if (lastAppliedDiscountPct > 0) {
      localStorage.setItem("razorgrowth_discount_pct", String(lastAppliedDiscountPct));
    } else {
      localStorage.removeItem("razorgrowth_discount_pct");
    }
  } catch (e) {
    console.warn("Failed to save cart to storage", e);
  }
}

function loadDiscountPctFromStorage() {
  try {
    const saved = localStorage.getItem("razorgrowth_discount_pct");
    if (saved) {
      const val = parseFloat(saved);
      if (!isNaN(val)) return val;
    }
  } catch (e) {}
  return 0.0;
}

// --- State ---
let catalog = [];
let cart = loadCartFromStorage();
let sessionId = getOrCreateSessionId();
let currentDecisionSlip = null;
let lastFailedOrderId = null;
let lastFailedOrderAmount = 0.0;
let lastAppliedDiscountPct = loadDiscountPctFromStorage();

// --- API Helpers ---
const API = {
  async getCatalog(query = "") {
    const url = query ? `/api/v1/shopper/catalog?query=${encodeURIComponent(query)}` : `/api/v1/shopper/catalog`;
    const res = await fetch(url);
    if (!res.ok) throw new Error(`HTTP ${res.status} (${res.statusText})`);
    return res.json();
  },
  async getUpsells(cartItems) {
    const res = await fetch("/api/v1/shopper/upsells", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(cartItems)
    });
    if (!res.ok) throw new Error(`HTTP ${res.status} (${res.statusText})`);
    return res.json();
  },
  async evaluateCart(cartItems, discountPct = 0) {
    const res = await fetch(`/api/v1/shopper/evaluate-cart?requested_discount_pct=${discountPct}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(cartItems)
    });
    if (!res.ok) throw new Error(`HTTP ${res.status} (${res.statusText})`);
    return res.json();
  },
  async sendChat(message, cartItems) {
    const res = await fetch("/api/v1/shopper/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        session_id: sessionId,
        message: message,
        cart_items: cartItems
      })
    });
    if (!res.ok) throw new Error(`HTTP ${res.status} (${res.statusText})`);
    return res.json();
  },
  async createOrder(idempotencyKey, items, discountPct = 0, isAiUpsold = false) {
    const res = await fetch("/api/v1/checkout/create-order", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        session_id: sessionId,
        idempotency_key: idempotencyKey,
        items: items,
        discount_pct: discountPct,
        is_ai_upsold: isAiUpsold
      })
    });
    if (!res.ok) throw new Error(`HTTP ${res.status} (${res.statusText})`);
    return res.json();
  },
  async verifyPayment(orderId, paymentId, signature) {
    const res = await fetch("/api/v1/checkout/verify-payment", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        order_id: orderId,
        payment_id: paymentId,
        signature: signature,
        session_id: sessionId
      })
    });
    if (!res.ok) throw new Error(`HTTP ${res.status} (${res.statusText})`);
    return res.json();
  },
  async reportFailure(orderId, reason = "Test Mode Payment Failure", amount = 0, discountPct = 0) {
    const res = await fetch("/api/v1/checkout/report-failure", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        order_id: orderId,
        session_id: sessionId,
        reason: reason,
        amount: amount,
        discount_pct: discountPct
      })
    });
    if (!res.ok) throw new Error(`HTTP ${res.status} (${res.statusText})`);
    return res.json();
  },
  async requestRecoveryLink(orderId, cartItems, reason = "PAYMENT_FAILED") {
    const res = await fetch("/api/v1/checkout/request-recovery-link", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        session_id: sessionId,
        order_id: orderId,
        cart_items: cartItems,
        failed_reason: reason
      })
    });
    if (res.status === 409) throw new Error("Return to the cart to request merchant approval.");
    if (!res.ok) throw new Error(`HTTP ${res.status} (${res.statusText})`);
    return res.json();
  }
};

// --- Toast Notifications ---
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

// --- Specialized Bundle Additions for Hero & Bento ---
const featuredIds = ["prod_espresso_pro", "prod_milk_frother"];
const featuredDiscount = 12;

async function showFeaturedPrice() {
  const items = featuredIds.map(id => {
    const product = catalog.find(p => p.id === id);
    return {product_id: id, product_name: product.name, unit_price: product.price,
            unit_cost: product.cost_price, quantity: 1};
  });
  const slip = await API.evaluateCart(items, featuredDiscount);
  const money = value => value.toLocaleString("en-IN", {style: "currency", currency: "INR"});
  document.getElementById("bundle-price").textContent = money(slip.original_total);
  document.getElementById("bundle-total").textContent =
    `${money(slip.final_total)} (Save ${money(slip.discount_amount)})`;
  document.getElementById("bundle-rate").textContent = `${slip.approved_discount_pct}% off`;
  document.getElementById("bundle-margin").textContent =
    `${slip.gross_margin_pct.toFixed(1)}% (Floor: ${slip.target_min_margin_pct}%)`;
}

async function addBaristaHeroBundle() {
  await addBundleToCart(featuredIds, Math.max(lastAppliedDiscountPct, featuredDiscount));
  openCartDrawer();
}

function openAssistantWithPrompt(promptText) {
  openAssistantDrawer();
  const chatInput = document.getElementById("chat-input");
  const chatForm = document.getElementById("chat-form");
  if (chatInput && chatForm) {
    chatInput.value = promptText;
    chatForm.dispatchEvent(new Event("submit"));
  }
}

// --- Cart Operations ---
const CLIENT_ID_ALIASES = {
  "prod_esp_01": "prod_espresso_pro",
  "prod_esp_02": "prod_milk_frother",
  "prod_esp_03": "prod_coffee_scale",
  "prod_desk_01": "prod_mech_keyboard",
  "prod_desk_02": "prod_desk_mat",
  "prod_aud_01": "prod_anc_headphones",
  "prod_aud_02": "prod_headphone_stand",
  "prod_monitors_01": "prod_studio_monitors",
  "prod_dac_01": "prod_hifi_dac"
};

async function addBundleToCart(productIds, approvedDiscountPct = null) {
  console.log("[ADD_BUNDLE] product IDs received by ADD_BUNDLE:", productIds);
  console.log("[ADD_BUNDLE] cart BEFORE ADD_BUNDLE:", JSON.parse(JSON.stringify(cart)));
  if (catalog.length === 0) {
    catalog = await API.getCatalog();
  }
  let addedCount = 0;
  for (const pid of productIds) {
    const canonicalId = CLIENT_ID_ALIASES[pid] || pid;
    const product = catalog.find(p => p.id === canonicalId);
    if (!product) {
      console.warn("[ADD_BUNDLE] Product not found for ID:", pid, "canonical:", canonicalId);
      continue;
    }

    const existing = cart.find(item => item.product_id === product.id);
    if (existing) {
      existing.quantity += 1;
    } else {
      cart.push({
        product_id: product.id,
        product_name: product.name,
        unit_price: product.price,
        unit_cost: product.cost_price,
        quantity: 1,
        image_url: product.image_url
      });
    }
    addedCount++;
  }

  console.log("[ADD_BUNDLE] cart AFTER ADD_BUNDLE:", JSON.parse(JSON.stringify(cart)));

  if (approvedDiscountPct !== null && approvedDiscountPct > 0) {
    lastAppliedDiscountPct = approvedDiscountPct;
  }
  saveCartToStorage();

  // Animate badge
  const badge = document.getElementById("cart-badge-count");
  if (badge) {
    badge.classList.remove("badge-pop");
    void badge.offsetWidth;
    badge.classList.add("badge-pop");
  }

  showToast(`Added complete setup (${addedCount} items) to cart`, "success");
  await updateCartUI();
}

async function addToCart(productId, customQuantity = 1) {
  if (catalog.length === 0) {
    catalog = await API.getCatalog();
  }
  const canonicalId = CLIENT_ID_ALIASES[productId] || productId;
  const product = catalog.find(p => p.id === canonicalId);
  if (!product) return;

  const existing = cart.find(item => item.product_id === product.id);
  if (existing) {
    existing.quantity += customQuantity;
  } else {
    cart.push({
      product_id: product.id,
      product_name: product.name,
      unit_price: product.price,
      unit_cost: product.cost_price,
      quantity: customQuantity,
      image_url: product.image_url
    });
  }
  saveCartToStorage();

  // Animate badge
  const badge = document.getElementById("cart-badge-count");
  if (badge) {
    badge.classList.remove("badge-pop");
    void badge.offsetWidth;
    badge.classList.add("badge-pop");
  }

  showToast(`Added ${product.name} to cart`, "success");
  await updateCartUI();
}

async function removeFromCart(productId) {
  cart = cart.filter(item => item.product_id !== productId);
  saveCartToStorage();
  await updateCartUI();
}

async function changeQuantity(productId, delta) {
  const item = cart.find(i => i.product_id === productId);
  if (!item) return;

  item.quantity += delta;
  if (item.quantity <= 0) {
    await removeFromCart(productId);
  } else {
    saveCartToStorage();
    await updateCartUI();
  }
}

async function updateCartUI() {
  const badge = document.getElementById("cart-badge-count");
  const totalCount = cart.reduce((sum, i) => sum + i.quantity, 0);
  if (badge) badge.textContent = totalCount;

  // Sync unit prices & metadata from authoritative catalog if loaded
  if (catalog && catalog.length > 0) {
    for (const item of cart) {
      const catProd = catalog.find(p => p.id === item.product_id);
      if (catProd) {
        item.unit_price = catProd.price;
        item.unit_cost = catProd.cost_price;
        item.product_name = catProd.name;
        if (catProd.image_url) item.image_url = catProd.image_url;
      }
    }
  }

  const container = document.getElementById("cart-items-container");
  const upsellBox = document.getElementById("cart-upsell-box");
  const upsellContent = document.getElementById("cart-upsell-content");
  const discountRow = document.getElementById("cart-discount-row");

  if (!container) return;

  if (cart.length === 0) {
    container.innerHTML = `
      <div class="py-20 text-center text-slate-400 space-y-2 animate-fade-in">
        <i data-lucide="shopping-cart" class="w-8 h-8 text-slate-300 mx-auto"></i>
        <p class="text-xs font-medium text-slate-600">Your cart is empty</p>
        <p class="text-xs text-slate-400">Add products from the store to view bundle pricing.</p>
      </div>
    `;
    const subtotalEl = document.getElementById("cart-subtotal");
    const totalEl = document.getElementById("cart-total");
    if (subtotalEl) subtotalEl.textContent = "₹0.00";
    if (totalEl) totalEl.textContent = "₹0.00";
    if (discountRow) discountRow.classList.add("hidden");
    if (upsellBox) upsellBox.classList.add("hidden");
    currentDecisionSlip = null;
    lastAppliedDiscountPct = 0.0;
    saveCartToStorage();
    window.lucide?.createIcons();
    return;
  }

  // Render cart items
  container.innerHTML = cart.map(item => `
    <div class="p-3 rounded-xl bg-white border border-slate-200 flex items-center justify-between gap-3 shadow-2xs animate-fade-in">
      <div class="flex items-center gap-3 overflow-hidden">
        <img src="${item.image_url || 'https://images.unsplash.com/photo-1517668808822-9ebb02f2a0e6?w=100'}" class="w-11 h-11 rounded-lg object-cover bg-slate-100 shrink-0">
        <div class="overflow-hidden">
          <h4 class="text-xs font-bold text-slate-900 truncate">${item.product_name}</h4>
          <div class="text-[11px] text-slate-500 font-mono">₹${item.unit_price.toLocaleString('en-IN')}</div>
        </div>
      </div>

      <div class="flex items-center gap-2 shrink-0">
        <div class="flex items-center bg-slate-50 border border-slate-200 rounded-lg">
          <button onclick="changeQuantity('${item.product_id}', -1)" class="px-2 py-1 text-slate-500 hover:text-slate-900 transition-colors">-</button>
          <span class="px-2 text-xs font-mono font-bold text-slate-900">${item.quantity}</span>
          <button onclick="changeQuantity('${item.product_id}', 1)" class="px-2 py-1 text-slate-500 hover:text-slate-900 transition-colors">+</button>
        </div>
        <button onclick="removeFromCart('${item.product_id}')" class="p-1 text-slate-400 hover:text-rose-600 transition-colors">
          <i data-lucide="trash-2" class="w-3.5 h-3.5"></i>
        </button>
      </div>
    </div>
  `).join('');

  // Evaluate cart discounts via Guardrails
  const subtotal = cart.reduce((sum, i) => sum + i.unit_price * i.quantity, 0);
  
  // Propose standard bundle discount if 2 or more items, preserving approved negotiated discount if active
  const proposedDiscount = lastAppliedDiscountPct > 0
    ? lastAppliedDiscountPct
    : (cart.length >= 2 ? 10.0 : 0.0);

  currentDecisionSlip = await API.evaluateCart(cart, proposedDiscount);

  const subtotalEl = document.getElementById("cart-subtotal");
  const totalEl = document.getElementById("cart-total");
  if (subtotalEl) subtotalEl.textContent = `₹${subtotal.toLocaleString('en-IN', {minimumFractionDigits: 2})}`;
  
  if (currentDecisionSlip && currentDecisionSlip.approved_discount_pct > 0) {
    lastAppliedDiscountPct = currentDecisionSlip.approved_discount_pct;
    saveCartToStorage();
    if (discountRow) discountRow.classList.remove("hidden");
    const discPctEl = document.getElementById("cart-discount-pct");
    const discAmtEl = document.getElementById("cart-discount-amt");
    if (discPctEl) discPctEl.textContent = `${currentDecisionSlip.approved_discount_pct.toFixed(0)}%`;
    if (discAmtEl) discAmtEl.textContent = `-₹${currentDecisionSlip.discount_amount.toLocaleString('en-IN', {minimumFractionDigits: 2})}`;
    if (totalEl) totalEl.textContent = `₹${currentDecisionSlip.final_total.toLocaleString('en-IN', {minimumFractionDigits: 2})}`;
  } else {
    lastAppliedDiscountPct = 0.0;
    saveCartToStorage();
    if (discountRow) discountRow.classList.add("hidden");
    if (totalEl) totalEl.textContent = `₹${subtotal.toLocaleString('en-IN', {minimumFractionDigits: 2})}`;
  }

  // Complimentary upsell recommendation
  try {
    const upsells = await API.getUpsells(cart);
    if (upsells && upsells.length > 0 && upsellBox && upsellContent) {
      const topUpsell = upsells[0];
      upsellBox.classList.remove("hidden");
      upsellContent.innerHTML = `
        <div class="flex items-center justify-between gap-2 mt-1">
          <div>
            <div class="font-bold text-slate-900">${topUpsell.name}</div>
            <div class="text-[11px] text-slate-500">Pair this item to unlock bundle savings (+₹${topUpsell.price.toLocaleString('en-IN')})</div>
          </div>
          <button 
            onclick="addToCart('${topUpsell.id}')"
            class="px-3 py-1.5 rounded-lg bg-[#0c6cf2] hover:bg-[#0a58c7] text-white font-semibold text-[11px] shrink-0 transition-colors active:scale-95"
          >
            + Add Bundle
          </button>
        </div>
      `;
    } else if (upsellBox) {
      upsellBox.classList.add("hidden");
    }
  } catch (e) {
    if (upsellBox) upsellBox.classList.add("hidden");
  }

  window.lucide?.createIcons();
}

// --- Razorpay Checkout Integration ---
async function initiateRazorpayCheckout() {
  if (cart.length === 0) {
    showToast("Your cart is empty!", "warning");
    return;
  }

  const btn = document.getElementById("rzp-checkout-btn");
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = `<span class="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin"></span> Initializing...`;
  }

  try {
    const idempotencyKey = `idem_${sessionId}_${Date.now()}`;
    const discountPct = (currentDecisionSlip && currentDecisionSlip.approved_discount_pct) || 0.0;
    const isAiUpsold = cart.length >= 2 || discountPct > 0;

    const orderResp = await API.createOrder(idempotencyKey, cart, discountPct, isAiUpsold);

    if (orderResp.requires_approval) {
      showToast("Order placed in Pending Merchant Approval queue (High Value)", "warning");
      openDecisionSlipModal(orderResp.decision_slip);
      if (btn) {
        btn.disabled = false;
        btn.innerHTML = `<span>Proceed to Checkout</span> <i data-lucide="arrow-right" class="w-4 h-4"></i>`;
        window.lucide?.createIcons();
      }
      return;
    }

    if (!orderResp.success) {
      showToast("Failed to initialize order", "error");
      if (btn) {
        btn.disabled = false;
        btn.innerHTML = `<span>Proceed to Checkout</span> <i data-lucide="arrow-right" class="w-4 h-4"></i>`;
        window.lucide?.createIcons();
      }
      return;
    }

    lastFailedOrderId = orderResp.order_id;
    lastFailedOrderAmount = orderResp.amount;

    // Local orders have no Razorpay checkout session, even when the SDK loaded.
    if (orderResp.order_id.startsWith("order_test_")) {
      await API.reportFailure(orderResp.order_id, "SIMULATED_TEST_DROPPED", lastFailedOrderAmount, discountPct);
      closeCartDrawer();
      triggerPaymentFailureModal();
      return;
    }

    // Razorpay Standard Checkout JS Modal
    const options = {
      key: orderResp.razorpay_key_id,
      amount: orderResp.amount_paise,
      currency: orderResp.currency,
      name: "Artisan & Tech Collective",
      description: `Order Checkout (${cart.length} items)`,
      order_id: orderResp.order_id,
      handler: async function (response) {
        showToast("Payment captured! Verifying signature...", "info");
        try {
          const verifyResp = await API.verifyPayment(
            response.razorpay_order_id || orderResp.order_id,
            response.razorpay_payment_id || "pay_mock_test_123",
            response.razorpay_signature || "sim_sig_valid_test"
          );
          if (verifyResp.success) {
            showToast("Payment verified! Order completed successfully.", "success");
            cart = [];
            await updateCartUI();
            closeCartDrawer();
          }
        } catch (err) {
          showToast("Payment verification failed", "error");
        }
      },
      modal: {
        ondismiss: async function () {
          await API.reportFailure(orderResp.order_id, "USER_CLOSED_CHECKOUT_MODAL", lastFailedOrderAmount, discountPct);
          triggerPaymentFailureModal();
        }
      },
      prefill: {
        name: "Test Shopper",
        email: "shopper@example.com",
        contact: "+919876543210"
      },
      theme: {
        color: "#0c6cf2"
      }
    };

    if (typeof Razorpay !== "undefined") {
      const rzp = new Razorpay(options);
      rzp.on('payment.failed', async function (response) {
        await API.reportFailure(orderResp.order_id, response.error.code || "PAYMENT_FAILED", lastFailedOrderAmount, discountPct);
        triggerPaymentFailureModal();
      });
      rzp.open();
    } else {
      await API.reportFailure(orderResp.order_id, "SIMULATED_TEST_DROPPED", lastFailedOrderAmount, discountPct);
      triggerPaymentFailureModal();
    }

  } catch (err) {
    showToast("Checkout error: " + err.message, "error");
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = `<span>Proceed to Checkout</span> <i data-lucide="arrow-right" class="w-4 h-4"></i>`;
      window.lucide?.createIcons();
    }
  }
}

// --- Payment Failure & Permissioned Recovery Flow ---
function triggerPaymentFailureModal() {
  const modal = document.getElementById("payment-failure-modal");
  const amtDisplay = document.getElementById("failed-order-amount-display");
  if (amtDisplay) {
    amtDisplay.textContent = `₹${lastFailedOrderAmount.toLocaleString('en-IN', {minimumFractionDigits: 2})}`;
  }
  if (modal) {
    modal.classList.remove("hidden");
  }
  window.lucide?.createIcons();
}

function closePaymentFailureModal() {
  const modal = document.getElementById("payment-failure-modal");
  if (modal) modal.classList.add("hidden");
}

async function handleGenerateRecoveryLink() {
  const btn = document.getElementById("fail-generate-link-btn");
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = `<span class="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin"></span> Generating...`;
  }

  try {
    const recoveryResp = await API.requestRecoveryLink(
      lastFailedOrderId || `order_fail_${Date.now()}`,
      cart,
      "USER_PERMISSIONED_RECOVERY"
    );

    if (recoveryResp.success) {
      closePaymentFailureModal();

      const recOrderAmt = document.getElementById("rec-order-amount");
      const recIncentive = document.getElementById("rec-incentive-pct");
      const recFinalAmt = document.getElementById("rec-final-amount");
      const recContinueBtn = document.getElementById("rec-continue-payment-btn");
      const recSuccessModal = document.getElementById("recovery-success-modal");

      if (recOrderAmt) recOrderAmt.textContent = `₹${recoveryResp.decision_slip.original_total.toLocaleString('en-IN', {minimumFractionDigits: 2})}`;
      if (recIncentive) recIncentive.textContent = `${recoveryResp.discount_pct_applied.toFixed(0)}%`;
      if (recFinalAmt) recFinalAmt.textContent = `₹${recoveryResp.final_amount.toLocaleString('en-IN', {minimumFractionDigits: 2})}`;
      const simulated = recoveryResp.payment_link_id.startsWith("plink_test_");
      document.getElementById("rec-title").textContent = simulated
        ? "Payment link preview" : "Test payment link created";
      document.getElementById("rec-description").textContent = simulated
        ? "Local simulation. No payment link was sent or activated."
        : "Continue in Razorpay test mode.";
      if (recContinueBtn) {
        recContinueBtn.classList.toggle("hidden", simulated);
        if (simulated) recContinueBtn.removeAttribute("href");
        else recContinueBtn.href = recoveryResp.short_url;
      }
      
      if (recSuccessModal) recSuccessModal.classList.remove("hidden");
      appendChatMessage("assistant", simulated
        ? "Recovery preview created. Your cart is still available. No payment was taken."
        : `Continue in Razorpay test mode: [Payment link](${recoveryResp.short_url})`);
    }
  } catch (err) {
    showToast("Recovery error: " + err.message, "error");
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = `Generate Payment Link`;
      window.lucide?.createIcons();
    }
  }
}

// --- Financial Decision Slip Modal ---
function openDecisionSlipModal(slip) {
  if (!slip) return;
  
  const slipDecId = document.getElementById("slip-decision-id");
  const slipReqDisc = document.getElementById("slip-req-discount");
  const slipApprDisc = document.getElementById("slip-appr-discount");
  const slipOrigTot = document.getElementById("slip-original-total");
  const slipFinalTot = document.getElementById("slip-final-total");
  const slipMarginPct = document.getElementById("slip-margin-pct");
  const slipMinMargin = document.getElementById("slip-min-margin");
  const slipPolicyId = document.getElementById("slip-policy-id");
  const slipExplText = document.getElementById("slip-explanation-text");

  if (slipDecId) slipDecId.textContent = slip.decision_id;
  if (slipReqDisc) slipReqDisc.textContent = `${slip.requested_discount_pct.toFixed(0)}%`;
  if (slipApprDisc) slipApprDisc.textContent = `${slip.approved_discount_pct.toFixed(0)}%`;
  if (slipOrigTot) slipOrigTot.textContent = `₹${slip.original_total.toLocaleString('en-IN', {minimumFractionDigits: 2})}`;
  if (slipFinalTot) slipFinalTot.textContent = `₹${slip.final_total.toLocaleString('en-IN', {minimumFractionDigits: 2})}`;
  if (slipMarginPct) slipMarginPct.textContent = `${slip.gross_margin_pct.toFixed(1)}%`;
  if (slipMinMargin) slipMinMargin.textContent = `${slip.target_min_margin_pct.toFixed(0)}%`;
  if (slipPolicyId) slipPolicyId.textContent = slip.policy_matched;
  if (slipExplText) slipExplText.textContent = slip.explanation;

  const statusText = document.getElementById("slip-status-text");
  const badge = document.getElementById("slip-status-badge");
  
  if (statusText && badge) {
    if (slip.status === "APPROVED") {
      statusText.innerHTML = `<span>✓</span> APPROVED`;
      badge.className = "p-3.5 rounded-xl bg-emerald-50/60 border border-emerald-200 text-emerald-800 flex items-center justify-between";
    } else if (slip.status === "PENDING_MERCHANT_APPROVAL") {
      statusText.textContent = "AWAITING MERCHANT APPROVAL";
      badge.className = "p-3.5 rounded-xl bg-amber-50 border border-amber-200 text-amber-800 flex items-center justify-between";
    } else if (slip.status === "BOUNDED" || slip.status === "CLAMPED") {
      statusText.innerHTML = `<span>✓</span> BOUNDED BY POLICY`;
      badge.className = "p-3.5 rounded-xl bg-amber-50/60 border border-amber-200 text-amber-800 flex items-center justify-between";
    } else {
      statusText.innerHTML = `<span>✕</span> REJECTED`;
      badge.className = "p-3.5 rounded-xl bg-rose-50/60 border border-rose-200 text-rose-800 flex items-center justify-between";
    }
  }

  const modal = document.getElementById("decision-slip-modal");
  if (modal) modal.classList.remove("hidden");
  window.lucide?.createIcons();
}

function closeDecisionSlipModal() {
  const modal = document.getElementById("decision-slip-modal");
  if (modal) modal.classList.add("hidden");
}

// --- Chat Stream Functions with Clean Compact Financial Breakdown ---
function appendChatMessage(role, text, suggestedProducts = [], slip = null, bundleOffer = null, comparison = null) {
  const container = document.getElementById("chat-messages");
  if (!container) return;
  const msgDiv = document.createElement("div");

  if (role === "user") {
    msgDiv.className = "flex items-start justify-end gap-2.5 chat-msg-user";
    msgDiv.innerHTML = `
      <div class="bg-[#0c2340] text-white rounded-2xl rounded-tr-sm px-4 py-2.5 max-w-[85%] text-xs shadow-2xs leading-relaxed">
        <p>${escapeHtml(text)}</p>
      </div>
    `;
  } else {
    msgDiv.className = "flex items-start gap-2.5 chat-msg-ai";
    
    let productsHtml = "";
    if (suggestedProducts && suggestedProducts.length > 0) {
      productsHtml = `
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-2 mt-2.5 pt-2.5 border-t border-slate-100">
          ${suggestedProducts.map((p, pIdx) => `
            <div class="p-2 rounded-lg bg-slate-50 border border-slate-200/80 flex items-center gap-2 text-xs rec-item-stagger" style="animation-delay: ${pIdx * 80}ms;">
              <img src="${p.image_url}" class="w-9 h-9 rounded object-cover bg-white shrink-0">
              <div class="overflow-hidden flex-1">
                <div class="font-bold text-slate-900 truncate text-[11px]">${p.name}</div>
                <div class="text-[10px] text-slate-500 font-mono">₹${p.price.toLocaleString('en-IN')}</div>
              </div>
              <button onclick="addToCart('${p.id}')" class="px-2 py-1 rounded bg-[#0c6cf2] hover:bg-[#0a58c7] text-white text-[10px] font-bold transition-colors active:scale-95">Add</button>
            </div>
          `).join('')}
        </div>
      `;
    }

    // Comparison Card
    let comparisonHtml = "";
    if (comparison && comparison.products && comparison.products.length > 0) {
      comparisonHtml = `
        <div class="mt-2.5 p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-2 text-xs animate-slide-up">
          <div class="font-bold text-slate-900 pb-1 border-b border-slate-200 flex items-center justify-between">
            <span>Side-by-Side Comparison</span>
            ${comparison.price_difference > 0 ? `<span class="text-[10px] text-slate-500 font-mono">Diff: ₹${comparison.price_difference.toLocaleString('en-IN')}</span>` : ''}
          </div>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">
            ${comparison.products.map(p => `
              <div class="p-2.5 bg-white rounded-lg border border-slate-200 space-y-1">
                <div class="font-bold text-slate-900 text-[11px]">${p.name}</div>
                <div class="font-mono text-emerald-600 font-bold text-xs">₹${p.price.toLocaleString('en-IN')}</div>
                <p class="text-[10px] text-slate-500 leading-relaxed">${p.description}</p>
                <button onclick="addToCart('${p.id}')" class="w-full mt-1.5 px-2 py-1 rounded bg-[#0c6cf2] hover:bg-[#0a58c7] text-white text-[10px] font-bold transition-colors">Add to Cart</button>
              </div>
            `).join('')}
          </div>
        </div>
      `;
    }

    // Compact financial card matching Section 7 requirements
    let bundleBoxHtml = "";
    if (slip) {
      const discountId = "slip_view_" + Math.random().toString(36).substring(2, 8);
      window[discountId] = slip;

      bundleBoxHtml = `
        <div class="mt-2.5 p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-2 text-xs animate-slide-up">
          <div class="space-y-1 text-[11px] text-slate-700 pb-2 border-b border-slate-200/70">
            <div class="flex justify-between">
              <span class="text-slate-500">Requested discount:</span>
              <strong class="text-amber-600 font-mono font-bold">${slip.requested_discount_pct.toFixed(0)}%</strong>
            </div>
            <div class="flex justify-between">
              <span class="text-slate-500">Approved discount:</span>
              <strong class="text-emerald-600 font-mono font-bold">${slip.approved_discount_pct.toFixed(0)}%</strong>
            </div>
            <div class="flex justify-between">
              <span class="text-slate-500">Merchant margin:</span>
              <strong class="text-emerald-700 font-mono font-bold">${slip.gross_margin_pct.toFixed(1)}%</strong>
            </div>
            <div class="flex justify-between">
              <span class="text-slate-500">Minimum margin:</span>
              <strong class="text-slate-600 font-mono">${slip.target_min_margin_pct.toFixed(0)}%</strong>
            </div>
            <div class="flex justify-between pt-0.5">
              <span class="text-slate-500">Policy status:</span>
              <span class="text-emerald-700 font-semibold">${escapeHtml(slip.status.replaceAll('_', ' '))}</span>
            </div>
          </div>

          <div class="flex items-center justify-between pt-1">
            <span class="font-bold text-slate-900">${slip.approved_discount_pct.toFixed(0)}% off • Save ₹${slip.discount_amount.toLocaleString('en-IN', {minimumFractionDigits: 2})}</span>
            <button onclick="openDecisionSlipModal(window['${discountId}'])" class="text-[#0c6cf2] hover:underline font-semibold flex items-center gap-0.5">
              <span>View financial decision</span>
              <i data-lucide="arrow-right" class="w-3 h-3"></i>
            </button>
          </div>
        </div>
      `;
    }

    msgDiv.innerHTML = `
      <div class="w-6 h-6 rounded-full bg-[#0c2340] text-white flex items-center justify-center text-[10px] font-bold shrink-0 mt-0.5">
        AI
      </div>
      <div class="bg-white border border-slate-200/90 rounded-2xl rounded-tl-sm p-3.5 max-w-[90%] text-xs text-slate-700 space-y-1 shadow-2xs leading-relaxed">
        <div>${formatMarkdown(text)}</div>
        ${comparisonHtml}
        ${productsHtml}
        ${bundleBoxHtml}
      </div>
    `;
  }

  container.appendChild(msgDiv);
  container.scrollTop = container.scrollHeight;
  window.lucide?.createIcons();
}

function showThinkingIndicator() {
  const container = document.getElementById("chat-messages");
  if (!container) return;
  const indicator = document.createElement("div");
  indicator.id = "thinking-indicator";
  indicator.className = "flex items-start gap-2.5 chat-msg-ai";
  indicator.innerHTML = `
    <div class="w-6 h-6 rounded-full bg-[#0c2340] text-white flex items-center justify-center text-[10px] font-bold shrink-0 mt-0.5">
      AI
    </div>
    <div class="bg-white border border-slate-200/90 rounded-2xl rounded-tl-sm px-3.5 py-2.5 text-xs text-slate-400 flex items-center gap-1 shadow-2xs">
      <span class="w-1.5 h-1.5 rounded-full bg-slate-400 typing-dot"></span>
      <span class="w-1.5 h-1.5 rounded-full bg-slate-400 typing-dot"></span>
      <span class="w-1.5 h-1.5 rounded-full bg-slate-400 typing-dot"></span>
    </div>
  `;
  container.appendChild(indicator);
  container.scrollTop = container.scrollHeight;
}

function removeThinkingIndicator() {
  const indicator = document.getElementById("thinking-indicator");
  if (indicator) indicator.remove();
}

function escapeHtml(str) {
  return str.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function formatMarkdown(text) {
  return text
    .replace(/\*\*(.*?)\*\*/g, '<strong class="text-slate-900">$1</strong>')
    .replace(/\[(.*?)\]\((.*?)\)/g, '<a href="$2" target="_blank" class="text-[#0c6cf2] hover:underline font-medium">$1</a>')
    .replace(/\n\n/g, '<br><br>')
    .replace(/\n/g, '<br>');
}

// --- Assistant Drawer Controls ---
function openAssistantDrawer() {
  const drawer = document.getElementById("assistant-drawer");
  const backdrop = document.getElementById("assistant-backdrop");
  const panel = document.getElementById("assistant-panel");
  if (drawer && backdrop && panel) {
    drawer.classList.remove("hidden");
    setTimeout(() => {
      backdrop.classList.remove("opacity-0");
      panel.classList.remove("translate-x-full");
    }, 10);
  }
}

function closeAssistantDrawer() {
  const drawer = document.getElementById("assistant-drawer");
  const backdrop = document.getElementById("assistant-backdrop");
  const panel = document.getElementById("assistant-panel");
  if (drawer && backdrop && panel) {
    backdrop.classList.add("opacity-0");
    panel.classList.add("translate-x-full");
    setTimeout(() => {
      drawer.classList.add("hidden");
    }, 220);
  }
}

// --- Cart Drawer Controls ---
function openCartDrawer() {
  console.log("[CartDrawer] cart state immediately before View Cart renders:", JSON.parse(JSON.stringify(cart)));
  updateCartUI();
  const drawer = document.getElementById("cart-drawer");
  const backdrop = document.getElementById("cart-backdrop");
  const panel = document.getElementById("cart-panel");
  if (drawer && backdrop && panel) {
    drawer.classList.remove("hidden");
    setTimeout(() => {
      backdrop.classList.remove("opacity-0");
      panel.classList.remove("translate-x-full");
    }, 10);
  }
}

function closeCartDrawer() {
  const drawer = document.getElementById("cart-drawer");
  const backdrop = document.getElementById("cart-backdrop");
  const panel = document.getElementById("cart-panel");
  if (drawer && backdrop && panel) {
    backdrop.classList.add("opacity-0");
    panel.classList.add("translate-x-full");
    setTimeout(() => {
      drawer.classList.add("hidden");
    }, 220);
  }
}

// --- Event Listeners Initialization ---
document.addEventListener("DOMContentLoaded", async () => {
  try {
    catalog = await API.getCatalog();
  } catch (err) {
    showToast("Failed to load catalog", "error");
  }

  showFeaturedPrice().catch(() => {
    document.getElementById("bundle-total").textContent = "Price unavailable";
  });

  // Restore and sync cart state from localStorage
  await updateCartUI();

  // Assistant Drawer Triggers
  const openAssistantFloatingBtn = document.getElementById("open-assistant-floating-btn");
  if (openAssistantFloatingBtn) openAssistantFloatingBtn.addEventListener("click", openAssistantDrawer);
  
  const openAssistantBtnNav = document.getElementById("open-assistant-btn-nav");
  if (openAssistantBtnNav) openAssistantBtnNav.addEventListener("click", openAssistantDrawer);

  const heroAssistantTrigger = document.getElementById("hero-assistant-trigger");
  if (heroAssistantTrigger) heroAssistantTrigger.addEventListener("click", openAssistantDrawer);

  const closeAssistantBtn = document.getElementById("close-assistant-btn");
  if (closeAssistantBtn) closeAssistantBtn.addEventListener("click", closeAssistantDrawer);

  const assistantBackdrop = document.getElementById("assistant-backdrop");
  if (assistantBackdrop) assistantBackdrop.addEventListener("click", closeAssistantDrawer);

  // Hero Test 50% Request Trigger
  const heroTestDiscountBtn = document.getElementById("hero-test-discount-btn");
  if (heroTestDiscountBtn) {
    heroTestDiscountBtn.addEventListener("click", () => {
      openAssistantDrawer();
      const chatInput = document.getElementById("chat-input");
      const chatForm = document.getElementById("chat-form");
      if (chatInput && chatForm) {
        chatInput.value = "Give me a 50% discount on the bundle";
        chatForm.dispatchEvent(new Event("submit"));
      }
    });
  }

  // Cart Drawer Triggers
  const openCartBtn = document.getElementById("open-cart-btn");
  const closeCartBtn = document.getElementById("close-cart-btn");
  const cartBackdrop = document.getElementById("cart-backdrop");
  if (openCartBtn) openCartBtn.addEventListener("click", openCartDrawer);
  if (closeCartBtn) closeCartBtn.addEventListener("click", closeCartDrawer);
  if (cartBackdrop) cartBackdrop.addEventListener("click", closeCartDrawer);

  // Razorpay Checkout Button
  const rzpCheckoutBtn = document.getElementById("rzp-checkout-btn");
  if (rzpCheckoutBtn) rzpCheckoutBtn.addEventListener("click", initiateRazorpayCheckout);

  // Simulate Payment Failure Button (Demo trigger)
  const simFailBtn = document.getElementById("simulate-fail-btn");
  if (simFailBtn) {
    simFailBtn.addEventListener("click", async () => {
      if (cart.length === 0) {
        showToast("Add items to cart first to test recovery!", "warning");
        return;
      }
      const simOrderId = `ord_sim_fail_${Date.now()}`;
      lastFailedOrderId = simOrderId;
      lastFailedOrderAmount = (currentDecisionSlip && currentDecisionSlip.final_total) || 4999.0;
      await API.reportFailure(simOrderId, "Test Mode Payment Failure", lastFailedOrderAmount, lastAppliedDiscountPct);
      closeCartDrawer();
      triggerPaymentFailureModal();
    });
  }

  // Decision Slip Modal Close
  const closeSlipModalBtn = document.getElementById("close-slip-modal-btn");
  const closeSlipBtnFooter = document.getElementById("close-slip-btn-footer");
  const viewDecisionSlipBtn = document.getElementById("view-decision-slip-btn");
  if (closeSlipModalBtn) closeSlipModalBtn.addEventListener("click", closeDecisionSlipModal);
  if (closeSlipBtnFooter) closeSlipBtnFooter.addEventListener("click", closeDecisionSlipModal);
  if (viewDecisionSlipBtn) {
    viewDecisionSlipBtn.addEventListener("click", () => {
      if (currentDecisionSlip) openDecisionSlipModal(currentDecisionSlip);
    });
  }

  // Payment Failure Modal Actions (Graceful In-App Recovery)
  const failReturnCartBtn = document.getElementById("fail-return-cart-btn");
  if (failReturnCartBtn) {
    failReturnCartBtn.addEventListener("click", () => {
      closePaymentFailureModal();
      openCartDrawer();
    });
  }

  const failTryAgainBtn = document.getElementById("fail-try-again-btn");
  if (failTryAgainBtn) {
    failTryAgainBtn.addEventListener("click", () => {
      closePaymentFailureModal();
      initiateRazorpayCheckout();
    });
  }

  const failGenerateLinkBtn = document.getElementById("fail-generate-link-btn");
  if (failGenerateLinkBtn) {
    failGenerateLinkBtn.addEventListener("click", handleGenerateRecoveryLink);
  }

  // Recovery Success Modal Close
  const closeRecSuccessBtn = document.getElementById("close-rec-success-btn");
  if (closeRecSuccessBtn) {
    closeRecSuccessBtn.addEventListener("click", () => {
      const modal = document.getElementById("recovery-success-modal");
      if (modal) modal.classList.add("hidden");
    });
  }

  // Chat Form Submit
  const chatForm = document.getElementById("chat-form");
  const chatInput = document.getElementById("chat-input");
  
  function updateQuickActionChips(actions, decisionSlip) {
    const promptContainer = document.getElementById("prompt-chips");
    if (!promptContainer || !actions || actions.length === 0) return;

    promptContainer.innerHTML = actions.map(act => `
      <button class="prompt-chip px-3 py-1.5 rounded-full bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-medium transition-colors shrink-0" data-prompt="${escapeHtml(act)}">
        ${escapeHtml(act)}
      </button>
    `).join('');

    promptContainer.querySelectorAll(".prompt-chip").forEach(chip => {
      chip.addEventListener("click", () => {
        const prompt = chip.getAttribute("data-prompt");
        if (decisionSlip && ["View Financial Decision", "View Decision Slip"].includes(prompt)) {
          openDecisionSlipModal(decisionSlip);
          return;
        }
        if (chatInput && chatForm && prompt) {
          chatInput.value = prompt;
          chatForm.dispatchEvent(new Event("submit"));
        }
      });
    });
  }

  if (chatForm && chatInput) {
    let isChatSubmitting = false;
    chatForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (isChatSubmitting) return;
      const message = chatInput.value.trim();
      if (!message) return;

      isChatSubmitting = true;
      const submitBtn = chatForm.querySelector('button[type="submit"]');
      if (submitBtn) submitBtn.disabled = true;

      chatInput.value = "";
      appendChatMessage("user", message);
      showThinkingIndicator();

      try {
        const resp = await API.sendChat(message, cart);
        removeThinkingIndicator();
        appendChatMessage("assistant", resp.reply, resp.suggested_products, resp.decision_slip, resp.bundle_offer, resp.comparison);

        console.log("[ChatAction] received resp.action:", resp.action);

        // Execute In-Chat Actions FIRST so cart is populated with any added items/bundles
        if (resp.action) {
          const act = resp.action;
          if (act.type === "ADD_TO_CART") {
            await addToCart(act.product_id, act.quantity || 1);
          } else if (act.type === "ADD_BUNDLE" && act.product_ids) {
            const discPct = resp.decision_slip ? resp.decision_slip.approved_discount_pct : (act.discount_pct || null);
            await addBundleToCart(act.product_ids, discPct);
          } else if (act.type === "REMOVE_FROM_CART") {
            await removeFromCart(act.product_id);
          } else if (act.type === "CLEAR_CART") {
            cart = [];
            lastAppliedDiscountPct = 0.0;
            currentDecisionSlip = null;
            saveCartToStorage();
            await updateCartUI();
            showToast("Cart cleared", "info");
          } else if (act.type === "START_CHECKOUT" || act.type === "RETRY_PAYMENT") {
            setTimeout(() => initiateRazorpayCheckout(), 400);
          } else if (act.type === "REQUEST_RECOVERY_LINK") {
            setTimeout(() => handleGenerateRecoveryLink(), 400);
          } else if (act.type === "OPEN_CART") {
            openCartDrawer();
          }
        }

        // Update Decision Slip & Cart UI
        if (resp.decision_slip) {
          currentDecisionSlip = resp.decision_slip;
          if (resp.decision_slip.approved_discount_pct > 0) {
            lastAppliedDiscountPct = resp.decision_slip.approved_discount_pct;
            saveCartToStorage();
          }
          await updateCartUI();
        }

        // Dynamically update prompt suggestion chips
        if (resp.quick_actions && resp.quick_actions.length > 0) {
          updateQuickActionChips(resp.quick_actions, resp.decision_slip);
        }

      } catch (err) {
        removeThinkingIndicator();
        appendChatMessage("assistant", "I had trouble processing that request. Please try again.");
      } finally {
        isChatSubmitting = false;
        if (submitBtn) submitBtn.disabled = false;
        chatInput.focus();
      }
    });
  }

  // Initial Prompt Suggestion Chips Click Handler
  document.querySelectorAll(".prompt-chip").forEach(chip => {
    chip.addEventListener("click", () => {
      const prompt = chip.getAttribute("data-prompt") || chip.textContent.trim().replace(/^[^a-zA-Z0-9]+/, '');
      if (chatInput && chatForm) {
        chatInput.value = prompt;
        chatForm.dispatchEvent(new Event("submit"));
      }
    });
  });

  // Reset Chat
  const clearChatBtn = document.getElementById("clear-chat-btn");
  if (clearChatBtn) {
    clearChatBtn.addEventListener("click", () => {
      const chatMessages = document.getElementById("chat-messages");
      if (chatMessages) {
        chatMessages.innerHTML = `
          <div class="flex items-start gap-2.5 chat-msg-ai">
            <div class="w-6 h-6 rounded-full bg-[#0c2340] text-white flex items-center justify-center text-[10px] font-bold shrink-0 mt-0.5">
              AI
            </div>
            <div class="bg-white border border-slate-200/90 rounded-2xl rounded-tl-sm p-4 max-w-[90%] text-xs sm:text-sm text-slate-700 space-y-2 shadow-2xs leading-relaxed">
              <p class="font-semibold text-slate-900">What are you shopping for?</p>
              <p class="text-xs text-slate-500">Tell me what you're looking for and I'll help build the right setup with eligible volume discounts.</p>
            </div>
          </div>
        `;
      }
      window.lucide?.createIcons();
      showToast("Chat reset", "info");
    });
  }

  window.lucide?.createIcons();
});

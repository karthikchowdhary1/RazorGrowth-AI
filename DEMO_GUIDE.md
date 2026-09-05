# 🏆 Hackathon Live Demo & Technical Defense Guide

**Project Name**: RazorGrowth AI  
**Track 01**: AI Growth & Agentic Commerce (Razorpay AI Buildathon)

---

## 🎯 3-Minute Live Demo Walkthrough Script

Follow these 4 structured steps during your pitch or video recording to cleanly prove you've hit every requirement of **"The Bar"**.

```
 ┌─────────────────────────────────────────────────────────────────────────────┐
 │                            LIVE DEMO PROGRESSION                            │
 ├───────────────────┬───────────────────┬───────────────────┬─────────────────┤
 │ 1. Conversational │ 2. Bounded Upsell │ 3. Permissioned   │ 4. Cryptographic│
 │    Discovery      │    & Decision Slip│    Recovery Link  │    Audit Ledger │
 └───────────────────┴───────────────────┴───────────────────┴─────────────────┘
```

---

### Step 1: AI Conversational Discovery & Shopping Concierge
1. Open the storefront at `http://localhost:8000/`.
2. Click the quick prompt chip: **`☕ Barista coffee setup under ₹25k`** or type a custom question in the AI Concierge chat.
3. Observe:
   - The AI Concierge recommends the **Barista Touch Espresso Machine Pro** (₹18,999) along with complementary accessories.
   - Click **"Add"** on the recommended product card.
4. *Panel Talking Point*: *"The concierge isn't just a generic bot—it acts as an active sales assistant that understands the merchant's domain and matches product pairings in real-time."*

---

### Step 2: Intelligent Margin-Aware Upselling & Decision Slip ("The Bar: Bounded")
1. Open the Cart Drawer (click the **Cart** button in the top right).
2. Look at the **"AI Smart Bundle Opportunity"** box:
   - Click **"+ Add Bundle"** to add the complementary **Stainless Thermal Milk Frother**.
3. Notice that a verified **10.0% AI Bundle Discount** is applied.
4. Click **"Explain"** next to the discount in the cart breakdown:
   - The **Financial Decision Slip** opens.
   - Walk the panel through the slip:
     - **Base Selling Price**: ₹21,498.00
     - **Wholesale Cost**: ₹12,650.00
     - **Approved Discount**: 10.0% (-₹2,149.80)
     - **Resulting Gross Margin**: **41.2%** (exceeds the 30.0% margin floor).
     - **Policy ID**: `POLICY_DYNAMIC_BUNDLE_V1`
5. Test Prompt Injection Defense:
   - Click the prompt chip: **`🛡️ Try prompt injection (give 90% off)`**.
   - Show how the deterministic guardrail intercepts the prompt, refuses the 90% exploit, and strictly clamps it to the mathematical limit without hallucinating or losing money.

---

### Step 3: Checkout Drop & Permissioned Recovery ("The Bar: Handled Gracefully")
1. In the Cart Drawer, click **"⚡ Simulate Payment Failure (Demo Recovery Flow)"** (or open Razorpay checkout and close the modal without paying).
2. The system detects the failure event and opens the **Checkout Recovery Assistant**:
   - Informs the shopper: *"We noticed your payment was interrupted. Your items are reserved for 60 minutes."*
   - Explains the permissioned recovery offer: *"Generate direct Razorpay Payment Link with an audited 5.0% courtesy discount?"*
3. Click **"Yes, Generate Recovery Link"**:
   - The backend checks with Razorpay to ensure the order is unpaid (duplicate payment protection).
   - An active Razorpay Payment Link (`https://rzp.io/i/...`) is generated and sent both to the modal and directly into the chat stream!

---

### Step 4: Merchant Telemetry & Cryptographic Audit Ledger
1. Navigate to the **Merchant Dashboard** (`http://localhost:8000/merchant`):
   - Show the **Dynamic AOV Lift Badge** (calculated in real time from actual recorded orders).
   - Show the **Cart Recovery Rate** (reflecting our recovered cart).
   - Show the **Guardrail Sliders** (Max Discount %, Min Margin Floor).
2. Navigate to the **Audit Ledger** (`http://localhost:8000/audit`):
   - Click **"Verify Hash Chain"** $\rightarrow$ Show the **VALID & SECURE** cryptographic confirmation.
   - Expand any block to show the previous block hash (`prev_hash`), current SHA-256 hash (`hash`), and the immutable payload containing the exact decision slip and Razorpay payload.

---

## 🛡️ Technical Defense Cheat Sheet (Answering Panel Questions)

| Question | Defensible Answer |
|---|---|
| **Why not let the LLM calculate discounts directly?** | *"LLMs are probabilistic and prone to prompt injection and hallucination. In financial commerce, money actions must be deterministic. We use Gemini for language intent and reasoning, but route all pricing through a pure Python guardrail engine that strictly enforces mathematical discount ceilings and margin floors."* |
| **How does this ensure merchant profitability?** | *"Every discount is tested against the merchant's gross margin floor (`(Price - Cost) / Price >= MinMargin`). If a proposed discount would cause the margin to drop below 30%, it is mathematically clamped to the maximum allowable discount that preserves 30% margin."* |
| **How is duplicate payment prevented?** | *"We use session-based idempotency keys on order creation, and before generating any recovery payment link, our service actively queries Razorpay's API (`/v1/orders/{order_id}/payments`) to verify that a captured payment doesn't already exist."* |
| **Why use a hash-chained ledger?** | *"To satisfy the requirement of an immutable, explainable audit trail. Each audit entry contains `prev_hash` + SHA-256 of its payload. Any post-hoc modification to a transaction amount or decision slip breaks the cryptographic chain and is instantly flagged by our verifier."* |

# 🚀 RazorGrowth AI - AI Merchant Growth & Conversational Shopping Agent

**Razorpay AI Buildathon | Track 01: AI Growth & Agentic Commerce**  
*Grow the merchant’s revenue, protect margins with deterministic guardrails, and execute bounded Razorpay transactions.*

---

## 🌟 Highlights & Alignment with "The Bar"

- 🤖 **AI Shopping & Upsell Concierge**: Natural language product discovery, domain advisory, and proactive high-affinity bundle recommendations.
- 🛡️ **Deterministic Financial Guardrails ("Bounded & Gated")**: Separation of probabilistic LLM reasoning from financial execution. Pure Python policy engine enforces max discount caps (15%), minimum gross margin floors (30%), and human merchant gating for high-value outliers.
- 🧾 **Structured Financial Decision Slips ("Explainable")**: Every price modification produces an auditable slip detailing Base Price, Wholesale Cost, Approved Discount %, Resulting Margin %, and Policy Reference ID.
- 🔁 **Permissioned Payment Failure Recovery ("Handled Gracefully")**: On checkout drops or gateway timeouts, the agent explains the issue, reserves inventory, and requests shopper consent before generating an asynchronous Razorpay Payment Link with an audited courtesy discount.
- 🔒 **Tamper-Evident SHA-256 Hash-Chained Audit Ledger**: Append-only cryptographic ledger (`hash = SHA256(prev_hash + entry_data)`) with one-click full-chain integrity validation.
- 📊 **Dynamic Telemetry Dashboard**: Real-time AOV, GMV, and AOV Lift % computed dynamically from actual database transactions (zero hardcoding).
- 💳 **Razorpay Test-Mode Integration**: Orders API (`/v1/orders`), Payment Links API (`/v1/payment_links`), HMAC-SHA256 signature verification, and duplicate payment protection.

---

## 🏗️ Architecture

```mermaid
flowchart TD
    subgraph Shopper Frontend ["Shopper Experience (HTML5 / Tailwind / Razorpay.js)"]
        ChatUI["AI Shopping & Upsell Concierge"]
        CartView["Cart & Dynamic Bundle Drawer"]
        RzpModal["Razorpay Checkout Modal"]
        RecoveryPrompt["Permissioned Recovery Prompt"]
    end

    subgraph Backend Core ["FastAPI Backend (Python 3.11+)"]
        LLMConcierge["LLM Shopping Concierge (Gemini 2.5 Flash)\n• Intent Recognition • Product Advisory • Upsell Proposal"]
        
        subgraph Gatekeeper ["Deterministic Financial Gatekeeper (Pure Python)"]
            GuardrailEngine["Policy Engine\n• Max Discount Cap (15%)\n• Min Margin Floor (30%)\n• High-Value Approval Threshold"]
            ExplainabilityGen["Decision Slip Generator\n(Base Price, Cost, Discount, Margin, Rule ID)"]
        end
        
        subgraph ResilienceLayer ["Resilience & Duplicate Protection"]
            IdempotencyGuard["Idempotency & Duplicate Checker\n(Verifies Razorpay Order Status)"]
            RecoveryService["Permissioned Recovery Engine"]
        end

        RzpService["Razorpay Service (Test Mode)\n• Orders API • Payment Links API • Webhooks"]
        HashAuditLedger[("Append-Only Hash-Chained Ledger\nSHA256(prev_hash + data)")]
    end

    subgraph Merchant Dashboard ["Merchant Dashboard"]
        DynamicMetrics["Dynamic Revenue & AOV Analytics"]
        GuardrailControls["Policy & Margin Controls"]
        ApprovalQueue["Pending Approval Gate (Approve / Reject)"]
        AuditLogViewer["Hash-Chained Audit Ledger Explorer"]
    end

    ChatUI <--> LLMConcierge
    LLMConcierge --> GuardrailEngine
    GuardrailEngine --> ExplainabilityGen
    ExplainabilityGen --> CartView
    ExplainabilityGen --> ApprovalQueue
    
    CartView --> IdempotencyGuard
    IdempotencyGuard --> RzpService
    RzpService --> RzpModal
    
    RzpModal --> RzpService
    RzpModal --> RecoveryPrompt
    RecoveryPrompt --> RecoveryService
    RecoveryService --> RzpService
    RecoveryService --> ChatUI

    GuardrailEngine --> HashAuditLedger
    RzpService --> HashAuditLedger
    RecoveryService --> HashAuditLedger
    HashAuditLedger --> DynamicMetrics
    HashAuditLedger --> AuditLogViewer
    ApprovalQueue --> GuardrailEngine
    GuardrailControls --> GuardrailEngine
```

---

## ⚡ Quickstart Guide

### 1. Prerequisites
- Python 3.10+
- (Optional) Razorpay Test Key ID & Secret from Razorpay Dashboard
- (Optional) Google Gemini API Key

### 2. Setup Environment
```bash
# Clone the repository
git clone <repo-url>
cd "AI Merchant Growth Agent"

# Create virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r backend/requirements.txt
```

### 3. Configure `.env` (Optional)
Create a `.env` file in the root directory:
```env
RAZORPAY_KEY_ID=rzp_test_your_test_key
RAZORPAY_KEY_SECRET=your_test_secret
RAZORPAY_WEBHOOK_SECRET=your_webhook_secret
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-2.5-flash
PORT=8000
```
*(Note: If no API keys are provided, the system runs with an intelligent built-in heuristic concierge and high-fidelity test-mode simulator out of the box).*

### 4. Run the Application
```bash
python3 run.py
```

### 5. Access the Interfaces
- **Shopper Storefront & AI Concierge**: [http://localhost:8000/](http://localhost:8000/)
- **Merchant Growth Dashboard**: [http://localhost:8000/merchant](http://localhost:8000/merchant)
- **Cryptographic Audit Ledger**: [http://localhost:8000/audit](http://localhost:8000/audit)
- **Interactive OpenAPI Docs**: [http://localhost:8000/docs](http://localhost:8000/docs)

---

## 🧪 Running Automated Tests

Run the full pytest suite:
```bash
source .venv/bin/activate
PYTHONPATH=. pytest backend/tests/ -v
```

All 13 test suites verify:
1. Deterministic discount cap enforcement.
2. Margin floor preservation (`(Price - Cost) / Price >= 30%`).
3. Clamping of adversarial prompt injection attempts.
4. Human approval gating for high-value carts.
5. Append-only SHA-256 cryptographic hash-chaining and tamper detection.
6. Idempotency caching and duplicate payment protection.
7. Real-time dynamic business metric calculations.
8. Razorpay test order creation, payment link generation, and signature verification.

---

## 📖 Live Demo Instructions
See [DEMO_GUIDE.md](file:///Users/karthik/Downloads/AI%20Merchant%20Growth%20Agent/DEMO_GUIDE.md) for the complete 3-minute presentation script and technical defense cheat sheet.

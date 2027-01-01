# RazorGrowth AI

A conversational storefront built for the Razorpay AI Buildathon. Shoppers can find products, edit a cart in chat and retry an interrupted checkout. Merchants set discount limits and can inspect how the app calculated each offer.

**[Walk through the demo](DEMO_GUIDE.md)** · [Run locally](#run-locally) · [How it works](#how-it-works) · [Tests](#tests)

![RazorGrowth storefront showing a two-item coffee bundle and its calculated price](docs/images/storefront.jpg)

## A checkout in three steps

1. **Build a cart.** The featured coffee bundle costs ₹21,498 before discounts. The storefront and cart both call the pricing API. With the default settings, the 12% offer comes to ₹18,918.24.
2. **Ask for 50% off.** The merchant caps discounts at 15% and sets a 30% gross margin floor. The pricing engine approves 15% for this bundle, leaving a 30.8% gross margin. The shopper can inspect the calculation.
3. **Recover a dropped checkout.** The shopper chooses whether to request a link. The server compares the original discount with the recovery offer and checks the better one against current policy. In this example, the total stays at ₹18,273.30.

| Discount decision | Local recovery preview |
| --- | --- |
| [![Decision slip with the requested and approved discounts](docs/images/decision.jpg)](docs/images/decision.jpg) | [![Recovery preview keeping the same total after checkout was interrupted](docs/images/recovery.jpg)](docs/images/recovery.jpg) |

## Run locally

Use Python 3.12 for the tested setup. The default demo needs no API keys. The browser loads styles, icons and product images from external CDNs.

```bash
git clone https://github.com/karthikchowdhary1/RazorGrowth-AI.git
cd RazorGrowth-AI
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
RAZORGROWTH_DATA_DIR=.local-demo python run.py
```

On Windows PowerShell, create the environment with `py -3.12 -m venv .venv`, activate it with `.venv\Scripts\Activate.ps1`, then run the same pip command. Set `$env:RAZORGROWTH_DATA_DIR = ".local-demo"` before running `python run.py`.

Open the [store](http://127.0.0.1:8000/), [merchant dashboard](http://127.0.0.1:8000/merchant), [audit ledger](http://127.0.0.1:8000/audit) or [FastAPI docs](http://127.0.0.1:8000/docs). The [demo guide](DEMO_GUIDE.md) gives the exact clicks and expected results.

### Optional integrations

Copy [.env.example](.env.example) to `.env` in the repository root and uncomment only the settings you need. Keep credentials out of Git.

- **Groq** can rephrase the response when `GROQ_API_KEY` is set. Python selects products, actions and prices before the model runs. If the model is unavailable, the shopper still gets the local response.
- **Razorpay** supports test orders and payment links with `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET`. Use test credentials only. Without them, checkout simulates an interruption and shows a local recovery preview. The **Simulate Checkout Drop** button keeps the example local even with test keys configured.

## How it works

| Component | Responsibility |
| --- | --- |
| [JavaScript storefront](backend/app/static/app.js) | Sends chat and cart requests to FastAPI, restores the cart from localStorage and renders checkout, error and retry states. |
| [Shopping assistant](backend/app/services/llm_concierge.py) | Interprets the shopper’s message, searches the catalogue, proposes cart actions and optionally asks Groq to phrase a reply. |
| [Pricing engine](backend/app/core/guardrails.py) | Evaluates the discount cap, margin floor and merchant approval threshold. Returns a decision slip with the calculation. |
| [Checkout API](backend/app/api/checkout_routes.py) | Reuses successful orders for repeated idempotency keys, reports interrupted checkouts and checks recovery requests. |
| [Merchant analytics](backend/app/services/metrics_service.py) | Compares average order values for standard and assisted orders using local transaction records. |
| [Audit ledger](backend/app/core/audit_ledger.py) | Links JSON records with SHA-256 hashes so the verification view can flag inconsistent entries. |

### Merchant view

![Merchant dashboard with sample transactions, average order values and editable pricing rules](docs/images/merchant.jpg)

The dashboard includes seeded examples. The recovery link rate is the share of recorded failures marked with a link. It does not establish that a shopper completed payment. The displayed order values and lift describe demo data.

## Tests

From the repository root with the virtual environment active, run the full suite or just the checkout cases.

```bash
python -m pytest -q
python -m pytest -q backend/tests/test_checkout_recovery.py
```

The [test suite](backend/tests) uses temporary data and disables local payment and model credentials. It covers cart changes, policy limits, model fallbacks, duplicate orders, recovery and audit verification.

## Demo boundaries

This is a local, single-process prototype. The browser supplies cart data, merchant pages lack authentication, and sessions, approvals and idempotency keys live in memory. Use sample data only. A production version would need server-side catalogue pricing, access controls, durable order storage and reconciliation against confirmed payments.

The quickstart keeps generated files in the ignored `.local-demo/` directory. Running without `RAZORGROWTH_DATA_DIR` uses the original `backend/data/` directory.

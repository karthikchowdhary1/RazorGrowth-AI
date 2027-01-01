# Try a checkout in three minutes

Start the app with the [README instructions](README.md#run-locally). Use a fresh browser profile and the default settings, with no API keys. The prices below use the sample catalogue.

## 1. Add a bundle and reload

Open the [store](http://127.0.0.1:8000/) and select **+ Add Bundle to Cart** on the featured coffee bundle. Check that the two products total **₹18,918.24** after the 12% discount. Reload the page and open **Cart** again. Both products and the discount should still be there.

## 2. Ask for a larger discount

Close the cart. Select **Test 50% Request** on the featured bundle. In the assistant, select **View financial decision**.

![Discount decision showing the original price, adjusted price and margin check](docs/images/decision.jpg)

The shop allows up to 15% off and requires a 30% gross margin. On this cart, 15% off saves ₹3,224.70. The resulting **₹18,273.30** leaves a 30.8% margin, so the merchant’s discount cap determines the price.

## 3. Interrupt checkout and recover the cart

Close the decision slip and assistant. Open **Cart**, select **Simulate Checkout Drop (Demo Recovery)** and then **Generate Payment Link**. The alternative **Return to Cart** keeps the shopper in control.

![The preview retains the 15% discount and offers no external payment action](docs/images/recovery.jpg)

The default recovery offer is 5%. Applying it in place of 15% would increase the price. The preview keeps **₹18,273.30** after rechecking the current rules. Local simulation sends no payment link and takes no payment.

## 4. Check the merchant side

Open the [merchant dashboard](http://127.0.0.1:8000/merchant). A link request changes the recovery metric. It does not add a captured order. The dashboard includes sample records, so the exact counts depend on previous runs.

Open the [audit ledger](http://127.0.0.1:8000/audit). Look for the discount decision, payment failure and recovery link, then select **Verify Hash Chain** to check the recorded sequence.

## What to inspect in the code

- [Cart state tests](backend/tests/test_cart_state_synchronization.py) cover adding products and retaining a bundle after a refresh.
- [Checkout tests](backend/tests/test_checkout_recovery.py) check a repeated order, an existing discount, a paid order and a cart that needs approval.
- [Groq tests](backend/tests/test_groq_integration.py) exercise missing credentials, model errors, and empty replies.

To repeat the walkthrough with fresh data, use a new private browser session and a new directory under `.local-demo/` for `RAZORGROWTH_DATA_DIR`. The browser stores the cart separately from the server’s transaction records.

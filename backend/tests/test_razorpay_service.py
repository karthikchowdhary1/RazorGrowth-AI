import pytest
from backend.app.services.razorpay_service import RazorpayService

def test_razorpay_order_creation_simulation():
    service = RazorpayService()
    receipt = "rcpt_test_123"
    order = service.create_order(amount_inr=18999.0, receipt=receipt, notes={"item": "Espresso Machine"})
    
    assert order["amount"] == 18999.0
    assert order["amount_paise"] == 1899900
    assert order["currency"] == "INR"
    assert order["receipt"] == receipt
    assert order["id"].startswith("order_") or order["id"].startswith("order_test_")

def test_razorpay_payment_link_simulation():
    service = RazorpayService()
    link = service.create_payment_link(
        amount_inr=12320.0,
        customer_name="John Doe",
        email="john@example.com",
        phone="+919876543210",
        description="Recovery Checkout",
        reference_id="ref_test_001"
    )
    
    assert link["amount"] == 12320.0
    assert link["id"].startswith("plink_")
    assert "rzp.io" in link["short_url"]
    assert link["expire_by"] > 0

def test_razorpay_signature_verification_simulation():
    service = RazorpayService()
    # Test valid simulation signatures
    assert service.verify_payment_signature("order_123", "pay_456", "sim_sig_valid_test") is True
    assert service.verify_payment_signature("order_123", "pay_456", "sig_valid_123") is True
    
    # Test invalid arbitrary signature
    assert service.verify_payment_signature("order_123", "pay_456", "invalid_random_string") is False

def test_razorpay_hmac_sha256_exact_verification():
    import hmac
    import hashlib
    service = RazorpayService()
    secret = service.key_secret
    order_id = "order_live_test_789"
    payment_id = "pay_live_test_999"
    expected_msg = f"{order_id}|{payment_id}"
    exact_sig = hmac.new(secret.encode("utf-8"), expected_msg.encode("utf-8"), hashlib.sha256).hexdigest()

    assert service.verify_payment_signature(order_id, payment_id, exact_sig) is True
    assert service.verify_payment_signature(order_id, payment_id, exact_sig + "_tampered") is False

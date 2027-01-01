"""Exercise the storefront's retry flow without calling the payment gateway."""
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from backend.app.api.checkout_routes import razorpay_service
from backend.app.main import app


client = TestClient(app)
checkout = "/api/v1/checkout"


@pytest.fixture
def bundle():
    products = client.get("/api/v1/shopper/catalog").json()
    return [
        dict(product_id=p["id"], product_name=p["name"], unit_price=p["price"],
             unit_cost=p["cost_price"], quantity=1)
        for p in products if p["id"] in {"prod_espresso_pro", "prod_milk_frother"}
    ]


def recovery_payload(order_id, cart):
    return dict(session_id="retry-demo", order_id=order_id, cart_items=cart,
                failed_reason="Checkout closed")


def test_demo_recovery_preserves_discount_without_gateway_calls(bundle, monkeypatch):
    # Simulate a developer who has configured the SDK but clicks the demo button.
    gateway = Mock()
    monkeypatch.setattr(razorpay_service, "is_live_test_mode", True)
    monkeypatch.setattr(razorpay_service, "client", gateway)
    payload = recovery_payload("ord_sim_fail_bundle", bundle)
    result = client.post(f"{checkout}/report-failure", json={
        "session_id": payload["session_id"], "order_id": payload["order_id"],
        "discount_pct": 15, "amount": 18273.30,
    })
    assert result.status_code == 200
    response = client.post(f"{checkout}/request-recovery-link", json=payload)
    assert response.status_code == 200
    assert response.json()["payment_link_id"].startswith("plink_test_")
    assert response.json()["final_amount"] == 18273.30
    assert gateway.mock_calls == []


def test_repeat_checkout_and_recovery_keep_the_same_quote(bundle):
    payload = dict(session_id="retry-demo", idempotency_key="retry-bundle-12",
                   items=bundle, discount_pct=12)
    order = client.post(f"{checkout}/create-order", json=payload).json()
    retry = client.post(f"{checkout}/create-order", json=payload).json()
    assert order["order_id"] == retry["order_id"]
    assert order["amount"] == 18918.24
    recovery = client.post(f"{checkout}/request-recovery-link",
                           json=recovery_payload(order["order_id"], bundle))
    assert recovery.json()["final_amount"] == order["amount"]


def test_expensive_cart_still_requires_review_during_recovery(bundle, monkeypatch):
    create_link = Mock()
    monkeypatch.setattr(razorpay_service, "create_payment_link", create_link)
    cart = [dict(item, quantity=2) for item in bundle]
    response = client.post(f"{checkout}/request-recovery-link",
                           json=recovery_payload("ord_sim_fail_large", cart))
    assert response.status_code == 409
    create_link.assert_not_called()


def test_already_paid_order_cannot_generate_another_link(bundle, monkeypatch):
    monkeypatch.setattr(razorpay_service, "is_order_already_paid", lambda order_id: True)
    create_link = Mock()
    monkeypatch.setattr(razorpay_service, "create_payment_link", create_link)
    response = client.post(f"{checkout}/request-recovery-link",
                           json=recovery_payload("order_paid", bundle))
    assert response.status_code == 400
    create_link.assert_not_called()

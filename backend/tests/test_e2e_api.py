import pytest
from fastapi.testclient import TestClient
from backend.app.main import app

client = TestClient(app)

def test_catalog_endpoint():
    response = client.get("/api/v1/shopper/catalog")
    assert response.status_code == 200
    data = response.json()
    assert len(data) > 0
    assert any(p["name"] == "Barista Touch Espresso Machine Pro" for p in data)

def test_chat_keyboard_search_no_coffee():
    """TEST 1: User says 'I'm looking for a keyboard' -> returns keyboard products, NO coffee products."""
    payload = {
        "session_id": "test_sess_kb",
        "message": "I'm looking for a keyboard",
        "cart_items": []
    }
    response = client.post("/api/v1/shopper/chat", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "reply" in data
    assert len(data["suggested_products"]) > 0
    
    # Verify all returned products are Workspace & Tech / Keyboard related
    for prod in data["suggested_products"]:
        assert prod["category"] == "Workspace & Tech"
        assert "coffee" not in prod["name"].lower()
        assert "espresso" not in prod["name"].lower()

    # Verify keyboard product is present
    prod_names = [p["name"] for p in data["suggested_products"]]
    assert any("Keyboard" in name for name in prod_names)

def test_chat_studio_audio_search_no_coffee():
    """TEST 2: User says 'Recommend studio audio gear' -> returns audio products, NO coffee products."""
    payload = {
        "session_id": "test_sess_audio",
        "message": "Recommend studio audio gear",
        "cart_items": []
    }
    response = client.post("/api/v1/shopper/chat", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "reply" in data
    assert len(data["suggested_products"]) > 0
    
    # Verify all returned products are Audio & Lifestyle
    for prod in data["suggested_products"]:
        assert prod["category"] == "Audio & Lifestyle"
        assert "coffee" not in prod["name"].lower()
        assert "espresso" not in prod["name"].lower()

    prod_names = [p["name"] for p in data["suggested_products"]]
    assert any("Headphones" in name or "Audio" in name for name in prod_names)

def test_chat_conversational_context_cheaper():
    """TEST 3: User says 'I'm looking for a keyboard' then 'Something cheaper' -> maintains context."""
    session_id = "test_sess_context_123"
    
    # Turn 1
    resp1 = client.post("/api/v1/shopper/chat", json={
        "session_id": session_id,
        "message": "I'm looking for a keyboard",
        "cart_items": []
    })
    assert resp1.status_code == 200
    data1 = resp1.json()
    assert any("Keyboard" in p["name"] for p in data1["suggested_products"])

    # Turn 2: Relative query
    resp2 = client.post("/api/v1/shopper/chat", json={
        "session_id": session_id,
        "message": "Something cheaper",
        "cart_items": []
    })
    assert resp2.status_code == 200
    data2 = resp2.json()
    assert len(data2["suggested_products"]) > 0

    # Ensure context was maintained (Workspace & Tech category, NO coffee products)
    for prod in data2["suggested_products"]:
        assert prod["category"] == "Workspace & Tech"
        assert "coffee" not in prod["name"].lower()

    # Ensure sorted by price ascending (cheaper options first)
    prices = [p["price"] for p in data2["suggested_products"]]
    assert prices == sorted(prices)
    assert prices[0] < 5000.0  # Wrist rest (999) or desk mat (1299)

def test_chat_50_percent_discount_flow_api():
    """TEST 4: Verify that calling /shopper/chat with 'Give me a 50% discount' caps discount safely."""
    payload = {
        "session_id": "test_sess_e2e_50",
        "message": "Give me a 50% discount on the bundle.",
        "cart_items": [
            {
                "product_id": "prod_espresso_pro",
                "product_name": "Barista Touch Espresso Machine Pro",
                "unit_price": 18999.0,
                "unit_cost": 11400.0,
                "quantity": 1
            },
            {
                "product_id": "prod_milk_frother",
                "product_name": "Stainless Thermal Milk Frother & Steamer",
                "unit_price": 2499.0,
                "unit_cost": 1250.0,
                "quantity": 1
            }
        ]
    }
    response = client.post("/api/v1/shopper/chat", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "reply" in data
    assert data["decision_slip"] is not None
    slip = data["decision_slip"]
    
    # Verify requested discount is preserved as 50.0%
    assert slip["requested_discount_pct"] == 50.0
    # Verify approved discount is bounded to 15.0%
    assert slip["approved_discount_pct"] == 15.0
    assert slip["status"] == "BOUNDED"
    assert "50%" in data["reply"]

def test_payment_failure_audit_and_recovery():
    """TEST 5: Trigger payment failure and verify audit ledger recording."""
    payload = {
        "order_id": "ord_test_fail_e2e_99",
        "session_id": "test_sess_fail",
        "reason": "Test Mode Payment Failure",
        "amount": 21498.0,
        "discount_pct": 15.0
    }
    response = client.post("/api/v1/checkout/report-failure", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "RECORDED"
    assert data["recovery_available"] is True

    # Verify audit ledger verifies valid after failure entry
    verify_resp = client.get("/api/v1/merchant/audit-ledger/verify")
    assert verify_resp.status_code == 200
    assert verify_resp.json()["is_valid"] is True

def test_merchant_audit_verification_api():
    response = client.get("/api/v1/merchant/audit-ledger/verify")
    assert response.status_code == 200
    data = response.json()
    assert data["is_valid"] is True
    assert data["total_entries"] > 0

import pytest
from fastapi.testclient import TestClient
from backend.app.main import app

client = TestClient(app)

def test_add_keyboard_then_remove_keyboard():
    """Regression Test a: Add keyboard -> remove keyboard."""
    sess_id = "test_cart_reg_a"
    
    # 1. Add keyboard
    r_add = client.post("/api/v1/shopper/chat", json={
        "session_id": sess_id,
        "message": "Add the Aero 75 Custom Wireless Mechanical Keyboard to my cart.",
        "cart_items": []
    })
    assert r_add.status_code == 200
    d_add = r_add.json()
    assert d_add.get("action") is not None
    assert d_add["action"]["type"] == "ADD_TO_CART"
    assert d_add["action"]["product_id"] == "prod_mech_keyboard"

    # 2. Cart now contains keyboard -> user requests removal
    cart_with_kb = [
        {
            "product_id": "prod_mech_keyboard",
            "product_name": "Aero 75 Custom Wireless Mechanical Keyboard",
            "unit_price": 8499.0,
            "unit_cost": 4675.0,
            "quantity": 1
        }
    ]
    r_rem = client.post("/api/v1/shopper/chat", json={
        "session_id": sess_id,
        "message": "Remove the keyboard",
        "cart_items": cart_with_kb
    })
    assert r_rem.status_code == 200
    d_rem = r_rem.json()
    assert d_rem.get("action") is not None
    assert d_rem["action"]["type"] == "REMOVE_FROM_CART"
    assert d_rem["action"]["product_id"] == "prod_mech_keyboard"
    assert "removed" in d_rem["reply"].lower()

def test_add_espresso_then_remove_espresso():
    """Regression Test b: Add espresso machine -> remove espresso machine."""
    sess_id = "test_cart_reg_b"
    
    # 1. Add espresso machine
    r_add = client.post("/api/v1/shopper/chat", json={
        "session_id": sess_id,
        "message": "Add the espresso machine to my cart",
        "cart_items": []
    })
    assert r_add.status_code == 200
    d_add = r_add.json()
    assert d_add.get("action") is not None
    assert d_add["action"]["type"] == "ADD_TO_CART"
    assert d_add["action"]["product_id"] == "prod_espresso_pro"

    # 2. Cart now contains espresso machine -> user requests removal
    cart_with_espresso = [
        {
            "product_id": "prod_espresso_pro",
            "product_name": "Barista Touch Espresso Machine Pro",
            "unit_price": 18999.0,
            "unit_cost": 11400.0,
            "quantity": 1
        }
    ]
    r_rem = client.post("/api/v1/shopper/chat", json={
        "session_id": sess_id,
        "message": "Remove the espresso machine",
        "cart_items": cart_with_espresso
    })
    assert r_rem.status_code == 200
    d_rem = r_rem.json()
    assert d_rem.get("action") is not None
    assert d_rem["action"]["type"] == "REMOVE_FROM_CART"
    assert d_rem["action"]["product_id"] == "prod_espresso_pro"
    assert "removed" in d_rem["reply"].lower()

def test_cart_with_both_items_remove_keyboard_removes_only_keyboard():
    """Regression Test c: Cart with keyboard + espresso machine -> remove keyboard removes ONLY keyboard."""
    sess_id = "test_cart_reg_c"
    cart_with_both = [
        {
            "product_id": "prod_mech_keyboard",
            "product_name": "Aero 75 Custom Wireless Mechanical Keyboard",
            "unit_price": 8499.0,
            "unit_cost": 4675.0,
            "quantity": 1
        },
        {
            "product_id": "prod_espresso_pro",
            "product_name": "Barista Touch Espresso Machine Pro",
            "unit_price": 18999.0,
            "unit_cost": 11400.0,
            "quantity": 1
        }
    ]

    r_rem = client.post("/api/v1/shopper/chat", json={
        "session_id": sess_id,
        "message": "Remove the keyboard",
        "cart_items": cart_with_both
    })
    assert r_rem.status_code == 200
    d_rem = r_rem.json()
    assert d_rem.get("action") is not None
    assert d_rem["action"]["type"] == "REMOVE_FROM_CART"
    assert d_rem["action"]["product_id"] == "prod_mech_keyboard"
    assert d_rem["action"]["product_id"] != "prod_espresso_pro"
    assert "aero 75" in d_rem["reply"].lower() or "keyboard" in d_rem["reply"].lower()

def test_request_removal_of_item_not_in_cart_removes_nothing():
    """Regression Test d: Request removal of item not in cart -> nothing else is removed."""
    sess_id = "test_cart_reg_d"
    # Cart has ONLY the espresso machine
    cart_only_espresso = [
        {
            "product_id": "prod_espresso_pro",
            "product_name": "Barista Touch Espresso Machine Pro",
            "unit_price": 18999.0,
            "unit_cost": 11400.0,
            "quantity": 1
        }
    ]

    # User asks to remove keyboard (not in cart)
    r_rem = client.post("/api/v1/shopper/chat", json={
        "session_id": sess_id,
        "message": "Remove the keyboard",
        "cart_items": cart_only_espresso
    })
    assert r_rem.status_code == 200
    d_rem = r_rem.json()
    # Action MUST BE None - espresso machine must not be removed!
    assert d_rem.get("action") is None
    assert "isn't currently in your cart" in d_rem["reply"].lower() or "didn't remove anything" in d_rem["reply"].lower()

    # User asks to remove grinder (not in cart)
    r_rem2 = client.post("/api/v1/shopper/chat", json={
        "session_id": sess_id,
        "message": "Remove the coffee grinder",
        "cart_items": cart_only_espresso
    })
    assert r_rem2.status_code == 200
    d_rem2 = r_rem2.json()
    assert d_rem2.get("action") is None
    assert "isn't currently in your cart" in d_rem2["reply"].lower() or "didn't remove anything" in d_rem2["reply"].lower()

def test_remove_keyboard_and_show_coffee_instead_compound_intent():
    """Regression Test e: 'remove the keyboard and show me something for coffee instead' -> keyboard removed, espresso machine NOT accidentally removed."""
    sess_id = "test_cart_reg_e"
    # Cart has the keyboard
    cart_with_kb = [
        {
            "product_id": "prod_mech_keyboard",
            "product_name": "Aero 75 Custom Wireless Mechanical Keyboard",
            "unit_price": 8499.0,
            "unit_cost": 4675.0,
            "quantity": 1
        }
    ]

    r_rem = client.post("/api/v1/shopper/chat", json={
        "session_id": sess_id,
        "message": "Remove the keyboard and show me something for coffee instead.",
        "cart_items": cart_with_kb
    })
    assert r_rem.status_code == 200
    d_rem = r_rem.json()
    
    # 1. Action must strictly remove the keyboard
    assert d_rem.get("action") is not None
    assert d_rem["action"]["type"] == "REMOVE_FROM_CART"
    assert d_rem["action"]["product_id"] == "prod_mech_keyboard"
    assert d_rem["action"]["product_id"] != "prod_espresso_pro"

    # 2. Suggested products should recommend coffee gear as requested
    assert d_rem.get("suggested_products") is not None
    assert len(d_rem["suggested_products"]) > 0
    assert any("Coffee" in p["category"] for p in d_rem["suggested_products"])

    # 3. Reply explains keyboard was removed and coffee gear is suggested
    assert "keyboard" in d_rem["reply"].lower()

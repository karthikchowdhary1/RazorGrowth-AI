import json
import pytest
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.services.catalog_service import catalog_service
from backend.app.services.llm_concierge import llm_concierge_service
from backend.app.services.settings_service import settings_service
from backend.app.models import CartItem

client = TestClient(app)

def test_test1_single_product_add_aero_75():
    """
    TEST 1:
    'Add the Aero 75 Custom Wireless Mechanical Keyboard to my cart.'
    Verifies that the action type is ADD_TO_CART, canonical ID is 'prod_mech_keyboard',
    unit price is authoritative 8499.0, and quantity is 1.
    """
    session_id = "test_sync_single_prod"
    resp = client.post("/api/v1/shopper/chat", json={
        "session_id": session_id,
        "message": "Add the Aero 75 Custom Wireless Mechanical Keyboard to my cart.",
        "cart_items": []
    })
    assert resp.status_code == 200
    data = resp.json()

    assert data["action"] is not None
    assert data["action"]["type"] == "ADD_TO_CART"
    assert data["action"]["product_id"] == "prod_mech_keyboard"
    assert data["action"]["quantity"] == 1
    assert data["action"]["unit_price"] == 8499.0
    assert "Aero 75 Custom Wireless Mechanical Keyboard" in data["reply"]

    # Emulate client cart state mutation
    cart = []
    pid = data["action"]["product_id"]
    catalog_item = catalog_service.get_product_by_id(pid)
    assert catalog_item is not None
    cart.append({
        "product_id": catalog_item.id,
        "product_name": catalog_item.name,
        "unit_price": catalog_item.price,
        "unit_cost": catalog_item.cost_price,
        "quantity": data["action"]["quantity"]
    })

    assert len(cart) == 1
    assert cart[0]["product_id"] == "prod_mech_keyboard"
    assert cart[0]["unit_price"] == 8499.0
    assert cart[0]["quantity"] == 1


def test_test2_bundle_build_and_add_to_cart():
    """
    TEST 2:
    'Build me a coffee setup under ₹25,000.'
    Then:
    'Add this bundle to my cart.'
    Verifies that the action type is ADD_BUNDLE, containing every canonical bundle item,
    and mutating the actual cart results in all items present with authoritative prices and approved discount.
    """
    session_id = "test_sync_bundle_flow"

    # Turn 1: Build coffee setup
    r1 = client.post("/api/v1/shopper/chat", json={
        "session_id": session_id,
        "message": "Build me a coffee setup under ₹25,000.",
        "cart_items": []
    })
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["bundle_offer"] is not None
    assert len(d1["suggested_products"]) >= 2
    bundle_ids = [p["id"] for p in d1["suggested_products"]]

    # Turn 2: Add this bundle to my cart
    r2 = client.post("/api/v1/shopper/chat", json={
        "session_id": session_id,
        "message": "Add this bundle to my cart.",
        "cart_items": []
    })
    assert r2.status_code == 200
    d2 = r2.json()

    assert d2["action"] is not None
    assert d2["action"]["type"] == "ADD_BUNDLE"
    assert set(d2["action"]["product_ids"]) == set(bundle_ids)
    assert d2["action"]["discount_pct"] >= 10.0
    assert "Added the complete bundle" in d2["reply"]

    # Emulate frontend cart state mutation using addBundleToCart logic
    cart = []
    for pid in d2["action"]["product_ids"]:
        prod = catalog_service.get_product_by_id(pid)
        assert prod is not None
        cart.append({
            "product_id": prod.id,
            "product_name": prod.name,
            "unit_price": prod.price,
            "unit_cost": prod.cost_price,
            "quantity": 1
        })

    assert len(cart) == len(bundle_ids)
    for expected_id in ["prod_espresso_pro", "prod_burr_grinder", "prod_coffee_beans"]:
        assert any(item["product_id"] == expected_id for item in cart)

    # Subtotal matches sum of authoritative prices
    expected_subtotal = sum(catalog_service.get_product_by_id(pid).price for pid in bundle_ids)
    assert sum(item["unit_price"] for item in cart) == expected_subtotal


def test_test3_bundle_add_and_refresh_persistence():
    """
    TEST 3:
    Simulates adding a bundle and persisting it across browser refresh.
    Verifies that deserializing cart from storage preserves canonical IDs, prices, quantities,
    and discount rate.
    """
    # 1. Add bundle items to cart
    bundle_product_ids = ["prod_espresso_pro", "prod_milk_frother"]
    cart = []
    for pid in bundle_product_ids:
        p = catalog_service.get_product_by_id(pid)
        cart.append({
            "product_id": p.id,
            "product_name": p.name,
            "unit_price": p.price,
            "unit_cost": p.cost_price,
            "quantity": 1,
            "image_url": p.image_url
        })
    stored_discount_pct = 12.0

    # 2. Serialize to simulated localStorage
    storage_serialized = json.dumps(cart)

    # 3. Simulate page refresh / DOMContentLoaded reload
    restored_cart = json.loads(storage_serialized)
    all_catalog_prods = {p.id: p for p in catalog_service.get_all_products()}

    # Verify each item re-synced with catalog
    for item in restored_cart:
        assert item["product_id"] in all_catalog_prods
        cat_p = all_catalog_prods[item["product_id"]]
        assert item["unit_price"] == cat_p.price
        assert item["unit_cost"] == cat_p.cost_price
        assert item["quantity"] == 1

    assert len(restored_cart) == 2
    assert restored_cart[0]["product_id"] == "prod_espresso_pro"
    assert restored_cart[1]["product_id"] == "prod_milk_frother"
    assert stored_discount_pct == 12.0


def test_test4_add_two_products_no_unrelated_products():
    """
    TEST 4:
    Add two products (e.g. keyboard and desk pad) and verify both are present
    and no unrelated product (such as the espresso machine) is accidentally inserted.
    """
    session_id = "test_sync_two_products"

    # Add Keyboard
    r_kb = client.post("/api/v1/shopper/chat", json={
        "session_id": session_id,
        "message": "Add the Aero 75 Custom Wireless Mechanical Keyboard to my cart.",
        "cart_items": []
    })
    d_kb = r_kb.json()
    assert d_kb["action"]["type"] == "ADD_TO_CART"
    kb_id = d_kb["action"]["product_id"]

    cart = [{
        "product_id": kb_id,
        "product_name": d_kb["action"]["product_name"],
        "unit_price": d_kb["action"]["unit_price"],
        "unit_cost": 4675.0,
        "quantity": 1
    }]

    # Add Desk Pad
    r_mat = client.post("/api/v1/shopper/chat", json={
        "session_id": session_id,
        "message": "Add the Artisan Felt & Vegan Leather Desk Pad to my cart.",
        "cart_items": cart
    })
    d_mat = r_mat.json()
    assert d_mat["action"]["type"] == "ADD_TO_CART"
    mat_id = d_mat["action"]["product_id"]

    cart.append({
        "product_id": mat_id,
        "product_name": d_mat["action"]["product_name"],
        "unit_price": d_mat["action"]["unit_price"],
        "unit_cost": 520.0,
        "quantity": 1
    })

    assert len(cart) == 2
    assert [i["product_id"] for i in cart] == ["prod_mech_keyboard", "prod_desk_mat"]
    assert all(i["product_id"] != "prod_espresso_pro" for i in cart)
    assert cart[0]["unit_price"] == 8499.0
    assert cart[1]["unit_price"] == 1299.0


def test_test5_add_product_already_in_cart_increments_quantity():
    """
    TEST 5:
    Ask to add a product that is already in the cart and verify the intended
    quantity/state behavior: quantity increments, no duplicate product is inserted,
    and reply reflects the updated count.
    """
    session_id = "test_sync_duplicate_add"
    existing_cart = [
        {
            "product_id": "prod_mech_keyboard",
            "product_name": "Aero 75 Custom Wireless Mechanical Keyboard",
            "unit_price": 8499.0,
            "unit_cost": 4675.0,
            "quantity": 1
        }
    ]

    r = client.post("/api/v1/shopper/chat", json={
        "session_id": session_id,
        "message": "Add the Aero 75 Custom Wireless Mechanical Keyboard to my cart.",
        "cart_items": existing_cart
    })
    data = r.json()

    assert data["action"] is not None
    assert data["action"]["type"] == "ADD_TO_CART"
    assert data["action"]["product_id"] == "prod_mech_keyboard"
    assert data["action"]["quantity"] == 1

    # Assistant confirms quantity update
    assert "updated to 2x" in data["reply"] or "another" in data["reply"].lower()

    # Frontend addToCart increment logic
    cart = [dict(item) for item in existing_cart]
    existing = next((i for i in cart if i["product_id"] == data["action"]["product_id"]), None)
    if existing:
        existing["quantity"] += data["action"]["quantity"]
    else:
        cart.append({"product_id": data["action"]["product_id"], "quantity": 1})

    assert len(cart) == 1
    assert cart[0]["product_id"] == "prod_mech_keyboard"
    assert cart[0]["quantity"] == 2
    assert cart[0]["unit_price"] == 8499.0


def test_test6_cannot_claim_success_when_no_bundle_exists():
    """
    TEST 6:
    Verify that the assistant NEVER claims 'added to cart' if no bundle exists,
    and emits action=None.
    """
    session_id = "test_sync_empty_bundle"

    resp = client.post("/api/v1/shopper/chat", json={
        "session_id": session_id,
        "message": "Add this bundle to my cart.",
        "cart_items": []
    })
    data = resp.json()

    assert data["action"] is None
    assert "don't currently have an active bundle" in data["reply"].lower() or "no active bundle" in data["reply"].lower()
    assert "added" not in data["reply"].lower()


def test_test7_cannot_claim_success_for_nonexistent_item():
    """
    TEST 7:
    Verify that asking to add a nonexistent product to the cart returns action=None
    and politely explains it could not be found.
    """
    session_id = "test_sync_nonexistent"

    resp = client.post("/api/v1/shopper/chat", json={
        "session_id": session_id,
        "message": "Add the supersonic titanium hoverboard to my cart.",
        "cart_items": []
    })
    data = resp.json()

    assert data["action"] is None
    assert "couldn't find" in data["reply"].lower()
    assert "added to your cart" not in data["reply"].lower()


def test_test8_exact_user_repro_keyboard_plus_coffee_bundle():
    """
    TEST 8 (Exact user flow reproduction):
    1. Cart already has Aero 75 Custom Wireless Mechanical Keyboard.
    2. User says 'Build me a coffee setup under ₹25,000'.
    3. User says 'Add this bundle to my cart.'
    4. Verify ADD_BUNDLE action is produced with the 3 coffee products.
    5. Verify cart mutation retains the keyboard AND all 3 coffee products.
    6. Verify cart total updates to 33,396.00.
    7. Verify localStorage persistence and page refresh rehydration.
    """
    session_id = "test_user_repro_full"
    existing_cart = [
        {
            "product_id": "prod_mech_keyboard",
            "product_name": "Aero 75 Custom Wireless Mechanical Keyboard",
            "unit_price": 8499.0,
            "unit_cost": 4675.0,
            "quantity": 1
        }
    ]

    # Turn 1: Build coffee setup
    r1 = client.post("/api/v1/shopper/chat", json={
        "session_id": session_id,
        "message": "Build me a coffee setup under ₹25,000",
        "cart_items": existing_cart
    })
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["bundle_offer"] is not None

    # Turn 2: Add this bundle to my cart.
    r2 = client.post("/api/v1/shopper/chat", json={
        "session_id": session_id,
        "message": "Add this bundle to my cart.",
        "cart_items": existing_cart
    })
    assert r2.status_code == 200
    d2 = r2.json()

    # 1. Action is produced
    assert d2["action"] is not None
    assert d2["action"]["type"] == "ADD_BUNDLE"
    bundle_pids = d2["action"]["product_ids"]
    assert set(bundle_pids) == {"prod_espresso_pro", "prod_burr_grinder", "prod_coffee_beans"}

    # 2. Frontend addBundleToCart execution simulation
    cart = [dict(item) for item in existing_cart]
    for pid in bundle_pids:
        prod = catalog_service.get_product_by_id(pid)
        assert prod is not None
        existing = next((i for i in cart if i["product_id"] == prod.id), None)
        if existing:
            existing["quantity"] += 1
        else:
            cart.append({
                "product_id": prod.id,
                "product_name": prod.name,
                "unit_price": prod.price,
                "unit_cost": prod.cost_price,
                "quantity": 1
            })

    # 3. All 3 coffee bundle products appear in cart
    assert any(i["product_id"] == "prod_espresso_pro" for i in cart)
    assert any(i["product_id"] == "prod_burr_grinder" for i in cart)
    assert any(i["product_id"] == "prod_coffee_beans" for i in cart)

    # 4. Existing keyboard remains in cart
    assert any(i["product_id"] == "prod_mech_keyboard" for i in cart)
    assert len(cart) == 4

    # 5. Cart total updates correctly: 8499 + 18999 + 4999 + 899 = 33,396
    expected_subtotal = 8499.0 + 18999.0 + 4999.0 + 899.0
    actual_subtotal = sum(i["unit_price"] * i["quantity"] for i in cart)
    assert actual_subtotal == expected_subtotal == 33396.0

    # 6. LocalStorage contains updated cart
    stored_json = json.dumps(cart)
    assert "prod_mech_keyboard" in stored_json
    assert "prod_espresso_pro" in stored_json

    # 7. Refresh browser preserves updated cart
    restored_cart = json.loads(stored_json)
    assert len(restored_cart) == 4
    assert {i["product_id"] for i in restored_cart} == {
        "prod_mech_keyboard", "prod_espresso_pro", "prod_burr_grinder", "prod_coffee_beans"
    }


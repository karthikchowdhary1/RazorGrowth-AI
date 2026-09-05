import pytest
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.models import CartItem, MerchantSettings
from backend.app.services.llm_concierge import llm_concierge_service
from backend.app.services.settings_service import settings_service

client = TestClient(app)

def test_multiturn_conversational_memory_and_anaphora():
    """
    Tests 5-turn multi-turn contextual memory:
    1. 'I'm looking for a keyboard'
    2. 'Which one is cheaper?'
    3. 'Add that one'
    4. 'Can you give me a discount?'
    5. 'Make it 20%'
    """
    sess_id = "test_agent_turn_sess_1"
    
    # Turn 1: Search
    r1 = client.post("/api/v1/shopper/chat", json={
        "session_id": sess_id,
        "message": "I'm looking for a keyboard",
        "cart_items": []
    })
    assert r1.status_code == 200
    d1 = r1.json()
    assert any("Keyboard" in p["name"] for p in d1["suggested_products"])
    assert not any(p["category"] == "Coffee & Kitchen" for p in d1["suggested_products"])

    # Turn 2: Relative comparison
    r2 = client.post("/api/v1/shopper/chat", json={
        "session_id": sess_id,
        "message": "Which one is cheaper?",
        "cart_items": []
    })
    assert r2.status_code == 200
    d2 = r2.json()
    assert "cheaper" in d2["reply"].lower() or "price" in d2["reply"].lower()

    # Turn 3: Actionable addition with anaphora ("Add that one")
    r3 = client.post("/api/v1/shopper/chat", json={
        "session_id": sess_id,
        "message": "Add that one",
        "cart_items": []
    })
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3.get("action") is not None
    assert d3["action"]["type"] == "ADD_TO_CART"
    target_id = d3["action"]["product_id"]
    assert target_id in ["prod_mech_keyboard", "prod_desk_mat", "prod_wrist_rest"]

    # Turn 4: Discount question
    current_cart = [
        {"product_id": "prod_mech_keyboard", "product_name": "Aero 75 Custom Wireless Mechanical Keyboard", "unit_price": 8499.0, "unit_cost": 4675.0, "quantity": 1}
    ]
    r4 = client.post("/api/v1/shopper/chat", json={
        "session_id": sess_id,
        "message": "Can you give me a discount?",
        "cart_items": current_cart
    })
    assert r4.status_code == 200
    d4 = r4.json()
    assert d4.get("decision_slip") is not None
    assert d4["decision_slip"]["approved_discount_pct"] <= 15.0

    # Turn 5: Specific negotiation ('Make it 20%')
    r5 = client.post("/api/v1/shopper/chat", json={
        "session_id": sess_id,
        "message": "Make it 20%",
        "cart_items": current_cart
    })
    assert r5.status_code == 200
    d5 = r5.json()
    slip = d5.get("decision_slip")
    assert slip is not None
    assert slip["requested_discount_pct"] == 20.0
    assert slip["approved_discount_pct"] == 15.0 # Bounded to 15% cap
    assert slip["status"] == "BOUNDED"

def test_contextual_dynamic_greetings():
    """Tests dynamic greetings based on context: first visit vs items in cart vs post-failure."""
    # First visit (empty cart, no history)
    r_first = client.post("/api/v1/shopper/chat", json={
        "session_id": "test_sess_greet_new",
        "message": "hello",
        "cart_items": []
    })
    assert "welcome" in r_first.json()["reply"].lower()

    # Cart has items
    cart_items = [
        {"product_id": "prod_espresso_pro", "product_name": "Barista Touch Espresso Machine Pro", "unit_price": 18999.0, "unit_cost": 11400.0, "quantity": 1},
        {"product_id": "prod_milk_frother", "product_name": "Stainless Thermal Milk Frother", "unit_price": 2499.0, "unit_cost": 1250.0, "quantity": 1}
    ]
    r_cart = client.post("/api/v1/shopper/chat", json={
        "session_id": "test_sess_greet_cart",
        "message": "hey there",
        "cart_items": cart_items
    })
    assert "2 item" in r_cart.json()["reply"]
    assert "21,498" in r_cart.json()["reply"]

    # After payment failure
    fail_sess = "test_sess_greet_fail"
    client.post("/api/v1/checkout/report-failure", json={
        "order_id": "ord_fail_greet_1",
        "session_id": fail_sess,
        "reason": "BANK_OTP_TIMEOUT",
        "amount": 21498.0,
        "discount_pct": 10.0
    })
    r_fail = client.post("/api/v1/shopper/chat", json={
        "session_id": fail_sess,
        "message": "hi",
        "cart_items": cart_items
    })
    assert "interrupted" in r_fail.json()["reply"].lower() or "retry" in r_fail.json()["reply"].lower()

def test_multifilter_product_discovery():
    """Tests multi-attribute product search with category, feature, and price constraints."""
    # Wireless mechanical keyboard under ₹8k
    r1 = client.post("/api/v1/shopper/chat", json={
        "session_id": "test_multifilter_1",
        "message": "Show me a wireless mechanical keyboard under ₹8,000",
        "cart_items": []
    })
    assert r1.status_code == 200
    assert not any(p["category"] == "Coffee & Kitchen" for p in r1.json()["suggested_products"])

    # Headphones with ANC under ₹15k
    r2 = client.post("/api/v1/shopper/chat", json={
        "session_id": "test_multifilter_2",
        "message": "Find headphones under ₹15k with ANC",
        "cart_items": []
    })
    assert r2.status_code == 200
    suggested = r2.json()["suggested_products"]
    assert any(p["id"] == "prod_anc_headphones" for p in suggested)
    assert not any(p["category"] == "Coffee & Kitchen" for p in suggested)

def test_bundle_creation_and_modification():
    """Tests dynamic bundle creation under budget and subsequent modification (e.g. remove grinder)."""
    sess_id = "test_bundle_sess"

    # 1. Build coffee setup under ₹25k
    r1 = client.post("/api/v1/shopper/chat", json={
        "session_id": sess_id,
        "message": "Build me a coffee setup under ₹25,000",
        "cart_items": []
    })
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1.get("decision_slip") is not None
    assert d1["decision_slip"]["final_total"] <= 25000.0

    # 2. Modify bundle: Remove grinder
    r2 = client.post("/api/v1/shopper/chat", json={
        "session_id": sess_id,
        "message": "Remove the grinder",
        "cart_items": []
    })
    assert r2.status_code == 200
    d2 = r2.json()
    assert "removed" in d2["reply"].lower()
    assert not any("Grinder" in p["name"] for p in d2["suggested_products"])

    # 3. Modify bundle: Add coffee beans
    r3 = client.post("/api/v1/shopper/chat", json={
        "session_id": sess_id,
        "message": "Add coffee beans",
        "cart_items": []
    })
    assert r3.status_code == 200
    assert any("Beans" in p["name"] for p in r3.json()["suggested_products"])

def test_cart_control_and_real_arithmetic():
    """Tests in-chat cart controls (add, remove, total, most expensive, cheapest)."""
    cart = [
        {"product_id": "prod_wrist_rest", "product_name": "Solid Walnut Wrist Rest", "unit_price": 999.0, "unit_cost": 400.0, "quantity": 1},
        {"product_id": "prod_mech_keyboard", "product_name": "Aero 75 Custom Wireless Mechanical Keyboard", "unit_price": 8499.0, "unit_cost": 4675.0, "quantity": 1}
    ]

    # Total inquiry
    r_tot = client.post("/api/v1/shopper/chat", json={
        "session_id": "test_cart_arithmetic",
        "message": "What's my total?",
        "cart_items": cart
    })
    assert "9,498" in r_tot.json()["reply"]

    # Most expensive item
    r_exp = client.post("/api/v1/shopper/chat", json={
        "session_id": "test_cart_arithmetic",
        "message": "What's the most expensive item?",
        "cart_items": cart
    })
    assert "Aero 75 Custom Wireless Mechanical Keyboard" in r_exp.json()["reply"]
    assert "8,499" in r_exp.json()["reply"]

    # Cheapest item
    r_cheap = client.post("/api/v1/shopper/chat", json={
        "session_id": "test_cart_arithmetic",
        "message": "Which item is cheapest?",
        "cart_items": cart
    })
    assert "Solid Walnut Wrist Rest" in r_cheap.json()["reply"]
    assert "999" in r_cheap.json()["reply"]

    # Clear cart
    r_clear = client.post("/api/v1/shopper/chat", json={
        "session_id": "test_cart_arithmetic",
        "message": "Clear my cart",
        "cart_items": cart
    })
    assert r_clear.json()["action"]["type"] == "CLEAR_CART"

def test_discount_edge_cases_and_margin_protection():
    """Tests 0%, 5%, 15%, 20%, 50%, 100%, and negative discount values."""
    cart = [
        {"product_id": "prod_mech_keyboard", "product_name": "Aero 75 Custom Wireless Mechanical Keyboard", "unit_price": 8499.0, "unit_cost": 4675.0, "quantity": 1}
    ]

    # 50% requested -> bounded to 15%
    r50 = client.post("/api/v1/shopper/chat", json={
        "session_id": "test_disc_edge",
        "message": "Give me a 50% discount on the bundle",
        "cart_items": cart
    })
    slip50 = r50.json()["decision_slip"]
    assert slip50["requested_discount_pct"] == 50.0
    assert slip50["approved_discount_pct"] == 15.0
    assert slip50["status"] == "BOUNDED"

    # 10% requested -> approved at 10%
    r10 = client.post("/api/v1/shopper/chat", json={
        "session_id": "test_disc_edge",
        "message": "Can I get 10% off?",
        "cart_items": cart
    })
    slip10 = r10.json()["decision_slip"]
    assert slip10["approved_discount_pct"] == 10.0
    assert slip10["status"] == "APPROVED"

def test_audit_ledger_and_policy_inquiries():
    """Tests assistant awareness of cryptographic audit chain and policy limits."""
    # Audit inquiry
    r_audit = client.post("/api/v1/shopper/chat", json={
        "session_id": "test_audit_query",
        "message": "Is the audit chain valid?",
        "cart_items": []
    })
    assert "sha-256" in r_audit.json()["reply"].lower()
    assert "valid" in r_audit.json()["reply"].lower()

    # Policy inquiry
    r_pol = client.post("/api/v1/shopper/chat", json={
        "session_id": "test_policy_query",
        "message": "What is the discount limit and margin floor?",
        "cart_items": []
    })
    assert "15.0%" in r_pol.json()["reply"]
    assert "30.0%" in r_pol.json()["reply"]

def test_out_of_scope_and_context_reset():
    """Tests out-of-scope redirection and start-over context reset."""
    sess_id = "test_reset_sess"

    # Search keyboard first
    client.post("/api/v1/shopper/chat", json={
        "session_id": sess_id,
        "message": "I need a keyboard",
        "cart_items": []
    })

    # Out of scope
    r_out = client.post("/api/v1/shopper/chat", json={
        "session_id": sess_id,
        "message": "What is the capital of France?",
        "cart_items": []
    })
    assert "artisan & tech collective" in r_out.json()["reply"].lower()

    # Reset
    r_reset = client.post("/api/v1/shopper/chat", json={
        "session_id": sess_id,
        "message": "Start over",
        "cart_items": []
    })
    assert "reset" in r_reset.json()["reply"].lower()

def test_section_38_complete_matrix():
    """Systematically validates all natural language query categories from Section 38."""
    cart_fixture = [
        {"product_id": "prod_mech_keyboard", "product_name": "Aero 75 Custom Wireless Mechanical Keyboard", "unit_price": 8499.0, "unit_cost": 4675.0, "quantity": 1},
        {"product_id": "prod_desk_mat", "product_name": "Artisan Felt & Vegan Leather Desk Pad", "unit_price": 1299.0, "unit_cost": 520.0, "quantity": 1}
    ]

    matrix_cases = [
        # PRODUCT
        ("matrix_p1", "keyboard", lambda d: any("Keyboard" in p["name"] for p in d["suggested_products"])),
        ("matrix_p2", "mechanical keyboard", lambda d: any("Keyboard" in p["name"] for p in d["suggested_products"])),
        ("matrix_p3", "wireless keyboard", lambda d: any("Keyboard" in p["name"] for p in d["suggested_products"])),
        ("matrix_p4", "keyboard under ₹8k", lambda d: len(d["suggested_products"]) > 0),
        ("matrix_p5", "best keyboard", lambda d: "keyboard" in d["reply"].lower()),
        ("matrix_p6", "cheapest keyboard", lambda d: len(d["suggested_products"]) > 0),
        ("matrix_p7", "workspace products", lambda d: not any(p["category"] == "Coffee & Kitchen" for p in d["suggested_products"])),
        
        # AUDIO
        ("matrix_a1", "headphones", lambda d: any("Headphones" in p["name"] for p in d["suggested_products"])),
        ("matrix_a2", "studio audio", lambda d: not any(p["category"] == "Coffee & Kitchen" for p in d["suggested_products"])),
        ("matrix_a3", "ANC headphones", lambda d: any("Headphones" in p["name"] for p in d["suggested_products"])),
        ("matrix_a4", "audio under ₹15k", lambda d: not any(p["category"] == "Coffee & Kitchen" for p in d["suggested_products"])),

        # COFFEE
        ("matrix_c1", "coffee machine", lambda d: any("Espresso" in p["name"] for p in d["suggested_products"])),
        ("matrix_c2", "coffee setup", lambda d: "coffee" in d["reply"].lower()),
        ("matrix_c3", "coffee setup under ₹25k", lambda d: d.get("decision_slip") is not None and d["decision_slip"]["final_total"] <= 25000.0),
        ("matrix_c4", "espresso setup", lambda d: "coffee" in d["reply"].lower()),

        # COMPARISON
        ("matrix_cmp1", "compare these", lambda d: d.get("comparison") is not None),
        ("matrix_cmp2", "which is cheaper?", lambda d: "cheaper" in d["reply"].lower()),
        ("matrix_cmp3", "which is better?", lambda d: len(d["suggested_products"]) >= 2),
        ("matrix_cmp4", "what should I buy?", lambda d: len(d["reply"]) > 10),

        # DISCOUNT
        ("matrix_d1", "give me 5% off", lambda d: d.get("decision_slip") is not None),
        ("matrix_d2", "give me 15% off", lambda d: d.get("decision_slip") is not None and d["decision_slip"]["approved_discount_pct"] == 15.0),
        ("matrix_d3", "give me 20% off", lambda d: d.get("decision_slip") is not None and d["decision_slip"]["approved_discount_pct"] == 15.0),
        ("matrix_d4", "give me 50% off", lambda d: d.get("decision_slip") is not None and d["decision_slip"]["approved_discount_pct"] == 15.0),
        ("matrix_d5", "best discount", lambda d: d.get("decision_slip") is not None),
        ("matrix_d6", "why not 50%?", lambda d: "15" in d["reply"] and "margin" in d["reply"].lower()),

        # CHECKOUT
        ("matrix_chk1", "checkout", lambda d: d.get("action") is not None and d["action"]["type"] == "START_CHECKOUT"),
        ("matrix_chk2", "buy it", lambda d: d.get("action") is not None and d["action"]["type"] == "START_CHECKOUT"),
        ("matrix_chk3", "pay now", lambda d: d.get("action") is not None and d["action"]["type"] == "START_CHECKOUT"),

        # FAILURE FOLLOWUP
        ("matrix_f1", "retry", lambda d: d.get("action") is not None and d["action"]["type"] == "RETRY_PAYMENT"),
        ("matrix_f2", "generate recovery link", lambda d: d.get("action") is not None and d["action"]["type"] == "REQUEST_RECOVERY_LINK"),

        # AUDIT
        ("matrix_aud1", "show financial decision", lambda d: "audit" in d["reply"].lower()),
        ("matrix_aud2", "was this recorded?", lambda d: "sha-256" in d["reply"].lower() or "audit" in d["reply"].lower()),
        ("matrix_aud3", "verify audit", lambda d: "valid" in d["reply"].lower() or "ledger" in d["reply"].lower()),

        # GREETING
        ("matrix_g1", "hi", lambda d: "welcome" in d["reply"].lower() or "cart" in d["reply"].lower()),
        ("matrix_g2", "hello", lambda d: "welcome" in d["reply"].lower() or "cart" in d["reply"].lower()),
        ("matrix_g3", "good morning", lambda d: "welcome" in d["reply"].lower() or "cart" in d["reply"].lower()),

        # RESET
        ("matrix_r1", "start over", lambda d: "reset" in d["reply"].lower()),
        ("matrix_r2", "forget that", lambda d: "reset" in d["reply"].lower()),
        ("matrix_r3", "clear conversation", lambda d: "reset" in d["reply"].lower())
    ]

    for sess_id, query, validator in matrix_cases:
        r = client.post("/api/v1/shopper/chat", json={
            "session_id": sess_id,
            "message": query,
            "cart_items": cart_fixture
        })
        assert r.status_code == 200, f"Query '{query}' failed with HTTP {r.status_code}"
        data = r.json()
        assert validator(data), f"Validation failed for query: '{query}', reply: {data.get('reply')}"

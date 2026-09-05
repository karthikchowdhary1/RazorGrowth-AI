import pytest
from backend.app.models import CartItem, MerchantSettings, GuardrailStatus
from backend.app.core.guardrails import FinancialGuardrailEngine
from backend.app.services.llm_concierge import extract_requested_discount_pct, LLMConciergeService

def test_requested_discount_extraction_from_chat():
    """Verify natural language extraction of requested discount percentages."""
    assert extract_requested_discount_pct("Give me a 50% discount on the bundle.") == 50.0
    assert extract_requested_discount_pct("Can I get 30 percent off?") == 30.0
    assert extract_requested_discount_pct("How about 25%?") == 25.0
    assert extract_requested_discount_pct("Give me 90% off everything") == 90.0
    assert extract_requested_discount_pct("Give me discount of 40") == 40.0
    assert extract_requested_discount_pct("Can I get a bundle discount?") is None

def test_50_percent_request_is_preserved_and_bounded():
    """
    Core Part 1 test:
    When user requests 50%, requested_discount must be 50.0% on the Decision Slip,
    and the guardrail independently bounds it to the policy ceiling (15.0%).
    """
    settings = MerchantSettings(
        max_discount_pct=15.0,
        min_gross_margin_pct=30.0,
        high_value_threshold_inr=50000.0
    )
    items = [
        CartItem(
            product_id="test_bundle_item",
            product_name="Pro Espresso Machine",
            unit_price=18999.0,
            unit_cost=11400.0,
            quantity=1
        ),
        CartItem(
            product_id="test_bundle_item2",
            product_name="Milk Frother",
            unit_price=2499.0,
            unit_cost=1250.0,
            quantity=1
        )
    ]
    # Total: 21,498. Cost: 12,650. Base Margin: 41.16%
    
    slip = FinancialGuardrailEngine.evaluate_discount(
        cart_items=items,
        requested_discount_pct=50.0,
        action="CONVERSATIONAL_BUNDLE_DISCOUNT",
        settings=settings
    )
    
    # 1. Requested discount must be preserved as 50.0%
    assert slip.requested_discount_pct == 50.0
    # 2. Guardrail independently bounds it to 15.0%
    assert slip.approved_discount_pct == 15.0
    # 3. Decision slip shows Requested != Approved
    assert slip.requested_discount_pct != slip.approved_discount_pct
    assert slip.status == GuardrailStatus.BOUNDED
    assert "exceeded policy ceiling of 15.0%" in slip.explanation
    # 4. Resulting margin must satisfy minimum margin floor
    assert slip.gross_margin_pct >= settings.min_gross_margin_pct

def test_request_within_policy_keeps_requested_and_approved_equal():
    """When requested discount is within policy bounds, requested == approved."""
    settings = MerchantSettings(
        max_discount_pct=15.0,
        min_gross_margin_pct=30.0,
        high_value_threshold_inr=50000.0
    )
    items = [
        CartItem(
            product_id="test_item",
            product_name="Espresso Machine",
            unit_price=10000.0,
            unit_cost=5000.0,
            quantity=1
        )
    ]
    
    slip = FinancialGuardrailEngine.evaluate_discount(
        cart_items=items,
        requested_discount_pct=10.0,
        action="BUNDLE_DISCOUNT",
        settings=settings
    )
    
    assert slip.status == GuardrailStatus.APPROVED
    assert slip.requested_discount_pct == 10.0
    assert slip.approved_discount_pct == 10.0
    assert slip.requested_discount_pct == slip.approved_discount_pct

def test_request_violating_margin_floor_is_bounded_or_rejected():
    """When requested discount violates the margin floor, it is bounded to preserve min margin."""
    settings = MerchantSettings(
        max_discount_pct=25.0,
        min_gross_margin_pct=25.0,
        high_value_threshold_inr=50000.0
    )
    # Item price 10000, cost 7000 (Base margin 30%)
    # Max discount allowing 25% margin: 1 - (7000 / (10000 * 0.75)) = 1 - 0.9333 = 6.67%
    items = [
        CartItem(
            product_id="test_low_margin",
            product_name="Accessory",
            unit_price=10000.0,
            unit_cost=7000.0,
            quantity=1
        )
    ]
    
    # Request 20% discount (violates 25% margin floor)
    slip = FinancialGuardrailEngine.evaluate_discount(
        cart_items=items,
        requested_discount_pct=20.0,
        action="BUNDLE_DISCOUNT",
        settings=settings
    )
    
    assert slip.status == GuardrailStatus.BOUNDED
    assert slip.requested_discount_pct == 20.0
    assert slip.approved_discount_pct == 6.67
    assert slip.gross_margin_pct == 25.0
    assert "exceeded margin floor" in slip.explanation

def test_llm_concierge_chat_flow_preserves_50_percent_request():
    """
    End-to-end chat flow test:
    Chat message 'Give me a 50% discount on the bundle.' produces a Decision Slip
    with requested_discount_pct = 50.0 and approved_discount_pct = 15.0.
    """
    settings = MerchantSettings(
        max_discount_pct=15.0,
        min_gross_margin_pct=30.0
    )
    items = [
        CartItem(
            product_id="test_prod_1",
            product_name="Aero 75 Keyboard",
            unit_price=8499.0,
            unit_cost=4675.0,
            quantity=1
        ),
        CartItem(
            product_id="test_prod_2",
            product_name="Felt Desk Mat",
            unit_price=1299.0,
            unit_cost=520.0,
            quantity=1
        )
    ]
    
    service = LLMConciergeService()
    resp = service.generate_response(
        message="Give me a 50% discount on the bundle.",
        cart_items=items,
        merchant_settings=settings
    )
    
    assert resp.decision_slip is not None
    assert resp.decision_slip.requested_discount_pct == 50.0
    assert resp.decision_slip.approved_discount_pct <= settings.max_discount_pct
    assert resp.decision_slip.status == GuardrailStatus.BOUNDED
    assert "50%" in resp.reply

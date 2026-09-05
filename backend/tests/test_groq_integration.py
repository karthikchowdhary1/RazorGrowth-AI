import pytest
from unittest.mock import MagicMock, patch
from backend.app.config import settings
from backend.app.models import CartItem, DecisionSlip, GuardrailStatus
from backend.app.services.llm_concierge import LLMConciergeService
from backend.app.services.settings_service import settings_service

@pytest.fixture
def merchant_settings():
    return settings_service.get_settings()

@pytest.fixture
def sample_cart():
    return [
        CartItem(
            product_id="prod_mech_keyboard",
            product_name="Aero 75 Custom Wireless Mechanical Keyboard",
            unit_price=8499.0,
            unit_cost=4675.0,
            quantity=1
        )
    ]

def test_groq_default_model():
    """Validates that Groq model defaults to openai/gpt-oss-120b as specified."""
    assert settings.GROQ_MODEL == "openai/gpt-oss-120b"

def test_groq_missing_api_key_fallback(merchant_settings, sample_cart):
    """When GROQ_API_KEY is empty or missing, it must fall back to deterministic response."""
    service = LLMConciergeService()
    service.groq_api_key = ""
    service._groq_client = None

    resp = service.generate_response(
        message="I'm looking for a keyboard",
        cart_items=[],
        merchant_settings=merchant_settings,
        session_id="test_sess_no_key"
    )

    assert resp is not None
    assert any("Keyboard" in p.name for p in resp.suggested_products)
    assert len(resp.reply) > 0

def test_groq_api_exception_fallback(merchant_settings, sample_cart):
    """When Groq API raises an exception or connection error, fall back gracefully."""
    service = LLMConciergeService()
    mock_client = MagicMock()
    mock_client.chat.completions.create.side_effect = Exception("Groq 503 Service Unavailable")
    service._groq_client = mock_client

    resp = service.generate_response(
        message="Can you give me a discount?",
        cart_items=sample_cart,
        merchant_settings=merchant_settings,
        session_id="test_sess_err"
    )

    assert resp is not None
    assert resp.decision_slip is not None
    assert resp.decision_slip.approved_discount_pct <= 15.0
    assert "discount" in resp.reply.lower() or "15%" in resp.reply or "approved" in resp.reply.lower()

def test_groq_empty_response_fallback(merchant_settings, sample_cart):
    """When Groq returns an empty or whitespace response, fall back to deterministic reply."""
    service = LLMConciergeService()
    mock_client = MagicMock()
    mock_choice = MagicMock()
    mock_choice.message.content = "   "
    mock_resp = MagicMock()
    mock_resp.choices = [mock_choice]
    mock_client.chat.completions.create.return_value = mock_resp
    service._groq_client = mock_client

    resp = service.generate_response(
        message="Which one is cheaper?",
        cart_items=[],
        merchant_settings=merchant_settings,
        session_id="test_sess_empty"
    )

    assert resp is not None
    assert len(resp.reply.strip()) > 0
    assert "cheaper" in resp.reply.lower() or "price" in resp.reply.lower() or "options" in resp.reply.lower()

def test_groq_enhancement_preserves_guardrails_and_actions(merchant_settings, sample_cart):
    """Validates that Groq enhancement preserves deterministic products, actions, and decision slip."""
    service = LLMConciergeService()
    mock_client = MagicMock()
    mock_choice = MagicMock()
    mock_choice.message.content = "We have applied your 15% discount on the Aero 75 Keyboard, bringing your total to ₹7,224.15."
    mock_resp = MagicMock()
    mock_resp.choices = [mock_choice]
    mock_client.chat.completions.create.return_value = mock_resp
    service._groq_client = mock_client

    resp = service.generate_response(
        message="Give me 50% discount",
        cart_items=sample_cart,
        merchant_settings=merchant_settings,
        session_id="test_sess_groq_guardrail"
    )

    # Groq polished reply
    assert "Aero 75 Keyboard" in resp.reply
    assert "7,224.15" in resp.reply
    # Deterministic slip is preserved and strictly bounded
    assert resp.decision_slip is not None
    assert resp.decision_slip.requested_discount_pct == 50.0
    assert resp.decision_slip.approved_discount_pct == 15.0
    assert resp.decision_slip.status == GuardrailStatus.BOUNDED
    assert resp.decision_slip.final_total == 7224.15

def test_groq_skips_slash_commands(merchant_settings):
    """Slash commands like /help must execute deterministically without invoking Groq."""
    service = LLMConciergeService()
    mock_client = MagicMock()
    service._groq_client = mock_client

    resp = service.generate_response(
        message="/help",
        cart_items=[],
        merchant_settings=merchant_settings,
        session_id="test_sess_slash"
    )

    # Mock should not have been called
    mock_client.chat.completions.create.assert_not_called()
    assert "Search & Discover" in resp.reply

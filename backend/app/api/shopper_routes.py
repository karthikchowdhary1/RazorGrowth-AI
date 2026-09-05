from fastapi import APIRouter, HTTPException, Query
from typing import List, Optional
from ..models import (
    Product,
    CartItem,
    ChatRequest,
    ChatResponse,
    DecisionSlip,
    MerchantSettings
)
from ..services.catalog_service import catalog_service
from ..services.llm_concierge import llm_concierge_service
from ..services.settings_service import settings_service
from ..core.guardrails import FinancialGuardrailEngine
from ..core.audit_ledger import audit_ledger
from ..config import settings

router = APIRouter(prefix="/shopper", tags=["Shopper Experience"])

@router.get("/catalog", response_model=List[Product])
def get_catalog(query: Optional[str] = Query(None, description="Search query")):
    """Returns the merchant's product catalog with optional semantic search filtering."""
    if query:
        return catalog_service.search_products(query)
    return catalog_service.get_all_products()

@router.get("/product/{product_id}", response_model=Product)
def get_product(product_id: str):
    """Returns details for a single product."""
    product = catalog_service.get_product_by_id(product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product

@router.post("/chat", response_model=ChatResponse)
def chat_with_concierge(req: ChatRequest):
    """
    Primary Conversational Shopping endpoint.
    Processes user inquiries, provides domain expertise, and generates margin-aware bundle suggestions.
    """
    current_settings = settings_service.get_settings()
    response = llm_concierge_service.generate_response(
        message=req.message,
        cart_items=req.cart_items,
        merchant_settings=current_settings,
        session_id=req.session_id,
        chat_history=req.chat_history
    )

    # If an explainable decision slip was created during chat, record to audit ledger
    if response.decision_slip:
        audit_ledger.append_entry(
            event_type="GUARDRAIL_EVALUATION",
            actor="AI_CONCIERGE",
            payload={
                "session_id": req.session_id,
                "user_message": req.message,
                "decision_slip": response.decision_slip.model_dump()
            }
        )

    return response

@router.post("/evaluate-cart", response_model=DecisionSlip)
def evaluate_cart_discounts(
    cart_items: List[CartItem],
    requested_discount_pct: float = Query(0.0, description="Requested or proposed discount percentage")
):
    """
    Deterministically evaluates bundle discounts and margin floors on current cart.
    Generates a structured Financial Decision Slip.
    """
    current_settings = settings_service.get_settings()
    slip = FinancialGuardrailEngine.evaluate_discount(
        cart_items=cart_items,
        requested_discount_pct=requested_discount_pct,
        action="CART_BUNDLE_EVALUATION",
        settings=current_settings
    )

    audit_ledger.append_entry(
        event_type="GUARDRAIL_EVALUATION",
        actor="GUARDRAIL",
        payload={"decision_slip": slip.model_dump()}
    )

    return slip

@router.post("/upsells", response_model=List[Product])
def get_cart_upsells(cart_items: List[CartItem]):
    """Returns high-affinity complementary products for the active cart."""
    return catalog_service.get_complementary_upsells(cart_items)

from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from datetime import datetime
from enum import Enum

# --- Enums ---

class GuardrailStatus(str, Enum):
    APPROVED = "APPROVED"
    BOUNDED = "BOUNDED"
    CLAMPED = "BOUNDED"
    REJECTED = "REJECTED"
    PENDING_MERCHANT_APPROVAL = "PENDING_MERCHANT_APPROVAL"

class ApprovalStatus(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"

class PaymentStatus(str, Enum):
    CREATED = "CREATED"
    PENDING = "PENDING"
    CAPTURED = "CAPTURED"
    FAILED = "FAILED"
    RECOVERED = "RECOVERED"
    REFUNDED = "REFUNDED"

class AuditEventType(str, Enum):
    SYSTEM_INIT = "SYSTEM_INIT"
    GUARDRAIL_EVALUATION = "GUARDRAIL_EVALUATION"
    PROMPT_INJECTION_BLOCKED = "PROMPT_INJECTION_BLOCKED"
    APPROVAL_REQUESTED = "APPROVAL_REQUESTED"
    APPROVAL_RESOLVED = "APPROVAL_RESOLVED"
    ORDER_CREATED = "ORDER_CREATED"
    PAYMENT_CAPTURED = "PAYMENT_CAPTURED"
    PAYMENT_FAILED = "PAYMENT_FAILED"
    RECOVERY_PROMPTED = "RECOVERY_PROMPTED"
    RECOVERY_LINK_ISSUED = "RECOVERY_LINK_ISSUED"
    POLICY_UPDATED = "POLICY_UPDATED"

# --- Catalog & Products ---

class Product(BaseModel):
    id: str
    name: str
    category: str
    price: float                # Base selling price in INR
    cost_price: float           # Wholesale merchant cost in INR
    margin_pct: float           # Baseline margin percentage: ((price - cost) / price) * 100
    stock: int
    description: str
    image_url: str
    tags: List[str] = []
    complementary_ids: List[str] = []
    bundle_discount_eligible: bool = True

# --- Cart & Recommendations ---

class CartItem(BaseModel):
    product_id: str
    product_name: str
    unit_price: float
    unit_cost: float
    quantity: int = 1
    image_url: Optional[str] = None

class Cart(BaseModel):
    session_id: str
    items: List[CartItem] = []
    subtotal: float = 0.0
    discount_amount: float = 0.0
    discount_pct: float = 0.0
    total: float = 0.0
    total_cost: float = 0.0
    gross_margin_pct: float = 0.0
    applied_policy_id: Optional[str] = None
    is_ai_upsold: bool = False

# --- Explainability & Decision Slips ("The Bar") ---

class DecisionSlip(BaseModel):
    decision_id: str
    timestamp: str
    action: str                                     # e.g., "DYNAMIC_BUNDLE_DISCOUNT", "MANUAL_PROMO_CODE", "PAYMENT_RECOVERY_INCENTIVE"
    cart_items: List[str]
    original_total: float
    cost_total: float
    requested_discount_pct: float
    approved_discount_pct: float
    discount_amount: float
    final_total: float
    gross_margin_pct: float
    target_min_margin_pct: float
    max_discount_cap_pct: float
    policy_matched: str
    status: GuardrailStatus
    explanation: str

# --- Cryptographic Hash-Chained Audit Ledger ---

class AuditEntry(BaseModel):
    entry_id: str
    index: int
    timestamp: str
    event_type: str
    actor: str                                      # e.g., "SHOPPER", "AI_CONCIERGE", "GUARDRAIL", "MERCHANT", "RAZORPAY_GATEWAY"
    payload: Dict[str, Any]
    prev_hash: str                                  # SHA-256 hash of prior block
    hash: str                                       # SHA-256 of current block (chained)

# --- Merchant Approval Gating ---

class ApprovalRequest(BaseModel):
    request_id: str
    session_id: str
    created_at: str
    cart_items: List[CartItem]
    original_total: float
    requested_discount_pct: float
    proposed_final_total: float
    decision_slip: DecisionSlip
    status: ApprovalStatus = ApprovalStatus.PENDING
    resolution_notes: Optional[str] = None
    resolved_at: Optional[str] = None

# --- Merchant Policy Settings & Dynamic Metrics ---

class MerchantSettings(BaseModel):
    max_discount_pct: float = 15.0
    min_gross_margin_pct: float = 30.0
    high_value_threshold_inr: float = 25000.0
    auto_recovery_enabled: bool = True
    recovery_discount_pct: float = 5.0
    store_name: str = "Artisan & Tech Collective"
    currency: str = "INR"

class MerchantMetrics(BaseModel):
    total_revenue: float
    total_orders_count: int
    standard_orders_count: int
    ai_upsold_orders_count: int
    standard_aov: float
    ai_upsold_aov: float
    aov_lift_pct: float
    ai_attributed_revenue: float
    payment_failures_count: int
    recovered_payments_count: int
    recovery_rate_pct: float
    average_gross_margin_pct: float
    calculated_at: str

# --- Razorpay & Checkout DTOs ---

class CreateOrderRequest(BaseModel):
    session_id: str
    idempotency_key: str
    items: List[CartItem]
    discount_pct: float = 0.0
    is_ai_upsold: bool = False
    notes: Optional[Dict[str, str]] = None

class CreateOrderResponse(BaseModel):
    success: bool
    order_id: str
    amount: float                       # In INR
    amount_paise: int                  # In Paise for Razorpay.js
    currency: str = "INR"
    razorpay_key_id: str
    receipt: str
    idempotency_key: str
    decision_slip: Optional[DecisionSlip] = None
    requires_approval: bool = False
    approval_request_id: Optional[str] = None

class VerifyPaymentRequest(BaseModel):
    order_id: str
    payment_id: str
    signature: str
    session_id: str

class VerifyPaymentResponse(BaseModel):
    success: bool
    status: str
    order_id: str
    payment_id: str
    amount: float
    message: str

class PermissionedRecoveryRequest(BaseModel):
    session_id: str
    order_id: str
    cart_items: List[CartItem]
    failed_reason: str
    shopper_email: Optional[str] = "shopper@example.com"
    shopper_phone: Optional[str] = "+919876543210"

class PermissionedRecoveryResponse(BaseModel):
    success: bool
    payment_link_id: str
    short_url: str
    discount_pct_applied: float
    final_amount: float
    expires_at: str
    decision_slip: DecisionSlip
    message: str

# --- Chat & Concierge DTOs ---

class ChatMessage(BaseModel):
    role: str                          # "user" | "assistant" | "system"
    content: str
    timestamp: Optional[str] = None
    suggested_products: Optional[List[Product]] = None
    bundle_offer: Optional[Dict[str, Any]] = None
    recovery_prompt: Optional[Dict[str, Any]] = None

class ChatRequest(BaseModel):
    session_id: str = "default_session"
    message: str
    cart_items: List[CartItem] = []
    chat_history: List[ChatMessage] = []

class ChatResponse(BaseModel):
    reply: str
    suggested_products: List[Product] = []
    bundle_offer: Optional[Dict[str, Any]] = None
    decision_slip: Optional[DecisionSlip] = None
    recovery_prompt: Optional[Dict[str, Any]] = None
    quick_actions: List[str] = []
    action: Optional[Dict[str, Any]] = None
    comparison: Optional[Dict[str, Any]] = None
    active_bundle: Optional[Dict[str, Any]] = None

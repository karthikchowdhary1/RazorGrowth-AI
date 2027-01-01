import uuid
import json
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, Request, Header
from typing import Dict, Any, Optional

from ..models import (
    CreateOrderRequest,
    CreateOrderResponse,
    VerifyPaymentRequest,
    VerifyPaymentResponse,
    PermissionedRecoveryRequest,
    PermissionedRecoveryResponse,
    ApprovalRequest,
    ApprovalStatus,
    GuardrailStatus
)
from ..services.razorpay_service import razorpay_service
from ..services.metrics_service import metrics_service
from ..core.guardrails import FinancialGuardrailEngine
from ..core.audit_ledger import audit_ledger
from ..core.idempotency import IdempotencyStore
from ..services.settings_service import settings_service
from ..services.llm_concierge import llm_concierge_service

router = APIRouter(prefix="/checkout", tags=["Razorpay Checkout & Payments"])

# In-memory approval queue (persisted in audit ledger)
PENDING_APPROVALS: Dict[str, ApprovalRequest] = {}
ORDER_METADATA_STORE: Dict[str, Dict[str, Any]] = {}

@router.post("/create-order", response_model=CreateOrderResponse)
def create_checkout_order(req: CreateOrderRequest):
    """
    Creates a Razorpay test order protected by deterministic financial guardrails and idempotency keys.
    """
    # 1. Idempotency Check: if order already generated for this exact key, return stored response
    existing_record = IdempotencyStore.get_record(req.idempotency_key)
    if existing_record and existing_record.get("data", {}).get("success"):
        return CreateOrderResponse.model_validate(existing_record["data"])

    lock = IdempotencyStore.get_lock(req.idempotency_key)
    with lock:
        # Re-check after acquiring lock
        existing_record = IdempotencyStore.get_record(req.idempotency_key)
        if existing_record and existing_record.get("data", {}).get("success"):
            return CreateOrderResponse.model_validate(existing_record["data"])

        # 2. Evaluate Guardrails & Pricing
        current_settings = settings_service.get_settings()
        decision_slip = FinancialGuardrailEngine.evaluate_discount(
            cart_items=req.items,
            requested_discount_pct=req.discount_pct,
            action="CHECKOUT_ORDER_CREATION",
            settings=current_settings
        )

        # 3. Check if Merchant Human Gating is required (High value / anomalous request)
        if decision_slip.status == GuardrailStatus.PENDING_MERCHANT_APPROVAL:
            request_id = f"appr_{uuid.uuid4().hex[:10]}"
            approval_req = ApprovalRequest(
                request_id=request_id,
                session_id=req.session_id,
                created_at=datetime.now(timezone.utc).isoformat(),
                cart_items=req.items,
                original_total=decision_slip.original_total,
                requested_discount_pct=req.discount_pct,
                proposed_final_total=decision_slip.final_total,
                decision_slip=decision_slip,
                status=ApprovalStatus.PENDING
            )
            PENDING_APPROVALS[request_id] = approval_req

            audit_ledger.append_entry(
                event_type="APPROVAL_REQUESTED",
                actor="GUARDRAIL",
                payload={
                    "request_id": request_id,
                    "session_id": req.session_id,
                    "decision_slip": decision_slip.model_dump()
                }
            )

            return CreateOrderResponse(
                success=False,
                order_id="",
                amount=decision_slip.final_total,
                amount_paise=int(round(decision_slip.final_total * 100)),
                currency="INR",
                razorpay_key_id=razorpay_service.key_id,
                receipt=f"rcpt_{req.session_id[:8]}",
                idempotency_key=req.idempotency_key,
                decision_slip=decision_slip,
                requires_approval=True,
                approval_request_id=request_id
            )

        # 4. Create Razorpay Test Order
        receipt_id = f"rcpt_{uuid.uuid4().hex[:8]}"
        rzp_order = razorpay_service.create_order(
            amount_inr=decision_slip.final_total,
            receipt=receipt_id,
            notes={
                "session_id": req.session_id,
                "is_ai_upsold": str(req.is_ai_upsold),
                "decision_id": decision_slip.decision_id
            }
        )

        response_data = CreateOrderResponse(
            success=True,
            order_id=rzp_order["id"],
            amount=decision_slip.final_total,
            amount_paise=rzp_order["amount_paise"],
            currency=rzp_order["currency"],
            razorpay_key_id=razorpay_service.key_id,
            receipt=receipt_id,
            idempotency_key=req.idempotency_key,
            decision_slip=decision_slip,
            requires_approval=False
        )

        # 5. Log to Hash-Chained Audit Ledger
        audit_ledger.append_entry(
            event_type="ORDER_CREATED",
            actor="RAZORPAY_GATEWAY",
            payload={
                "order_id": rzp_order["id"],
                "amount": decision_slip.final_total,
                "idempotency_key": req.idempotency_key,
                "is_ai_upsold": req.is_ai_upsold,
                "decision_slip": decision_slip.model_dump()
            }
        )

        # Store order metadata for verification & metrics alignment
        ORDER_METADATA_STORE[rzp_order["id"]] = {
            "amount": decision_slip.final_total,
            "cost": sum(item.unit_cost * item.quantity for item in req.items),
            "is_ai_upsold": req.is_ai_upsold,
            "discount_pct": decision_slip.approved_discount_pct,
            "session_id": req.session_id
        }

        # Save in idempotency store
        IdempotencyStore.save_record(req.idempotency_key, response_data.model_dump())

        return response_data

@router.post("/verify-payment", response_model=VerifyPaymentResponse)
def verify_payment(req: VerifyPaymentRequest):
    """
    Verifies Razorpay payment signature (HMAC-SHA256), updates metrics, and writes to audit ledger.
    """
    is_valid = razorpay_service.verify_payment_signature(
        order_id=req.order_id,
        payment_id=req.payment_id,
        signature=req.signature
    )

    if not is_valid:
        audit_ledger.append_entry(
            event_type="PAYMENT_VERIFICATION_FAILED",
            actor="RAZORPAY_GATEWAY",
            payload={
                "order_id": req.order_id,
                "payment_id": req.payment_id,
                "reason": "HMAC_SIGNATURE_MISMATCH"
            }
        )
        raise HTTPException(status_code=400, detail="Invalid Razorpay payment signature.")

    # Retrieve real captured order metadata
    meta = ORDER_METADATA_STORE.get(req.order_id, {})
    captured_amount = meta.get("amount", 18999.0)
    captured_cost = meta.get("cost", 11400.0)
    is_upsold = meta.get("is_ai_upsold", True)
    discount_pct = meta.get("discount_pct", 10.0)

    # Record captured order in metrics service
    metrics_service.record_order(
        order_id=req.order_id,
        amount=captured_amount,
        cost=captured_cost,
        is_ai_upsold=is_upsold,
        discount_pct=discount_pct,
        status="CAPTURED"
    )

    # Log successful payment to immutable audit ledger
    audit_ledger.append_entry(
        event_type="PAYMENT_CAPTURED",
        actor="RAZORPAY_GATEWAY",
        payload={
            "order_id": req.order_id,
            "payment_id": req.payment_id,
            "session_id": req.session_id,
            "amount": captured_amount,
            "status": "CAPTURED",
            "verified_at": datetime.now(timezone.utc).isoformat()
        }
    )

    # Record success in assistant session state
    llm_concierge_service.record_payment_success_state(req.session_id)

    return VerifyPaymentResponse(
        success=True,
        status="CAPTURED",
        order_id=req.order_id,
        payment_id=req.payment_id,
        amount=captured_amount,
        message="Payment successfully verified and captured in Razorpay test mode."
    )

@router.post("/report-failure")
def report_checkout_failure(payload: Dict[str, Any]):
    """
    Handles payment failure/drop events. Logs to audit ledger and prepares permissioned recovery prompt.
    """
    order_id = payload.get("order_id", "unknown_order")
    reason = payload.get("reason", "Test Mode Payment Failure")
    session_id = payload.get("session_id", "default_session")
    amount = float(payload.get("amount", 0.0))
    discount_pct = float(payload.get("discount_pct", 0.0))

    # The demo button skips order creation. Keep its quote local to the demo.
    if order_id.startswith("ord_sim_fail_"):
        ORDER_METADATA_STORE[order_id] = {
            "session_id": session_id, "discount_pct": discount_pct, "amount": amount
        }

    # Record failure in metrics and concierge session memory
    metrics_service.record_payment_failure(order_id=order_id, reason=reason)
    llm_concierge_service.record_payment_failure_state(session_id, reason)

    audit_ledger.append_entry(
        event_type="PAYMENT_FAILED",
        actor="SHOPPER",
        payload={
            "order_id": order_id,
            "session_id": session_id,
            "reason": reason,
            "amount": amount,
            "discount_pct": discount_pct,
            "action": "Retry Available",
            "recovery_state": "PENDING_PERMISSION"
        }
    )

    return {
        "status": "RECORDED",
        "order_id": order_id,
        "recovery_available": True,
        "message": "Payment failed or was cancelled. Permissioned recovery flow ready."
    }

@router.post("/request-recovery-link", response_model=PermissionedRecoveryResponse)
def generate_permissioned_recovery_link(req: PermissionedRecoveryRequest):
    """
    Permissioned Recovery Flow:
    After shopper/merchant confirmation, generates an asynchronous Razorpay Payment Link
    with duplicate payment protection and an audited courtesy recovery discount.
    """
    # 1. Duplicate-Payment Protection: Verify order has not already been captured
    simulated = req.order_id.startswith(("ord_sim_fail_", "order_test_"))
    if not simulated and razorpay_service.is_order_already_paid(req.order_id):
        raise HTTPException(
            status_code=400,
            detail="Order is already paid and captured. Duplicate payment link generation blocked."
        )

    # 2. Evaluate Bounded Recovery Discount (e.g. 5% courtesy incentive)
    current_settings = settings_service.get_settings()
    # A recovery offer should not replace a better discount with a smaller one.
    # Re-evaluate the larger of the two under the merchant's current rules.
    order = ORDER_METADATA_STORE.get(req.order_id, {})
    prior_discount = order.get("discount_pct", 0) if order.get("session_id") == req.session_id else 0
    recovery_discount = max(current_settings.recovery_discount_pct, prior_discount)
    decision_slip = FinancialGuardrailEngine.evaluate_discount(
        cart_items=req.cart_items,
        requested_discount_pct=recovery_discount,
        action="PERMISSIONED_PAYMENT_RECOVERY",
        settings=current_settings,
        policy_id="POLICY_RECOVERY_RETENTION_V1"
    )

    if decision_slip.status == GuardrailStatus.PENDING_MERCHANT_APPROVAL:
        raise HTTPException(status_code=409, detail="Merchant approval required. Return to the cart to request approval.")

    # 3. Create Razorpay Payment Link
    link_resp = razorpay_service.create_payment_link(
        amount_inr=decision_slip.final_total,
        customer_name="Shopper",
        email=req.shopper_email or "shopper@example.com",
        phone=req.shopper_phone or "+919876543210",
        description=f"Recovery Checkout for {len(req.cart_items)} item(s) (Includes {decision_slip.approved_discount_pct:.1f}% Courtesy Discount)",
        reference_id=f"rec_{req.order_id[:12]}",
        simulate_only=simulated,
        notes={"original_order_id": req.order_id, "decision_id": decision_slip.decision_id}
    )

    # 4. Track link issuance separately from captured orders.
    metrics_service.record_recovery_success(order_id=req.order_id, amount=decision_slip.final_total)

    # 5. Append to Cryptographic Audit Ledger
    audit_ledger.append_entry(
        event_type="RECOVERY_LINK_ISSUED",
        actor="AI_CONCIERGE",
        payload={
            "original_order_id": req.order_id,
            "payment_link_id": link_resp["id"],
            "short_url": link_resp["short_url"],
            "final_amount": decision_slip.final_total,
            "decision_slip": decision_slip.model_dump(),
            "expires_at": link_resp.get("expire_by")
        }
    )

    return PermissionedRecoveryResponse(
        success=True,
        payment_link_id=link_resp["id"],
        short_url=link_resp["short_url"],
        discount_pct_applied=decision_slip.approved_discount_pct,
        final_amount=decision_slip.final_total,
        expires_at=str(link_resp.get("expire_by")),
        decision_slip=decision_slip,
        message=("Simulated recovery preview" if link_resp["id"].startswith("plink_test_")
                 else "Razorpay test payment link created")
    )

@router.post("/webhook")
async def razorpay_webhook(request: Request, x_razorpay_signature: Optional[str] = Header(None)):
    """
    Razorpay Webhook listener for real-time capture and failure reconciliation.
    """
    body = await request.body()
    
    # If signature provided, verify authenticity
    if x_razorpay_signature:
        is_valid = razorpay_service.verify_webhook_signature(body, x_razorpay_signature)
        if not is_valid:
            raise HTTPException(status_code=400, detail="Invalid webhook signature")

    try:
        event_data = json.loads(body.decode("utf-8"))
        event_type = event_data.get("event")
        
        audit_ledger.append_entry(
            event_type="RAZORPAY_WEBHOOK_RECEIVED",
            actor="RAZORPAY_GATEWAY",
            payload={"event": event_type, "data": event_data}
        )
        return {"status": "ok"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

from fastapi import APIRouter, HTTPException, Query, Body
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone

from ..models import (
    MerchantMetrics,
    MerchantSettings,
    ApprovalRequest,
    ApprovalStatus,
    AuditEntry,
    GuardrailStatus
)
from ..services.metrics_service import metrics_service
from ..services.settings_service import settings_service
from ..core.audit_ledger import audit_ledger
from ..api.checkout_routes import PENDING_APPROVALS

router = APIRouter(prefix="/merchant", tags=["Merchant Growth Dashboard"])

@router.get("/metrics", response_model=MerchantMetrics)
def get_live_metrics():
    """
    Computes real-time dynamic growth telemetry strictly from actual recorded transactions.
    """
    return metrics_service.compute_metrics()

@router.get("/settings", response_model=MerchantSettings)
def get_merchant_settings():
    """Returns active merchant guardrail and margin configurations from persistent storage."""
    return settings_service.get_settings()

@router.post("/settings", response_model=MerchantSettings)
def update_merchant_settings(new_settings: MerchantSettings):
    """
    Updates merchant policy guardrails, persists them to disk, and logs to the audit ledger.
    """
    old_settings = settings_service.get_settings().model_dump()
    saved_settings = settings_service.update_settings(new_settings)

    audit_ledger.append_entry(
        event_type="POLICY_UPDATED",
        actor="MERCHANT",
        payload={
            "old_policy": old_settings,
            "new_policy": saved_settings.model_dump(),
            "updated_at": datetime.now(timezone.utc).isoformat()
        }
    )

    return saved_settings

@router.get("/approvals", response_model=List[ApprovalRequest])
def get_pending_approvals():
    """Returns the list of pending orders requiring human merchant sign-off."""
    return list(PENDING_APPROVALS.values())

@router.post("/approvals/{request_id}/resolve")
def resolve_approval_request(
    request_id: str,
    action: str = Query(..., description="Action: 'APPROVE' or 'REJECT'"),
    notes: Optional[str] = Query(None, description="Optional merchant explanation")
):
    """
    Merchant Human-in-the-Loop Gate resolution. Approves or rejects a gated discount/cart.
    """
    if request_id not in PENDING_APPROVALS:
        raise HTTPException(status_code=404, detail="Approval request not found")

    approval_req = PENDING_APPROVALS[request_id]
    now_iso = datetime.now(timezone.utc).isoformat()

    if action.upper() == "APPROVE":
        approval_req.status = ApprovalStatus.APPROVED
        approval_req.decision_slip.status = GuardrailStatus.APPROVED
        approval_req.decision_slip.explanation += f" [Merchant Overrode & Approved: {notes or 'Approved by Merchant'}]"
    else:
        approval_req.status = ApprovalStatus.REJECTED
        approval_req.decision_slip.status = GuardrailStatus.REJECTED
        approval_req.decision_slip.explanation += f" [Merchant Rejected: {notes or 'Rejected by Merchant'}]"

    approval_req.resolved_at = now_iso
    approval_req.resolution_notes = notes

    # Log resolution to audit ledger
    audit_ledger.append_entry(
        event_type="APPROVAL_RESOLVED",
        actor="MERCHANT",
        payload={
            "request_id": request_id,
            "resolution": approval_req.status.value,
            "notes": notes,
            "resolved_at": now_iso
        }
    )

    return {
        "success": True,
        "request_id": request_id,
        "status": approval_req.status.value,
        "approval_request": approval_req
    }

@router.get("/audit-ledger", response_model=List[AuditEntry])
def get_audit_ledger(limit: int = Query(50, ge=1, le=200)):
    """Returns recent cryptographic hash-chained audit ledger records."""
    return audit_ledger.get_entries(limit=limit, reverse=True)

@router.get("/audit-ledger/verify")
def verify_audit_ledger_integrity():
    """
    Runs cryptographic SHA-256 verification on the entire audit ledger chain.
    """
    return audit_ledger.verify_ledger_integrity()

import uuid
from datetime import datetime, timezone
from typing import List, Tuple
from ..models import (
    CartItem,
    DecisionSlip,
    GuardrailStatus,
    MerchantSettings
)

class FinancialGuardrailEngine:
    """
    Deterministic Financial Policy Engine.
    Strict mathematical boundaries that enforce margin floors, discount caps,
    and merchant approval gating. Separated entirely from probabilistic LLM outputs.
    """

    @staticmethod
    def evaluate_discount(
        cart_items: List[CartItem],
        requested_discount_pct: float,
        action: str,
        settings: MerchantSettings,
        policy_id: str = "POLICY_DYNAMIC_BUNDLE_V1"
    ) -> DecisionSlip:
        """
        Deterministically evaluates and bounds any discount proposal.
        """
        now_iso = datetime.now(timezone.utc).isoformat()
        decision_id = f"dec_{uuid.uuid4().hex[:10]}"

        if not cart_items:
            return DecisionSlip(
                decision_id=decision_id,
                timestamp=now_iso,
                action=action,
                cart_items=[],
                original_total=0.0,
                cost_total=0.0,
                requested_discount_pct=0.0,
                approved_discount_pct=0.0,
                discount_amount=0.0,
                final_total=0.0,
                gross_margin_pct=0.0,
                target_min_margin_pct=settings.min_gross_margin_pct,
                max_discount_cap_pct=settings.max_discount_pct,
                policy_matched="POLICY_EMPTY_CART",
                status=GuardrailStatus.REJECTED,
                explanation="Cart is empty; no discount can be evaluated."
            )

        original_total = sum(item.unit_price * item.quantity for item in cart_items)
        cost_total = sum(item.unit_cost * item.quantity for item in cart_items)
        
        # Calculate baseline margin
        baseline_margin_pct = ((original_total - cost_total) / original_total) * 100 if original_total > 0 else 0.0

        # Sanitize requested discount (prevent negative or extreme injection values)
        sanitized_requested_discount = max(0.0, min(100.0, float(requested_discount_pct)))
        
        # Step 1: Cap to max allowed discount
        is_clamped_by_cap = False
        approved_discount = sanitized_requested_discount
        if approved_discount > settings.max_discount_pct:
            approved_discount = settings.max_discount_pct
            is_clamped_by_cap = True

        # Step 2: Enforce minimum gross margin floor
        # Margin formula: ((FinalPrice - CostTotal) / FinalPrice) * 100 >= MinMarginPct
        # FinalPrice = OriginalTotal * (1 - Discount/100)
        # Margin >= M => 1 - (CostTotal / FinalPrice) >= M/100 => CostTotal / FinalPrice <= 1 - M/100
        # FinalPrice >= CostTotal / (1 - M/100)
        # OriginalTotal * (1 - Discount/100) >= CostTotal / (1 - M/100)
        # 1 - Discount/100 >= CostTotal / (OriginalTotal * (1 - M/100))
        # Discount/100 <= 1 - (CostTotal / (OriginalTotal * (1 - M/100)))
        
        is_clamped_by_margin = False
        min_margin_decimal = settings.min_gross_margin_pct / 100.0
        
        if min_margin_decimal < 1.0 and original_total > 0:
            max_allowable_discount_decimal = 1.0 - (cost_total / (original_total * (1.0 - min_margin_decimal)))
            max_allowable_discount_pct = max(0.0, max_allowable_discount_decimal * 100.0)
            
            if approved_discount > max_allowable_discount_pct:
                approved_discount = max_allowable_discount_pct
                is_clamped_by_margin = True

        # Calculate final prices with approved discount
        discount_amount = round(original_total * (approved_discount / 100.0), 2)
        final_total = round(original_total - discount_amount, 2)
        
        final_gross_margin_pct = (
            round(((final_total - cost_total) / final_total) * 100.0, 2)
            if final_total > 0 else 0.0
        )

        # Step 3: Check for Human-in-the-Loop Gating
        requires_merchant_approval = False
        if original_total >= settings.high_value_threshold_inr and approved_discount > 0:
            requires_merchant_approval = True

        # Step 4: Determine Status & Explanation
        item_names = [item.product_name for item in cart_items]

        if requires_merchant_approval:
            status = GuardrailStatus.PENDING_MERCHANT_APPROVAL
            explanation = (
                f"High-value cart (₹{original_total:,.2f} >= ₹{settings.high_value_threshold_inr:,.2f}) "
                f"with proposed {approved_discount:.1f}% discount requires manual merchant sign-off."
            )
        elif approved_discount == 0 and sanitized_requested_discount > 0:
            status = GuardrailStatus.REJECTED
            explanation = (
                f"Requested discount of {sanitized_requested_discount:.1f}% rejected: item wholesale cost "
                f"(₹{cost_total:,.2f}) prevents discount while maintaining {settings.min_gross_margin_pct:.1f}% minimum gross margin."
            )
        elif is_clamped_by_margin:
            status = GuardrailStatus.BOUNDED
            explanation = (
                f"Requested discount of {sanitized_requested_discount:.1f}% exceeded margin floor. "
                f"Bounded to {approved_discount:.1f}% to preserve required minimum margin of {settings.min_gross_margin_pct:.1f}% "
                f"(resulting margin: {final_gross_margin_pct:.1f}%)."
            )
        elif is_clamped_by_cap:
            status = GuardrailStatus.BOUNDED
            explanation = (
                f"Requested discount of {sanitized_requested_discount:.1f}% exceeded policy ceiling of {settings.max_discount_pct:.1f}%. "
                f"Bounded to {approved_discount:.1f}% (resulting margin: {final_gross_margin_pct:.1f}% satisfies minimum margin floor of {settings.min_gross_margin_pct:.1f}%)."
            )
        else:
            status = GuardrailStatus.APPROVED
            explanation = (
                f"Discount of {approved_discount:.1f}% approved. Resulting margin of {final_gross_margin_pct:.1f}% "
                f"satisfies minimum merchant margin floor ({settings.min_gross_margin_pct:.1f}%)."
            )

        return DecisionSlip(
            decision_id=decision_id,
            timestamp=now_iso,
            action=action,
            cart_items=item_names,
            original_total=round(original_total, 2),
            cost_total=round(cost_total, 2),
            requested_discount_pct=round(sanitized_requested_discount, 2),
            approved_discount_pct=round(approved_discount, 2),
            discount_amount=discount_amount,
            final_total=final_total,
            gross_margin_pct=final_gross_margin_pct,
            target_min_margin_pct=settings.min_gross_margin_pct,
            max_discount_cap_pct=settings.max_discount_pct,
            policy_matched=policy_id,
            status=status,
            explanation=explanation
        )

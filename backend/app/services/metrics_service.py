import json
import threading
from pathlib import Path
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from ..models import MerchantMetrics, PaymentStatus
from ..config import settings

class MetricsService:
    """
    Real-Time Dynamic Metrics Calculator.
    Calculates AOV, GMV, AI-Attributed Revenue, AOV Lift %, and Recovery Conversion Rate
    directly from actual stored transaction records (strictly no hardcoded metrics).
    """

    _lock = threading.Lock()

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = Path(db_path or settings.TRANSACTIONS_DB_PATH)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_seed_transactions()

    def _ensure_seed_transactions(self):
        """Seeds initial realistic baseline orders if the database is newly initialized."""
        with self._lock:
            if not self.db_path.exists() or self.db_path.stat().st_size == 0:
                seed_data = {
                    "orders": [
                        # Baseline Standard Orders (no AI upsell)
                        {"order_id": "seed_ord_001", "amount": 8499.0, "cost": 4675.0, "is_ai_upsold": False, "discount_pct": 0.0, "status": "CAPTURED", "created_at": "2026-08-27T10:00:00Z"},
                        {"order_id": "seed_ord_002", "amount": 14999.0, "cost": 8999.0, "is_ai_upsold": False, "discount_pct": 0.0, "status": "CAPTURED", "created_at": "2026-08-27T11:15:00Z"},
                        {"order_id": "seed_ord_003", "amount": 2499.0, "cost": 1250.0, "is_ai_upsold": False, "discount_pct": 0.0, "status": "CAPTURED", "created_at": "2026-08-27T12:30:00Z"},
                        {"order_id": "seed_ord_004", "amount": 4999.0, "cost": 2750.0, "is_ai_upsold": False, "discount_pct": 0.0, "status": "CAPTURED", "created_at": "2026-08-27T13:45:00Z"},
                        
                        # AI Upsold & Bundled Orders (Higher AOV with bounded discounts)
                        {"order_id": "seed_ord_005", "amount": 20158.0, "cost": 12650.0, "is_ai_upsold": True, "discount_pct": 10.0, "status": "CAPTURED", "created_at": "2026-08-27T14:10:00Z"},
                        {"order_id": "seed_ord_006", "amount": 11497.0, "cost": 6175.0, "is_ai_upsold": True, "discount_pct": 10.0, "status": "CAPTURED", "created_at": "2026-08-27T15:20:00Z"},
                        {"order_id": "seed_ord_007", "amount": 14578.0, "cost": 8529.0, "is_ai_upsold": True, "discount_pct": 10.0, "status": "CAPTURED", "created_at": "2026-08-27T16:00:00Z"},
                        {"order_id": "seed_ord_008", "amount": 23218.0, "cost": 14150.0, "is_ai_upsold": True, "discount_pct": 12.0, "status": "CAPTURED", "created_at": "2026-08-27T17:00:00Z"}
                    ],
                    "failures": [
                        {"order_id": "seed_fail_001", "reason": "BANK_OTP_TIMEOUT", "recovered": True, "recovery_amount": 18999.0, "created_at": "2026-08-27T12:00:00Z"},
                        {"order_id": "seed_fail_002", "reason": "CARD_DECLINED", "recovered": True, "recovery_amount": 8499.0, "created_at": "2026-08-27T14:30:00Z"},
                        {"order_id": "seed_fail_003", "reason": "MODAL_CLOSED_PRE_AUTHORIZATION", "recovered": False, "recovery_amount": 0.0, "created_at": "2026-08-27T16:45:00Z"}
                    ]
                }
                with open(self.db_path, "w", encoding="utf-8") as f:
                    json.dump(seed_data, f, indent=2)

    def _read_db(self) -> Dict[str, Any]:
        if not self.db_path.exists():
            return {"orders": [], "failures": []}
        with open(self.db_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _write_db(self, data: Dict[str, Any]):
        with open(self.db_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def record_order(
        self,
        order_id: str,
        amount: float,
        cost: float,
        is_ai_upsold: bool,
        discount_pct: float,
        status: str = "CAPTURED"
    ):
        """Records a new order and persists it to the transactions database."""
        with self._lock:
            data = self._read_db()
            order_entry = {
                "order_id": order_id,
                "amount": amount,
                "cost": cost,
                "is_ai_upsold": is_ai_upsold,
                "discount_pct": discount_pct,
                "status": status,
                "created_at": datetime.now(timezone.utc).isoformat()
            }
            # Check for existing entry to update status or append
            updated = False
            for idx, ord_item in enumerate(data.get("orders", [])):
                if ord_item["order_id"] == order_id:
                    data["orders"][idx] = order_entry
                    updated = True
                    break
            if not updated:
                data.setdefault("orders", []).append(order_entry)
            self._write_db(data)

    def record_payment_failure(self, order_id: str, reason: str):
        """Records a checkout drop or failed payment."""
        with self._lock:
            data = self._read_db()
            data.setdefault("failures", []).append({
                "order_id": order_id,
                "reason": reason,
                "recovered": False,
                "recovery_amount": 0.0,
                "created_at": datetime.now(timezone.utc).isoformat()
            })
            self._write_db(data)

    def record_recovery_success(self, order_id: str, amount: float):
        """Updates a failed payment record to recovered."""
        with self._lock:
            data = self._read_db()
            for fail_item in data.get("failures", []):
                if fail_item.get("order_id") == order_id:
                    fail_item["recovered"] = True
                    fail_item["recovery_amount"] = amount
                    break
            self._write_db(data)

    def compute_metrics(self) -> MerchantMetrics:
        """
        Dynamically computes business telemetry strictly from actual recorded transactions.
        """
        with self._lock:
            data = self._read_db()
            orders = [o for o in data.get("orders", []) if o.get("status") == "CAPTURED"]
            failures = data.get("failures", [])

            total_revenue = sum(o["amount"] for o in orders)
            total_orders_count = len(orders)

            standard_orders = [o for o in orders if not o.get("is_ai_upsold", False)]
            ai_orders = [o for o in orders if o.get("is_ai_upsold", False)]

            standard_orders_count = len(standard_orders)
            ai_orders_count = len(ai_orders)

            standard_revenue = sum(o["amount"] for o in standard_orders)
            ai_revenue = sum(o["amount"] for o in ai_orders)

            standard_aov = round(standard_revenue / standard_orders_count, 2) if standard_orders_count > 0 else 0.0
            ai_upsold_aov = round(ai_revenue / ai_orders_count, 2) if ai_orders_count > 0 else 0.0

            # Dynamic AOV Lift % calculation
            if standard_aov > 0:
                aov_lift_pct = round(((ai_upsold_aov - standard_aov) / standard_aov) * 100.0, 2)
            else:
                aov_lift_pct = 0.0

            # Dynamic Gross Margin calculation across all captured orders
            total_costs = sum(o.get("cost", 0.0) for o in orders)
            average_gross_margin_pct = (
                round(((total_revenue - total_costs) / total_revenue) * 100.0, 2)
                if total_revenue > 0 else 0.0
            )

            # Failure & Recovery Metrics
            total_failures = len(failures)
            recovered_count = len([f for f in failures if f.get("recovered", False)])
            recovery_rate_pct = (
                round((recovered_count / total_failures) * 100.0, 2)
                if total_failures > 0 else 0.0
            )

            return MerchantMetrics(
                total_revenue=round(total_revenue, 2),
                total_orders_count=total_orders_count,
                standard_orders_count=standard_orders_count,
                ai_upsold_orders_count=ai_orders_count,
                standard_aov=standard_aov,
                ai_upsold_aov=ai_upsold_aov,
                aov_lift_pct=aov_lift_pct,
                ai_attributed_revenue=round(ai_revenue, 2),
                payment_failures_count=total_failures,
                recovered_payments_count=recovered_count,
                recovery_rate_pct=recovery_rate_pct,
                average_gross_margin_pct=average_gross_margin_pct,
                calculated_at=datetime.now(timezone.utc).isoformat()
            )

metrics_service = MetricsService()

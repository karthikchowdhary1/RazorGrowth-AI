import pytest
import tempfile
import os
import json
from backend.app.services.metrics_service import MetricsService

def test_dynamic_metrics_computation():
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tmp:
        tmp_path = tmp.name

    try:
        service = MetricsService(db_path=tmp_path)
        
        # Initially seeded with baseline
        metrics = service.compute_metrics()
        assert metrics.total_orders_count >= 8
        assert metrics.standard_aov > 0
        assert metrics.ai_upsold_aov > 0
        assert metrics.aov_lift_pct > 0 # Computed dynamically from seed orders
        
        # Add a new high-value AI-upsold order
        service.record_order(
            order_id="test_live_001",
            amount=30000.0,
            cost=15000.0,
            is_ai_upsold=True,
            discount_pct=10.0,
            status="CAPTURED"
        )
        
        updated_metrics = service.compute_metrics()
        assert updated_metrics.total_orders_count == metrics.total_orders_count + 1
        assert updated_metrics.ai_upsold_orders_count == metrics.ai_upsold_orders_count + 1
        assert updated_metrics.total_revenue == metrics.total_revenue + 30000.0
        
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

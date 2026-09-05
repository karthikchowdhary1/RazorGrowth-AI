import pytest
import json
import tempfile
import os
from pathlib import Path
from backend.app.core.audit_ledger import AuditLedger
from backend.app.models import AuditEntry

def test_ledger_genesis_and_chaining():
    with tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False) as tmp:
        tmp_path = tmp.name

    try:
        ledger = AuditLedger(ledger_path=tmp_path)
        
        # Verify genesis block exists
        entries = ledger.get_entries(limit=10, reverse=False)
        assert len(entries) == 1
        assert entries[0].index == 0
        assert entries[0].prev_hash == "0" * 64
        
        # Append entry 1
        e1 = ledger.append_entry(
            event_type="ORDER_CREATED",
            actor="RAZORPAY_GATEWAY",
            payload={"order_id": "ord_101", "amount": 5000.0}
        )
        assert e1.index == 1
        assert e1.prev_hash == entries[0].hash
        
        # Append entry 2
        e2 = ledger.append_entry(
            event_type="PAYMENT_CAPTURED",
            actor="RAZORPAY_GATEWAY",
            payload={"order_id": "ord_101", "payment_id": "pay_999"}
        )
        assert e2.index == 2
        assert e2.prev_hash == e1.hash
        
        # Verify cryptographic integrity
        result = ledger.verify_ledger_integrity()
        assert result["is_valid"] is True
        assert result["total_entries"] == 3
        assert result["tampered_index"] is None
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

def test_tamper_detection_in_audit_ledger():
    with tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False) as tmp:
        tmp_path = tmp.name

    try:
        ledger = AuditLedger(ledger_path=tmp_path)
        
        # Add 3 entries
        ledger.append_entry("ORDER_CREATED", "GATEWAY", {"order_id": "ord_201", "amount": 1000.0})
        ledger.append_entry("PAYMENT_CAPTURED", "GATEWAY", {"order_id": "ord_201", "amount": 1000.0})
        
        # Tamper with entry index 1 (change amount from 1000 to 9999 without updating hash)
        with open(tmp_path, "r", encoding="utf-8") as f:
            lines = [line.strip() for line in f if line.strip()]
        
        tampered_entry = json.loads(lines[1])
        tampered_entry["payload"]["amount"] = 9999.0  # Fraudulent change
        lines[1] = json.dumps(tampered_entry)
        
        with open(tmp_path, "w", encoding="utf-8") as f:
            for l in lines:
                f.write(l + "\n")
                
        # Run integrity verification -> MUST detect tampering at index 1
        result = ledger.verify_ledger_integrity()
        assert result["is_valid"] is False
        assert result["tampered_index"] == 1
        assert "Cryptographic integrity failed" in result["error"]
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

import pytest
from backend.app.core.idempotency import IdempotencyStore

def test_idempotency_store_caching():
    key = "idem_key_test_12345"
    
    # Check non-existent
    assert IdempotencyStore.get_record(key) is None
    
    # Save record
    payload = {"order_id": "order_test_999", "amount": 14999.0, "status": "created"}
    IdempotencyStore.save_record(key, payload)
    
    # Check retrieval
    record = IdempotencyStore.get_record(key)
    assert record is not None
    assert record["data"]["order_id"] == "order_test_999"
    assert record["data"]["amount"] == 14999.0
    
    # Clear key
    IdempotencyStore.clear_key(key)
    assert IdempotencyStore.get_record(key) is None

def test_idempotency_lock_per_key():
    key1 = "lock_key_1"
    key2 = "lock_key_2"
    
    lock1 = IdempotencyStore.get_lock(key1)
    lock2 = IdempotencyStore.get_lock(key2)
    
    # Distinct locks
    assert lock1 is not lock2
    
    # Same key retrieves same lock instance
    assert IdempotencyStore.get_lock(key1) is lock1

import threading
import time
from typing import Dict, Any, Optional

class IdempotencyStore:
    """
    Idempotency & Duplicate-Action Guard.
    Prevents duplicate Razorpay order creation and duplicate recovery links
    when network retries or concurrent requests occur.
    """
    
    _lock = threading.Lock()
    _records: Dict[str, Dict[str, Any]] = {}
    _locks: Dict[str, threading.Lock] = {}

    @classmethod
    def get_lock(cls, key: str) -> threading.Lock:
        with cls._lock:
            if key not in cls._locks:
                cls._locks[key] = threading.Lock()
            return cls._locks[key]

    @classmethod
    def get_record(cls, key: str) -> Optional[Dict[str, Any]]:
        with cls._lock:
            return cls._records.get(key)

    @classmethod
    def save_record(cls, key: str, data: Dict[str, Any], ttl_seconds: int = 3600):
        with cls._lock:
            cls._records[key] = {
                "data": data,
                "created_at": time.time(),
                "expires_at": time.time() + ttl_seconds
            }

    @classmethod
    def is_in_flight(cls, key: str) -> bool:
        with cls._lock:
            record = cls._records.get(key)
            if not record:
                return False
            return record.get("data", {}).get("status") == "IN_FLIGHT"

    @classmethod
    def mark_in_flight(cls, key: str):
        with cls._lock:
            cls._records[key] = {
                "data": {"status": "IN_FLIGHT"},
                "created_at": time.time(),
                "expires_at": time.time() + 60 # 60 second timeout for in-flight lock
            }

    @classmethod
    def clear_key(cls, key: str):
        with cls._lock:
            if key in cls._records:
                del cls._records[key]

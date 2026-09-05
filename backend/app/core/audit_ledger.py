import hashlib
import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Any, Tuple, Optional
from ..models import AuditEntry, AuditEventType
from ..config import settings

class AuditLedger:
    """
    Append-Only SHA-256 Hash-Chained Audit Ledger.
    Every financial reasoning step, guardrail decision, Razorpay transaction,
    and merchant approval is immutably recorded with cryptographic tamper-evidence.
    """
    
    GENESIS_HASH = "0" * 64
    _lock = threading.Lock()

    def __init__(self, ledger_path: Optional[str] = None):
        self.ledger_path = Path(ledger_path or settings.AUDIT_LEDGER_PATH)
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_genesis()

    def _ensure_genesis(self):
        """Initializes the ledger with a genesis entry if empty."""
        with self._lock:
            if not self.ledger_path.exists() or self.ledger_path.stat().st_size == 0:
                genesis_entry = self._create_entry_internal(
                    index=0,
                    event_type=AuditEventType.SYSTEM_INIT.value,
                    actor="SYSTEM",
                    payload={"message": "RazorGrowth AI Cryptographic Ledger Initialized", "version": "1.0.0"},
                    prev_hash=self.GENESIS_HASH
                )
                with open(self.ledger_path, "w", encoding="utf-8") as f:
                    f.write(genesis_entry.model_dump_json() + "\n")

    @staticmethod
    def _compute_hash(index: int, timestamp: str, event_type: str, actor: str, prev_hash: str, payload: Dict[str, Any]) -> str:
        """Computes deterministic SHA-256 hash of the block contents."""
        canonical_payload = json.dumps(payload, sort_keys=True, separators=(',', ':'))
        hash_input = f"{index}|{timestamp}|{event_type}|{actor}|{prev_hash}|{canonical_payload}"
        return hashlib.sha256(hash_input.encode("utf-8")).hexdigest()

    def _create_entry_internal(
        self,
        index: int,
        event_type: str,
        actor: str,
        payload: Dict[str, Any],
        prev_hash: str
    ) -> AuditEntry:
        timestamp = datetime.now(timezone.utc).isoformat()
        entry_id = f"aud_{uuid.uuid4().hex[:12]}"
        entry_hash = self._compute_hash(index, timestamp, event_type, actor, prev_hash, payload)
        
        return AuditEntry(
            entry_id=entry_id,
            index=index,
            timestamp=timestamp,
            event_type=event_type,
            actor=actor,
            payload=payload,
            prev_hash=prev_hash,
            hash=entry_hash
        )

    def append_entry(self, event_type: str, actor: str, payload: Dict[str, Any]) -> AuditEntry:
        """
        Appends a new event to the hash-chained ledger atomically.
        """
        with self._lock:
            entries = self._read_all_entries_unlocked()
            last_entry = entries[-1] if entries else None
            
            index = len(entries)
            prev_hash = last_entry.hash if last_entry else self.GENESIS_HASH
            
            new_entry = self._create_entry_internal(
                index=index,
                event_type=event_type,
                actor=actor,
                payload=payload,
                prev_hash=prev_hash
            )
            
            with open(self.ledger_path, "a", encoding="utf-8") as f:
                f.write(new_entry.model_dump_json() + "\n")
                
            return new_entry

    def _read_all_entries_unlocked(self) -> List[AuditEntry]:
        if not self.ledger_path.exists():
            return []
        
        entries = []
        with open(self.ledger_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        entries.append(AuditEntry.model_validate_json(line))
                    except Exception:
                        continue
        return entries

    def get_entries(self, limit: int = 100, reverse: bool = True) -> List[AuditEntry]:
        """Retrieves ledger entries for dashboard and inspector UI."""
        with self._lock:
            entries = self._read_all_entries_unlocked()
            if reverse:
                entries = list(reversed(entries))
            return entries[:limit]

    def verify_ledger_integrity(self) -> Dict[str, Any]:
        """
        Cryptographically validates the entire audit ledger from Genesis to head.
        Returns validation status, entry count, and details of any tampering detected.
        """
        with self._lock:
            entries = self._read_all_entries_unlocked()
            
            if not entries:
                return {
                    "is_valid": False,
                    "total_entries": 0,
                    "error": "Ledger is empty",
                    "tampered_index": None
                }

            expected_prev_hash = self.GENESIS_HASH

            for idx, entry in enumerate(entries):
                # 1. Verify index sequence
                if entry.index != idx:
                    return {
                        "is_valid": False,
                        "total_entries": len(entries),
                        "tampered_index": idx,
                        "error": f"Broken index sequence at #{idx}: expected {idx}, got {entry.index}"
                    }

                # 2. Verify previous hash chain linkage
                if entry.prev_hash != expected_prev_hash:
                    return {
                        "is_valid": False,
                        "total_entries": len(entries),
                        "tampered_index": idx,
                        "error": f"Hash chain broken at entry #{idx}: prev_hash mismatch. Expected {expected_prev_hash[:16]}..., got {entry.prev_hash[:16]}..."
                    }

                # 3. Recompute and verify current hash
                recomputed_hash = self._compute_hash(
                    entry.index,
                    entry.timestamp,
                    entry.event_type,
                    entry.actor,
                    entry.prev_hash,
                    entry.payload
                )

                if recomputed_hash != entry.hash:
                    return {
                        "is_valid": False,
                        "total_entries": len(entries),
                        "tampered_index": idx,
                        "error": f"Cryptographic integrity failed at entry #{idx}: payload or metadata tampered with."
                    }

                expected_prev_hash = entry.hash

            return {
                "is_valid": True,
                "total_entries": len(entries),
                "last_hash": entries[-1].hash if entries else self.GENESIS_HASH,
                "tampered_index": None,
                "verified_at": datetime.now(timezone.utc).isoformat()
            }

# Singleton instance
audit_ledger = AuditLedger()

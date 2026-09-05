import json
import threading
from pathlib import Path
from ..models import MerchantSettings
from ..config import settings

class SettingsService:
    _lock = threading.Lock()

    def __init__(self, settings_path: str = settings.MERCHANT_SETTINGS_PATH):
        self.settings_path = Path(settings_path)
        self.settings_path.parent.mkdir(parents=True, exist_ok=True)
        self.current_settings = self._load_settings()

    def _load_settings(self) -> MerchantSettings:
        with self._lock:
            if self.settings_path.exists():
                try:
                    with open(self.settings_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        return MerchantSettings(**data)
                except Exception as e:
                    print(f"[SettingsService] Failed to load settings from disk: {e}")
            
            default_settings = MerchantSettings(
                store_name="Artisan & Tech Collective",
                max_discount_pct=settings.DEFAULT_MAX_DISCOUNT_PCT,
                min_gross_margin_pct=settings.DEFAULT_MIN_GROSS_MARGIN_PCT,
                high_value_threshold_inr=settings.HIGH_VALUE_THRESHOLD_INR,
                recovery_discount_pct=settings.DEFAULT_RECOVERY_DISCOUNT_PCT,
                auto_recovery_enabled=True
            )
            self._save_settings(default_settings)
            return default_settings

    def _save_settings(self, new_settings: MerchantSettings):
        try:
            with open(self.settings_path, "w", encoding="utf-8") as f:
                json.dump(new_settings.model_dump(), f, indent=2)
        except Exception as e:
            print(f"[SettingsService] Failed to save settings to disk: {e}")

    def get_settings(self) -> MerchantSettings:
        with self._lock:
            return self.current_settings

    def update_settings(self, new_settings: MerchantSettings) -> MerchantSettings:
        with self._lock:
            self.current_settings = new_settings
            self._save_settings(new_settings)
            return self.current_settings

settings_service = SettingsService()

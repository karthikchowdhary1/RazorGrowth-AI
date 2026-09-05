import os
from pathlib import Path
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True, parents=True)

class Settings(BaseModel):
    PROJECT_NAME: str = "RazorGrowth AI - Merchant Growth & Conversational Shopping"
    VERSION: str = "1.0.0"
    API_PREFIX: str = "/api/v1"
    
    # Razorpay Test Credentials
    RAZORPAY_KEY_ID: str = os.getenv("RAZORPAY_KEY_ID", "rzp_test_mockkey12345678")
    RAZORPAY_KEY_SECRET: str = os.getenv("RAZORPAY_KEY_SECRET", "mock_secret_abcdef987654321")
    RAZORPAY_WEBHOOK_SECRET: str = os.getenv("RAZORPAY_WEBHOOK_SECRET", "mock_webhook_secret_999")
    
    # AI Engine Credentials
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
    GROQ_MODEL: str = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
    
    # Financial Guardrails Defaults
    DEFAULT_MAX_DISCOUNT_PCT: float = 15.0      # Hard ceiling on discounts
    DEFAULT_MIN_GROSS_MARGIN_PCT: float = 30.0  # Floor on merchant gross margin
    HIGH_VALUE_THRESHOLD_INR: float = 25000.0   # Orders above this require merchant gating
    DEFAULT_RECOVERY_DISCOUNT_PCT: float = 5.0  # Courtesy discount on payment drop recovery
    
    # Paths
    AUDIT_LEDGER_PATH: str = str(DATA_DIR / "audit_ledger.jsonl")
    TRANSACTIONS_DB_PATH: str = str(DATA_DIR / "transactions.json")
    MERCHANT_SETTINGS_PATH: str = str(DATA_DIR / "merchant_settings.json")
    
    # Server config
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "8000"))

settings = Settings()

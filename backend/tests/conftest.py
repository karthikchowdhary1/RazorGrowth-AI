"""Keep pytest off the developer's payment account and out of local demo data."""
from tempfile import TemporaryDirectory

import pytest


def pytest_configure(config):
    # Services read credentials and create their files during test collection,
    # before regular fixtures run. Some also reload .env before creating orders.
    data = TemporaryDirectory(prefix="razorgrowth-tests-")
    config.add_cleanup(data.cleanup)
    patch = pytest.MonkeyPatch()
    config.add_cleanup(patch.undo)
    patch.setenv("RAZORGROWTH_DATA_DIR", data.name)
    patch.setattr("dotenv.load_dotenv", lambda *args, **kwargs: False)
    for key in (
        "GROQ_API_KEY", "GROQ_MODEL", "RAZORPAY_KEY_ID",
        "RAZORPAY_KEY_SECRET", "RAZORPAY_WEBHOOK_SECRET",
    ):
        patch.delenv(key, raising=False)

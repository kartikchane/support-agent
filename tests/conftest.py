import pytest

from app import db


@pytest.fixture(autouse=True)
def clean_setup(monkeypatch, tmp_path):
    """Every test gets a fresh database and no real AI connection."""
    for key in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL", "EMBED_MODEL",
                "LLM_BACKUP_MODEL", "LLM_PRICE_INPUT", "LLM_PRICE_OUTPUT"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    db.init()

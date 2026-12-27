from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


_BACKEND_ENV = Path(__file__).resolve().parents[1] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="EDXSO_", env_file=str(_BACKEND_ENV), extra="ignore")

    app_name: str = "EDXSO School Influencer Discovery Tool"
    api_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./edxso.db"

    # Import & validation bounds
    max_import_bytes: int = 5 * 1024 * 1024  # 5 MB
    max_import_posts: int = 5
    max_import_commenters: int = 2000
    max_phrase_length: int = 200

    # Retention & governance (days)
    run_retention_days: int = 30
    import_retention_days: int = 30
    comment_event_retention_days: int = 7

    # Worker & recovery
    stale_heartbeat_seconds: int = 60
    graceful_shutdown_seconds: int = 15

    # Demo dataset path
    demo_dataset_path: Path = Path(__file__).resolve().parents[2] / "data" / "demo" / "k12_b2b_sales.json"

    # Authorised provider toggle (disabled by default unless configured)
    authorised_provider_enabled: bool = False
    authorised_provider_name: str = ""

    # ML / Ranking defaults
    embedding_model_id: str = "sentence-transformers/all-MiniLM-L6-v2"
    preprocessing_version: str = "field_weighted_v1"
    llm_model: str = "qwen3:4b"
    ollama_base_url: str = "http://localhost:11434"
    semantic_thresholds: list[float] = [0.20, 0.32, 0.44, 0.56, 0.68]

    # Isolated E2E test-only flag (disabled by default; never enabled in production)
    e2e_test_ai_doubles: bool = False


settings = Settings()

"""Application settings, read from environment variables or a .env file.

No credentials are hard-coded: Neo4j settings are empty unless you set them.
"""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_prefix="CT_", extra="ignore")

    data_dir: Path = BACKEND_DIR / "data"
    db_path: Path = BACKEND_DIR / "data" / "causaltrace.db"
    index_dir: Path = BACKEND_DIR / "data" / "index"
    upload_dir: Path = BACKEND_DIR / "data" / "uploads"

    # Graph backend: "networkx" (default, in-memory) or "neo4j".
    graph_backend: str = "networkx"
    neo4j_uri: str = ""
    neo4j_user: str = ""
    neo4j_password: str = ""

    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    chunk_size: int = 600
    chunk_overlap: int = 80
    retrieval_k: int = 5

    # Isolation Forest
    anomaly_contamination: float = 0.02
    anomaly_random_state: int = 42

    # Bayesian prior updates from human feedback (pseudo-count weight per review)
    prior_equivalent_sample_size: float = 20.0
    feedback_prior_weight: float = 1.0

    max_upload_mb: int = 20
    bootstrap_sample_data: bool = True
    cors_origins: str = "http://localhost:5173"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    for d in (s.data_dir, s.index_dir, s.upload_dir):
        d.mkdir(parents=True, exist_ok=True)
    return s

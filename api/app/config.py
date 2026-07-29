from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://tailor:tailor@localhost:5432/tailor"
    test_database_url: str = "postgresql+psycopg://tailor:tailor@localhost:5432/tailor_test"
    redis_url: str = "redis://localhost:6379/0"
    voyage_api_key: str = ""
    embedding_model: str = "voyage-4"
    embed_dim: int = 1024
    fake_embeddings: bool = False
    github_library_repo: str = ""
    github_token: str = ""
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-opus-5"

    model_config = {"env_file": "../.env", "extra": "ignore"}


settings = Settings()

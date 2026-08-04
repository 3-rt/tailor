from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://tailor:tailor@localhost:5432/tailor"
    test_database_url: str = "postgresql+psycopg://tailor:tailor@localhost:5432/tailor_test"
    # Evals load a committed library snapshot, so they get their own database rather than mutating
    # the development library or racing the test database.
    evals_database_url: str = (
        "postgresql+psycopg://tailor:tailor@localhost:5432/tailor_evals"
    )
    redis_url: str = "redis://localhost:6379/0"
    voyage_api_key: str = ""
    embedding_model: str = "voyage-4"
    embed_dim: int = 1024
    fake_embeddings: bool = False
    github_library_repo: str = ""
    github_token: str = ""
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-opus-5"
    # Deliberately a different model from anthropic_model. A judge that is the same model is scoring
    # its own output; the calibration report is what proves or replaces this choice.
    judge_model: str = "claude-sonnet-5"
    # Shared secret for the MCP endpoint. Empty leaves /mcp open, which is correct on a laptop and
    # wrong the moment the API has a public address, so the deploy sets it.
    mcp_token: str = ""
    # Compiled resumes land here. Relative to the api working directory locally, bind-mounted in
    # Compose. Only the path relative to this root is stored on the row.
    artifacts_dir: str = "./data/artifacts"
    # Tracing is optional everywhere. Without keys, no tracing client is created and local runs and
    # CI remain independent of Langfuse availability.
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://us.cloud.langfuse.com"

    model_config = {"env_file": "../.env", "extra": "ignore"}


settings = Settings()

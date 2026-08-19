from pydantic_settings import BaseSettings
from sqlalchemy import URL


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://tailor:tailor@localhost:5432/tailor"
    # ECS supplies connection details as discrete values instead of one URL, because the password
    # arrives straight from the RDS managed secret and string-concatenating it into a URL would
    # corrupt any generated password containing `@`, `:` or `/`. Empty host means "run locally and
    # use database_url".
    database_host: str = ""
    database_port: int = 5432
    database_name: str = "tailor"
    database_user: str = "tailor"
    database_password: str = ""
    database_sslmode: str = ""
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
    # Resume header identity. The committed template ships with placeholders so the repository
    # carries nobody's real contact details; a real run supplies these through RESUME_* environment
    # variables. An empty value is omitted from the header rather than printed blank.
    resume_name: str = "Your Name"
    resume_email: str = "you@example.com"
    resume_phone: str = ""
    resume_linkedin: str = ""
    resume_github: str = ""
    resume_website: str = ""
    # Compiled resumes land here. Relative to the api working directory locally, bind-mounted in
    # Compose. Only the path relative to this root is stored on the row.
    artifacts_dir: str = "./data/artifacts"
    # Tracing is optional everywhere. Without keys, no tracing client is created and local runs and
    # CI remain independent of Langfuse availability.
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://us.cloud.langfuse.com"
    # DNS-rebinding protection stays on, so every Host and Origin the MCP endpoint should answer has
    # to be named. Comma-separated because ECS passes environment values as flat strings.
    mcp_allowed_hosts: str = "127.0.0.1:*,localhost:*"
    mcp_allowed_origins: str = "http://127.0.0.1:*,http://localhost:*"

    model_config = {"env_file": "../.env", "extra": "ignore"}

    @property
    def resolved_database_url(self) -> str | URL:
        """The engine input for both the app and Alembic.

        Returns the local `database_url` untouched unless `database_host` is set, in which case it
        builds a URL object from the discrete fields. `URL.create` escapes the password itself, which
        is the whole reason the deployed path does not go through a formatted string.
        """
        if not self.database_host:
            return self.database_url
        query = {"sslmode": self.database_sslmode} if self.database_sslmode else {}
        return URL.create(
            "postgresql+psycopg",
            username=self.database_user,
            password=self.database_password,
            host=self.database_host,
            port=self.database_port,
            database=self.database_name,
            query=query,
        )

    @staticmethod
    def _csv(value: str) -> list[str]:
        return [item.strip() for item in value.split(",") if item.strip()]

    @property
    def mcp_hosts(self) -> list[str]:
        return self._csv(self.mcp_allowed_hosts)

    @property
    def mcp_origins(self) -> list[str]:
        return self._csv(self.mcp_allowed_origins)


settings = Settings()

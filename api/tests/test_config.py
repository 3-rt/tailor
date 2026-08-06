from pathlib import Path

from sqlalchemy import URL

from app.config import Settings


def test_local_database_url_remains_the_default():
    settings = Settings(_env_file=None)
    assert str(settings.resolved_database_url) == settings.database_url


def test_discrete_rds_fields_build_an_escaped_ssl_url():
    settings = Settings(
        _env_file=None,
        database_host="db.internal",
        database_port=5432,
        database_name="tailor",
        database_user="tailor",
        # A password RDS is allowed to generate but a hand-built URL string would corrupt: the `@`
        # would end the userinfo early and the `:` and `/` would be read as port and path.
        database_password="p@ss:/word",
        database_sslmode="require",
    )
    url = settings.resolved_database_url

    assert isinstance(url, URL)
    assert url.drivername == "postgresql+psycopg"
    assert url.host == "db.internal"
    assert url.port == 5432
    assert url.database == "tailor"
    assert url.username == "tailor"
    assert url.password == "p@ss:/word"
    assert dict(url.query) == {"sslmode": "require"}


def test_sslmode_is_omitted_when_unset():
    settings = Settings(_env_file=None, database_host="db.internal")
    assert dict(settings.resolved_database_url.query) == {}


def test_mcp_allowlists_trim_blanks_and_keep_wildcard_ports():
    settings = Settings(
        _env_file=None,
        mcp_allowed_hosts="localhost:*, api.tailor.local:8000",
        mcp_allowed_origins="http://localhost:*, https://tailor.basilliu.dev",
    )
    assert settings.mcp_hosts == ["localhost:*", "api.tailor.local:8000"]
    assert settings.mcp_origins == [
        "http://localhost:*",
        "https://tailor.basilliu.dev",
    ]


def test_mcp_allowlists_drop_empty_entries():
    settings = Settings(_env_file=None, mcp_allowed_hosts=" , localhost:8000 ,, ")
    assert settings.mcp_hosts == ["localhost:8000"]


def test_alembic_env_resolves_the_deployed_database_url():
    """Guard the deployment blocker.

    `alembic/env.py` originally read `settings.database_url` directly. In production that attribute
    holds its localhost default, because the connection details arrive as discrete `DATABASE_*`
    values instead. The worker runs `alembic upgrade head` before starting, so the fallback pointed
    migrations at localhost inside the task and took the whole deployment down at boot. The test
    suite never caught it because conftest sets `sqlalchemy.url` explicitly, so the fallback is dead
    code under pytest and live code in production.
    """
    source = (Path(__file__).resolve().parents[1] / "alembic" / "env.py").read_text()

    assert "settings.resolved_database_url" in source
    assert "settings.database_url" not in source.replace(
        "settings.resolved_database_url", ""
    )

import pytest
from pydantic import ValidationError

from app.config import Settings


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    monkeypatch.delenv("PORT", raising=False)
    monkeypatch.delenv("DB_PORT", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)


def load_settings():
    # Sem o .env local, para o teste não depender da máquina.
    return Settings(_env_file=None)


def test_default_port():
    assert load_settings().database_url == "postgresql+psycopg://racing:racing@localhost:5432/racing_line"


def test_db_port_changes_the_url(monkeypatch):
    monkeypatch.setenv("DB_PORT", "5433")
    assert load_settings().database_url == "postgresql+psycopg://racing:racing@localhost:5433/racing_line"


def test_database_url_wins_over_db_port(monkeypatch):
    monkeypatch.setenv("DB_PORT", "5433")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:secret@db.example:6000/other")
    assert load_settings().database_url == "postgresql+psycopg://user:secret@db.example:6000/other"


def test_empty_values_fall_back_to_default(monkeypatch):
    # Igual ao ${DB_PORT:-5432} do docker-compose.yml, que trata vazio como ausente.
    monkeypatch.setenv("DB_PORT", "")
    monkeypatch.setenv("DATABASE_URL", "")
    assert load_settings().database_url.endswith("@localhost:5432/racing_line")


def test_reads_port_from_env_file(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("DB_PORT=5434\n", encoding="utf-8")
    assert "localhost:5434/" in Settings(_env_file=env_file).database_url


def test_page_port_is_8000_unless_the_env_file_says_otherwise(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("PORT=8001\n", encoding="utf-8")
    assert load_settings().port == 8000
    assert Settings(_env_file=env_file).port == 8001
    # É assim que chega o `make dev PORT=8002`.
    monkeypatch.setenv("PORT", "8002")
    assert Settings(_env_file=env_file).port == 8002


@pytest.mark.parametrize("port", ["0", "70000", "abc"])
def test_refuses_an_impossible_port(port, monkeypatch):
    monkeypatch.setenv("PORT", port)
    with pytest.raises(ValidationError, match="port"):
        load_settings()

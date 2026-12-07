import pytest

from app import config


def test_service_refuses_a_short_key_without_echoing_it(monkeypatch):
    monkeypatch.setenv("SERVICE_API_KEY", "hunter2-too-short")

    with pytest.raises(RuntimeError) as error:
        config._load(config.Settings)

    assert "SERVICE_API_KEY" in str(error.value)
    assert "hunter2" not in str(error.value)


def test_service_refuses_to_start_without_a_key(monkeypatch):
    monkeypatch.delenv("SERVICE_API_KEY")

    with pytest.raises(RuntimeError, match="SERVICE_API_KEY"):
        config._load(config.Settings)


def test_migrations_need_no_service_key(monkeypatch):
    monkeypatch.delenv("SERVICE_API_KEY")

    assert config._load(config.DbSettings).embedding_dim == 8


@pytest.mark.parametrize("dim", ["0", "16001", "-3"])
def test_dimension_bounds(monkeypatch, dim):
    monkeypatch.setenv("EMBEDDING_DIM", dim)

    with pytest.raises(RuntimeError, match="EMBEDDING_DIM"):
        config._load(config.DbSettings)


@pytest.mark.parametrize(
    "given, expected",
    [
        ("postgresql://u:p@h:5432/d", "postgresql+psycopg://u:p@h:5432/d"),
        ("postgres://u:p@h/d", "postgresql+psycopg://u:p@h/d"),
        ("postgresql+psycopg://u:p@h/d", "postgresql+psycopg://u:p@h/d"),
    ],
)
def test_database_url_is_normalised_to_the_psycopg_driver(given, expected):
    assert config.normalize_database_url(given) == expected

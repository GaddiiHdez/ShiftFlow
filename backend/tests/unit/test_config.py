from app.config import Settings


def test_database_url_normalization_for_railway() -> None:
    s1 = Settings(database_url="postgres://user:pass@host:5432/railway")
    assert s1.database_url == "postgresql+psycopg://user:pass@host:5432/railway"

    s2 = Settings(database_url="postgresql://user:pass@host:5432/railway")
    assert s2.database_url == "postgresql+psycopg://user:pass@host:5432/railway"

    s3 = Settings(database_url="postgresql+psycopg://user:pass@host:5432/shiftflow")
    assert s3.database_url == "postgresql+psycopg://user:pass@host:5432/shiftflow"

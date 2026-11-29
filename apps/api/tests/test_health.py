"""Health endpoint tests that need no database."""

from fastapi.testclient import TestClient

from embr_api.core.config import Settings
from embr_api.main import create_app

# Nothing listens on port 1, so the database check fails fast
NO_DATABASE = "postgresql+asyncpg://embr:embr@127.0.0.1:1/embr"


def make_client() -> TestClient:
    return TestClient(
        create_app(Settings(database_url=NO_DATABASE, environment="test", version="9.9.9"))
    )


def test_live_answers_ok_even_when_the_database_is_down() -> None:
    with make_client() as client:
        response = client.get("/v1/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_answers_503_when_the_database_is_down() -> None:
    with make_client() as client:
        response = client.get("/v1/health/ready")

    # A monitor that only reads the status code notices the database is down
    assert response.status_code == 503
    assert response.json() == {
        "status": "degraded",
        "database": "unavailable",
        "environment": "test",
        "version": "9.9.9",
    }


def test_the_old_health_route_is_gone() -> None:
    with make_client() as client:
        assert client.get("/v1/health").status_code == 404


def test_unversioned_paths_are_not_found() -> None:
    with make_client() as client:
        assert client.get("/health/live").status_code == 404
        assert client.get("/health/ready").status_code == 404

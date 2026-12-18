"""The "about you" routes against a real, throwaway Postgres: each person's answers are
saved, loaded and deleted, and nobody ever sees or deletes anyone else's."""

import asyncio
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import FakeClerk, run_sql, signed_in

URL = "/v1/me/about-you"

GOOD: dict[str, Any] = {
    "condition": "ra",
    "joints": ["knees", "hands_wrists"],
    "topics": ["research_news"],
}

# A second person, for the privacy tests
SAM = {"sub": "user_sam456", "email": "sam@example.com", "name": "Sam Example"}


def _count(database_url: str, table: str) -> int:
    count: int = asyncio.run(run_sql(database_url, f"SELECT count(*) FROM {table}"))[0][0]  # noqa: S608
    return count


def _save(client: TestClient, headers: dict[str, str], **changes: Any) -> dict[str, Any]:
    response = client.put(URL, json={**GOOD, **changes}, headers=headers)
    assert response.status_code == 200
    saved: dict[str, Any] = response.json()
    return saved


def test_nothing_saved_answers_null(
    client: TestClient, fake_clerk: FakeClerk, database_url: str
) -> None:
    response = client.get(URL, headers=signed_in(fake_clerk))

    assert response.status_code == 200
    assert response.json() is None
    # Only reads: loading never saves someone new
    assert _count(database_url, "users") == 0


def test_saving_answers_sends_them_back_in_order(
    client: TestClient, fake_clerk: FakeClerk, database_url: str
) -> None:
    response = client.put(URL, json=GOOD, headers=signed_in(fake_clerk))

    assert response.status_code == 200
    body = response.json()
    assert body["condition"] == "ra"
    assert body["joints"] == ["hands_wrists", "knees"]
    assert body["topics"] == ["research_news"]
    assert "updated_at" in body
    assert _count(database_url, "about_you") == 1


def test_saving_again_replaces_the_answers(
    client: TestClient, fake_clerk: FakeClerk, database_url: str
) -> None:
    first = _save(client, signed_in(fake_clerk))

    again = _save(client, signed_in(fake_clerk), condition="oa", joints=[], topics=["sleep_energy"])

    assert (again["condition"], again["joints"], again["topics"]) == ("oa", [], ["sleep_energy"])
    assert again["updated_at"] > first["updated_at"]
    assert _count(database_url, "about_you") == 1


def test_saved_answers_load_back(client: TestClient, fake_clerk: FakeClerk) -> None:
    saved = _save(client, signed_in(fake_clerk))

    response = client.get(URL, headers=signed_in(fake_clerk))

    assert response.status_code == 200
    assert response.json() == saved


def test_saving_works_before_me_has_run(
    client: TestClient, fake_clerk: FakeClerk, database_url: str
) -> None:
    # /v1/me runs in the background, so a quick first save can arrive before it
    _save(client, signed_in(fake_clerk))

    assert _count(database_url, "users") == 1


def test_deleting_removes_the_answers_and_is_safe_to_repeat(
    client: TestClient, fake_clerk: FakeClerk
) -> None:
    _save(client, signed_in(fake_clerk))

    first = client.delete(URL, headers=signed_in(fake_clerk))
    second = client.delete(URL, headers=signed_in(fake_clerk))

    assert (first.status_code, second.status_code) == (204, 204)
    assert client.get(URL, headers=signed_in(fake_clerk)).json() is None


def test_deleting_never_saves_someone_new(
    client: TestClient, fake_clerk: FakeClerk, database_url: str
) -> None:
    response = client.delete(URL, headers=signed_in(fake_clerk))

    assert response.status_code == 204
    assert _count(database_url, "users") == 0


def test_people_only_see_and_delete_their_own_answers(
    client: TestClient, fake_clerk: FakeClerk
) -> None:
    mine = _save(client, signed_in(fake_clerk))

    # Sam has saved nothing, so sees nothing of mine
    assert client.get(URL, headers=signed_in(fake_clerk, **SAM)).json() is None
    # Sam saving and deleting only touches Sam's own answers
    _save(client, signed_in(fake_clerk, **SAM), condition="oa")
    client.delete(URL, headers=signed_in(fake_clerk, **SAM))

    assert client.get(URL, headers=signed_in(fake_clerk)).json() == mine


@pytest.mark.parametrize("method", ["get", "put", "delete"])
def test_every_route_needs_sign_in(
    client: TestClient, fake_clerk: FakeClerk, database_url: str, method: str
) -> None:
    forger = FakeClerk()
    body = GOOD if method == "put" else None

    no_token = client.request(method, URL, json=body)
    forged = client.request(
        method, URL, json=body, headers={"Authorization": f"Bearer {forger.token()}"}
    )

    assert (no_token.status_code, forged.status_code) == (401, 401)
    assert _count(database_url, "users") == 0


def test_a_refused_save_never_repeats_what_was_sent(
    client: TestClient, fake_clerk: FakeClerk, database_url: str
) -> None:
    # Answers are health details, so a refusal says which rule broke, not what was sent
    response = client.put(
        URL,
        json={**GOOD, "condition": "psoriatic arthritis", "joints": ["knees", "knees"]},
        headers=signed_in(fake_clerk),
    )

    assert response.status_code == 422
    assert {tuple(problem["loc"]) for problem in response.json()["detail"]} == {
        ("body", "condition"),
        ("body", "joints"),
    }
    assert "psoriatic" not in response.text
    assert "knees" not in response.text
    assert _count(database_url, "about_you") == 0

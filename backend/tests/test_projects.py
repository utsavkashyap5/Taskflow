"""Comprehensive API tests for Project Management endpoints."""

import uuid

from fastapi.testclient import TestClient

REGISTER_URL = "/api/v1/auth/register"
LOGIN_URL = "/api/v1/auth/login"
PROJECTS_URL = "/api/v1/projects"


def _register_and_login(
    client: TestClient,
    *,
    name: str,
    email: str,
    password: str = "StrongPass123!",
) -> tuple[dict, dict[str, str]]:
    """Register a user, log in, and return (user_json, auth_headers)."""
    reg_resp = client.post(
        REGISTER_URL,
        json={"name": name, "email": email, "password": password},
    )
    assert reg_resp.status_code == 201
    login_resp = client.post(
        LOGIN_URL,
        json={"email": email, "password": password},
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]
    return reg_resp.json(), {"Authorization": f"Bearer {token}"}


def _create_project(
    client: TestClient,
    headers: dict[str, str],
    *,
    name: str = "TaskFlow",
    description: str | None = "Project description",
) -> dict:
    payload: dict[str, str | None] = {"name": name}
    if description is not None:
        payload["description"] = description
    resp = client.post(PROJECTS_URL, json=payload, headers=headers)
    assert resp.status_code == 201
    return resp.json()


# ---------------------------------------------------------------------------
# 1. Project Creation
# ---------------------------------------------------------------------------


def test_create_project_success(client: TestClient) -> None:
    """Authenticated user can create a project and becomes its owner."""
    owner, headers = _register_and_login(
        client, name="Owner", email="owner@example.com"
    )

    resp = client.post(
        PROJECTS_URL,
        json={"name": "Alpha", "description": "First project"},
        headers=headers,
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["name"] == "Alpha"
    assert body["description"] == "First project"
    assert body["owner_id"] == owner["id"]
    assert "id" in body


def test_create_project_validation_errors(client: TestClient) -> None:
    """Blank or missing project name returns 422."""
    _, headers = _register_and_login(client, name="Owner", email="owner@example.com")

    assert client.post(PROJECTS_URL, json={}, headers=headers).status_code == 422
    assert (
        client.post(PROJECTS_URL, json={"name": "   "}, headers=headers).status_code
        == 422
    )


# ---------------------------------------------------------------------------
# 2. Project Listing & Pagination
# ---------------------------------------------------------------------------


def test_list_projects_returns_owned_and_member_only(client: TestClient) -> None:
    """Listing returns owned and member projects, excluding unrelated ones."""
    _, owner_headers = _register_and_login(
        client, name="Owner", email="owner@example.com"
    )
    member, member_headers = _register_and_login(
        client, name="Member", email="member@example.com"
    )
    _, outsider_headers = _register_and_login(
        client, name="Outsider", email="outsider@example.com"
    )

    shared_proj = _create_project(client, owner_headers, name="Shared")
    _create_project(client, owner_headers, name="Private Owner")
    member_own = _create_project(client, member_headers, name="Member Own")
    _create_project(client, outsider_headers, name="Outsider Only")

    add_resp = client.post(
        f"{PROJECTS_URL}/{shared_proj['id']}/members",
        json={"email": member["email"]},
        headers=owner_headers,
    )
    assert add_resp.status_code == 201

    resp = client.get(PROJECTS_URL, headers=member_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 2
    returned_ids = {item["id"] for item in body["items"]}
    assert returned_ids == {shared_proj["id"], member_own["id"]}


def test_list_projects_pagination(client: TestClient) -> None:
    """Pagination parameters skip and limit slice results accurately."""
    _, headers = _register_and_login(client, name="Owner", email="owner@example.com")
    for idx in range(5):
        _create_project(client, headers, name=f"Project {idx}")

    page1 = client.get(f"{PROJECTS_URL}?skip=0&limit=2", headers=headers)
    page2 = client.get(f"{PROJECTS_URL}?skip=2&limit=2", headers=headers)
    page3 = client.get(f"{PROJECTS_URL}?skip=4&limit=2", headers=headers)

    assert page1.status_code == 200
    assert page1.json()["total"] == 5
    assert len(page1.json()["items"]) == 2
    assert len(page2.json()["items"]) == 2
    assert len(page3.json()["items"]) == 1

    all_ids = (
        [p["id"] for p in page1.json()["items"]]
        + [p["id"] for p in page2.json()["items"]]
        + [p["id"] for p in page3.json()["items"]]
    )
    assert len(set(all_ids)) == 5


# ---------------------------------------------------------------------------
# 3. Project Visibility (GET /{project_id})
# ---------------------------------------------------------------------------


def test_get_project_visibility(client: TestClient) -> None:
    """Owner and explicit member can view; non-member receives 403."""
    _, owner_headers = _register_and_login(
        client, name="Owner", email="owner@example.com"
    )
    member, member_headers = _register_and_login(
        client, name="Member", email="member@example.com"
    )
    _, outsider_headers = _register_and_login(
        client, name="Outsider", email="outsider@example.com"
    )

    project = _create_project(client, owner_headers, name="Visible")
    client.post(
        f"{PROJECTS_URL}/{project['id']}/members",
        json={"email": member["email"]},
        headers=owner_headers,
    )

    owner_resp = client.get(
        f"{PROJECTS_URL}/{project['id']}", headers=owner_headers
    )
    assert owner_resp.status_code == 200
    assert len(owner_resp.json()["members"]) == 1

    member_resp = client.get(
        f"{PROJECTS_URL}/{project['id']}", headers=member_headers
    )
    assert member_resp.status_code == 200

    outsider_resp = client.get(
        f"{PROJECTS_URL}/{project['id']}", headers=outsider_headers
    )
    assert outsider_resp.status_code == 403


# ---------------------------------------------------------------------------
# 4. Project Update (PATCH /{project_id})
# ---------------------------------------------------------------------------


def test_update_project_by_owner(client: TestClient) -> None:
    """Owner can partially update project name or description."""
    _, owner_headers = _register_and_login(
        client, name="Owner", email="owner@example.com"
    )
    project = _create_project(
        client, owner_headers, name="Original", description="Desc"
    )

    resp = client.patch(
        f"{PROJECTS_URL}/{project['id']}",
        json={"name": "Renamed"},
        headers=owner_headers,
    )
    assert resp.status_code == 200
    assert resp.json()["name"] == "Renamed"
    assert resp.json()["description"] == "Desc"


def test_update_project_cannot_change_owner_or_set_null_name(
    client: TestClient,
) -> None:
    """Attempting to pass owner_id or null/blank name returns 422."""
    _, owner_headers = _register_and_login(
        client, name="Owner", email="owner@example.com"
    )
    other, _ = _register_and_login(client, name="Other", email="other@example.com")
    project = _create_project(client, owner_headers, name="Original")

    assert (
        client.patch(
            f"{PROJECTS_URL}/{project['id']}",
            json={"owner_id": other["id"]},
            headers=owner_headers,
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"{PROJECTS_URL}/{project['id']}",
            json={"name": None},
            headers=owner_headers,
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"{PROJECTS_URL}/{project['id']}",
            json={"name": "   "},
            headers=owner_headers,
        ).status_code
        == 422
    )


def test_update_project_by_non_owner_denied(client: TestClient) -> None:
    """Explicit member and non-member cannot update the project."""
    _, owner_headers = _register_and_login(
        client, name="Owner", email="owner@example.com"
    )
    member, member_headers = _register_and_login(
        client, name="Member", email="member@example.com"
    )
    _, outsider_headers = _register_and_login(
        client, name="Outsider", email="outsider@example.com"
    )
    project = _create_project(client, owner_headers, name="Locked")
    client.post(
        f"{PROJECTS_URL}/{project['id']}/members",
        json={"email": member["email"]},
        headers=owner_headers,
    )

    for headers in (member_headers, outsider_headers):
        resp = client.patch(
            f"{PROJECTS_URL}/{project['id']}",
            json={"name": "Hacked"},
            headers=headers,
        )
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# 5. Project Deletion (DELETE /{project_id})
# ---------------------------------------------------------------------------


def test_delete_project_by_owner(client: TestClient) -> None:
    """Owner can delete a project and it is no longer retrievable."""
    _, owner_headers = _register_and_login(
        client, name="Owner", email="owner@example.com"
    )
    project = _create_project(client, owner_headers, name="ToDelete")

    del_resp = client.delete(
        f"{PROJECTS_URL}/{project['id']}", headers=owner_headers
    )
    assert del_resp.status_code == 204

    get_resp = client.get(
        f"{PROJECTS_URL}/{project['id']}", headers=owner_headers
    )
    assert get_resp.status_code == 404


def test_delete_project_by_non_owner_denied(client: TestClient) -> None:
    """Explicit member and non-member cannot delete a project."""
    _, owner_headers = _register_and_login(
        client, name="Owner", email="owner@example.com"
    )
    member, member_headers = _register_and_login(
        client, name="Member", email="member@example.com"
    )
    _, outsider_headers = _register_and_login(
        client, name="Outsider", email="outsider@example.com"
    )
    project = _create_project(client, owner_headers, name="Protected")
    client.post(
        f"{PROJECTS_URL}/{project['id']}/members",
        json={"email": member["email"]},
        headers=owner_headers,
    )

    for headers in (member_headers, outsider_headers):
        resp = client.delete(f"{PROJECTS_URL}/{project['id']}", headers=headers)
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# 6. Project Members (POST & DELETE)
# ---------------------------------------------------------------------------


def test_add_member_success_and_error_cases(client: TestClient) -> None:
    """Owner can add member; duplicate, owner, nonexistent user, and non-owner fail."""
    owner, owner_headers = _register_and_login(
        client, name="Owner", email="owner@example.com"
    )
    member, member_headers = _register_and_login(
        client, name="Member", email="member@example.com"
    )
    project = _create_project(client, owner_headers, name="Team")

    # Non-owner cannot add
    non_owner_resp = client.post(
        f"{PROJECTS_URL}/{project['id']}/members",
        json={"email": owner["email"]},
        headers=member_headers,
    )
    assert non_owner_resp.status_code == 403

    # Owner cannot add self
    self_resp = client.post(
        f"{PROJECTS_URL}/{project['id']}/members",
        json={"email": owner["email"]},
        headers=owner_headers,
    )
    assert self_resp.status_code == 409

    # Nonexistent user -> 404
    missing_resp = client.post(
        f"{PROJECTS_URL}/{project['id']}/members",
        json={"email": "nobody@example.com"},
        headers=owner_headers,
    )
    assert missing_resp.status_code == 404

    # Add valid member -> 201
    add_resp = client.post(
        f"{PROJECTS_URL}/{project['id']}/members",
        json={"email": member["email"]},
        headers=owner_headers,
    )
    assert add_resp.status_code == 201
    assert add_resp.json()["user_id"] == member["id"]
    assert add_resp.json()["user_email"] == member["email"]

    # Duplicate member -> 409
    dup_resp = client.post(
        f"{PROJECTS_URL}/{project['id']}/members",
        json={"email": member["email"]},
        headers=owner_headers,
    )
    assert dup_resp.status_code == 409


def test_remove_member_success_and_error_cases(client: TestClient) -> None:
    """Owner can remove member; removing owner or nonexistent membership fails."""
    owner, owner_headers = _register_and_login(
        client, name="Owner", email="owner@example.com"
    )
    member, member_headers = _register_and_login(
        client, name="Member", email="member@example.com"
    )
    project = _create_project(client, owner_headers, name="Team")
    client.post(
        f"{PROJECTS_URL}/{project['id']}/members",
        json={"email": member["email"]},
        headers=owner_headers,
    )

    # Non-owner cannot remove -> 403
    assert (
        client.delete(
            f"{PROJECTS_URL}/{project['id']}/members/{member['id']}",
            headers=member_headers,
        ).status_code
        == 403
    )

    # Cannot remove owner -> 400
    assert (
        client.delete(
            f"{PROJECTS_URL}/{project['id']}/members/{owner['id']}",
            headers=owner_headers,
        ).status_code
        == 400
    )

    # Remove valid member -> 204
    assert (
        client.delete(
            f"{PROJECTS_URL}/{project['id']}/members/{member['id']}",
            headers=owner_headers,
        ).status_code
        == 204
    )

    # Removing again -> 404
    assert (
        client.delete(
            f"{PROJECTS_URL}/{project['id']}/members/{member['id']}",
            headers=owner_headers,
        ).status_code
        == 404
    )


# ---------------------------------------------------------------------------
# 7. Auth, Invalid UUID, and Nonexistent Project
# ---------------------------------------------------------------------------


def test_projects_require_authentication(client: TestClient) -> None:
    """All project endpoints reject unauthenticated requests."""
    fake_id = uuid.uuid4()
    assert client.post(PROJECTS_URL, json={"name": "X"}).status_code == 403
    assert client.get(PROJECTS_URL).status_code == 403
    assert client.get(f"{PROJECTS_URL}/{fake_id}").status_code == 403
    assert (
        client.patch(f"{PROJECTS_URL}/{fake_id}", json={"name": "Y"}).status_code
        == 403
    )
    assert client.delete(f"{PROJECTS_URL}/{fake_id}").status_code == 403
    assert (
        client.post(
            f"{PROJECTS_URL}/{fake_id}/members",
            json={"email": "a@example.com"},
        ).status_code
        == 403
    )
    assert (
        client.delete(f"{PROJECTS_URL}/{fake_id}/members/{fake_id}").status_code
        == 403
    )


def test_invalid_uuid_and_nonexistent_project(client: TestClient) -> None:
    """Invalid UUID returns 422; nonexistent project UUID returns 404."""
    _, headers = _register_and_login(client, name="Owner", email="owner@example.com")
    missing_id = uuid.uuid4()

    assert client.get(f"{PROJECTS_URL}/not-a-uuid", headers=headers).status_code == 422
    assert client.get(f"{PROJECTS_URL}/{missing_id}", headers=headers).status_code == 404
    assert (
        client.patch(
            f"{PROJECTS_URL}/{missing_id}",
            json={"name": "Nope"},
            headers=headers,
        ).status_code
        == 404
    )
    assert (
        client.delete(f"{PROJECTS_URL}/{missing_id}", headers=headers).status_code
        == 404
    )

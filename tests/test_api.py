from conftest import api_token, login, new_post
from app import repositories as repo, services


def _approved_post(app, author="alice"):
    with app.app_context():
        a = repo.get_user_by_username(author)
        pid = repo.create_post(a["id"], 1, "Публикация API", "Достаточно длинный текст публикации.")
        services.moderate_post(repo.get_post(pid), repo.get_user_by_username("moder"), "approved")
    return pid


def test_token_issue_and_invalid_credentials(client):
    ok = client.post("/api/token", json={"username": "alice", "password": "Alice12345"})
    assert ok.status_code == 200 and ok.get_json()["token_type"] == "Bearer"
    bad = client.post("/api/token", json={"username": "alice", "password": "nope"})
    assert bad.status_code == 401 and bad.get_json()["error"]["code"] == "invalid_credentials"


def test_public_list_contains_only_approved(client, app):
    _approved_post(app)
    with app.app_context():
        repo.create_post(4, 1, "Скрытая запись", "x" * 30)
    data = client.get("/api/posts").get_json()
    assert data["total"] == 1 and data["items"][0]["title"] == "Публикация API"
    assert "body" not in data["items"][0]


def test_create_post_requires_token(client):
    r = client.post("/api/posts", json={"title": "Заголовок", "body": "x" * 30, "category_id": 1})
    assert r.status_code == 401


def test_create_post_ok_and_validation(client):
    h = api_token(client, "alice")
    r = client.post("/api/posts", json={"title": "Заголовок API", "body": "x" * 30, "category_id": 1}, headers=h)
    assert r.status_code == 201 and r.get_json()["status"] == "pending"
    assert r.headers["Location"] == f"/api/posts/{r.get_json()['id']}"
    bad = client.post("/api/posts", json={"title": "a", "body": "b", "category_id": 77}, headers=h)
    assert bad.status_code == 422 and set(bad.get_json()["error"]["details"]) == {"title", "body", "category_id"}


def test_pending_post_visible_only_to_owner_via_api(client):
    h_alice = api_token(client, "alice")
    pid = client.post("/api/posts", json={"title": "Заголовок API", "body": "x" * 30, "category_id": 1},
                      headers=h_alice).get_json()["id"]
    assert client.get(f"/api/posts/{pid}").status_code == 404
    assert client.get(f"/api/posts/{pid}", headers=h_alice).status_code == 200
    assert client.get(f"/api/posts/{pid}", headers=api_token(client, "bob")).status_code == 404


def test_moderation_endpoints_require_moderator(client):
    assert client.get("/api/moderation/queue").status_code == 401
    assert client.get("/api/moderation/queue", headers=api_token(client, "alice")).status_code == 403
    assert client.get("/api/moderation/queue", headers=api_token(client, "moder")).status_code == 200


def test_api_moderation_decision_flow(client):
    pid = client.post("/api/posts", json={"title": "Заголовок API", "body": "x" * 30, "category_id": 1},
                      headers=api_token(client, "alice")).get_json()["id"]
    h = api_token(client, "moder")
    r = client.post(f"/api/moderation/posts/{pid}/decision", json={"decision": "rejected"}, headers=h)
    assert r.status_code == 400 and r.get_json()["error"]["code"] == "reason_required"
    r = client.post(f"/api/moderation/posts/{pid}/decision",
                    json={"decision": "approved"}, headers=h)
    assert r.status_code == 200 and r.get_json()["status"] == "approved"
    stats = client.get("/api/moderation/stats", headers=h).get_json()
    assert stats["posts_by_status"]["approved"] == 1 and stats["decisions_by_moderator"] == {"moder": 1}


def test_api_report_and_duplicate(client, app):
    pid = _approved_post(app)
    h = api_token(client, "bob")
    r = client.post(f"/api/posts/{pid}/reports", json={"reason_code": "spam"}, headers=h)
    assert r.status_code == 201
    r2 = client.post(f"/api/posts/{pid}/reports", json={"reason_code": "spam"}, headers=h)
    assert r2.status_code == 409 and r2.get_json()["error"]["code"] == "duplicate_report"


def test_api_delete_only_own(client, app):
    pid = _approved_post(app)
    assert client.delete(f"/api/posts/{pid}", headers=api_token(client, "bob")).status_code == 403
    assert client.delete(f"/api/posts/{pid}", headers=api_token(client, "alice")).status_code == 204
    assert client.get(f"/api/posts/{pid}").status_code == 404


def test_revoked_and_blocked_token_rejected(client, app):
    h = api_token(client, "alice")
    assert client.delete("/api/token", headers=h).status_code == 204
    assert client.get("/api/moderation/queue", headers=h).status_code == 401
    h = api_token(client, "bob")
    with app.app_context():
        repo.set_user_active(5, False)
    assert client.post("/api/posts", json={}, headers=h).status_code == 401


def test_api_errors_are_json(client):
    r = client.get("/api/unknown")
    assert r.status_code == 404 and r.is_json and r.get_json()["error"]["code"] == "not_found"
    r = client.post("/api/token", data="not json", content_type="text/plain")
    assert r.status_code == 400 and r.get_json()["error"]["code"] == "invalid_json"

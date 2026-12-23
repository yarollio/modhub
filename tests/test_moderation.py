import pytest

from conftest import csrf, login, new_post
from app import repositories as repo, services


def _pending(client, who="alice"):
    login(client, who)
    new_post(client)
    client.post("/logout", data={"csrf_token": csrf(client, "/")})


def _decide(client, post_id, decision, reason=""):
    return client.post(f"/moderation/posts/{post_id}",
                       data={"decision": decision, "reason": reason,
                             "csrf_token": csrf(client, f"/moderation/posts/{post_id}")})


def test_regular_user_has_no_access_to_moderation(client):
    login(client, "alice")
    assert client.get("/moderation/").status_code == 403
    assert client.get("/moderation/reports").status_code == 403
    assert client.get("/admin/").status_code == 403


def test_anonymous_redirected_from_moderation(client):
    assert client.get("/moderation/").status_code == 302


def test_moderator_approves_and_post_appears_in_feed(client, app):
    _pending(client)
    login(client, "moder")
    assert _decide(client, 1, "approved").status_code == 302
    client.post("/logout", data={"csrf_token": csrf(client, "/")})
    assert "Тестовая публикация" in client.get("/").get_data(as_text=True)
    with app.app_context():
        decisions = repo.list_decisions_for_post(1)
        assert len(decisions) == 1 and decisions[0]["moderator_name"] == "moder"
        assert repo.get_post(1)["published_at"] is not None


def test_reject_requires_reason(client, app):
    _pending(client)
    login(client, "moder")
    r = _decide(client, 1, "rejected", "")
    assert r.status_code == 400 and "Укажите причину" in r.get_data(as_text=True)
    assert _decide(client, 1, "rejected", "Нарушение правил площадки").status_code == 302
    with app.app_context():
        assert repo.get_post(1)["status"] == "rejected"


def test_author_sees_rejection_reason(client):
    _pending(client)
    login(client, "moder")
    _decide(client, 1, "rejected", "Нарушение правил площадки")
    client.post("/logout", data={"csrf_token": csrf(client, "/")})
    login(client, "alice")
    assert "Нарушение правил площадки" in client.get("/my/posts").get_data(as_text=True)


def test_moderator_cannot_moderate_own_post(client, app):
    _pending(client, "moder")      # пост создан модератором
    login(client, "moder")
    r = _decide(client, 1, "approved")
    assert r.status_code == 403
    with app.app_context():
        assert repo.get_post(1)["status"] == "pending"


def test_invalid_state_transition(app):
    with app.app_context():
        alice = repo.get_user_by_username("alice")
        moder = repo.get_user_by_username("moder")
        pid = repo.create_post(alice["id"], 1, "Заголовок", "x" * 30)
        with pytest.raises(services.ServiceError) as exc:
            services.moderate_post(repo.get_post(pid), moder, "removed", "причина")
        assert exc.value.code == "invalid_state"


def test_report_flow_remove_post(client, app):
    _pending(client)
    login(client, "moder")
    _decide(client, 1, "approved")
    client.post("/logout", data={"csrf_token": csrf(client, "/")})
    login(client, "bob")
    r = client.post("/posts/1/report", data={"reason_code": "spam", "details": "реклама",
                                              "csrf_token": csrf(client, "/posts/1")})
    assert r.status_code == 302
    client.post("/logout", data={"csrf_token": csrf(client, "/")})
    login(client, "moder2")
    assert "Тестовая публикация" in client.get("/moderation/reports").get_data(as_text=True)
    r = client.post("/moderation/reports/1", data={"action": "remove", "note": "Спам подтверждён",
                    "csrf_token": csrf(client, "/moderation/reports")})
    assert r.status_code == 302
    with app.app_context():
        assert repo.get_post(1)["status"] == "removed"
        assert repo.get_report(1)["status"] == "resolved"
        assert repo.list_decisions_for_post(1)[0]["decision"] == "removed"


def test_duplicate_and_own_report_forbidden(client, app):
    with app.app_context():
        alice = repo.get_user_by_username("alice")
        bob = repo.get_user_by_username("bob")
        moder = repo.get_user_by_username("moder")
        pid = repo.create_post(alice["id"], 1, "Заголовок", "x" * 30)
        services.moderate_post(repo.get_post(pid), moder, "approved")
        services.file_report(repo.get_post(pid), bob, "spam", "")
        with pytest.raises(services.ServiceError) as dup:
            services.file_report(repo.get_post(pid), bob, "spam", "")
        assert dup.value.code == "duplicate_report"
        with pytest.raises(services.ServiceError) as own:
            services.file_report(repo.get_post(pid), alice, "spam", "")
        assert own.value.code == "own_post"


def test_report_form_validation(client, app):
    with app.app_context():
        pid = repo.create_post(repo.get_user_by_username("alice")["id"], 1, "Заголовок", "x" * 30)
        services.moderate_post(repo.get_post(pid), repo.get_user_by_username("moder"), "approved")
    login(client, "bob")
    r = client.post("/posts/1/report", data={"reason_code": "nonsense", "csrf_token": csrf(client, "/posts/1")})
    assert r.status_code == 400 and "Выберите причину" in r.get_data(as_text=True)

from conftest import csrf, login
from app import repositories as repo


def test_admin_changes_role(client, app):
    login(client, "admin")
    uid = 4
    r = client.post(f"/admin/users/{uid}/role", data={"role": "moderator",
                    "csrf_token": csrf(client, "/admin/users")})
    assert r.status_code == 302
    with app.app_context():
        assert repo.get_user(uid)["role"] == "moderator"


def test_admin_cannot_change_own_role_or_block_self(client, app):
    login(client, "admin")
    token = csrf(client, "/admin/users")
    assert client.post("/admin/users/1/role", data={"role": "user", "csrf_token": token}).status_code == 403
    assert client.post("/admin/users/1/toggle", data={"csrf_token": token}).status_code == 403


def test_blocked_user_session_is_terminated(client, app):
    other = app.test_client()
    login(other, "alice")
    assert other.get("/my/posts").status_code == 200
    login(client, "admin")
    client.post("/admin/users/4/toggle", data={"csrf_token": csrf(client, "/admin/users")})
    assert other.get("/my/posts").status_code == 302   # сессия сброшена


def test_moderator_cannot_open_admin_pages(client):
    login(client, "moder")
    assert client.get("/admin/users").status_code == 403


def test_category_crud_and_protection(client, app):
    login(client, "admin")
    token = csrf(client, "/admin/categories")
    assert client.post("/admin/categories", data={"name": "Спорт", "description": "", "csrf_token": token}).status_code == 302
    r = client.post("/admin/categories", data={"name": "спорт", "description": "", "csrf_token": token})
    assert r.status_code == 400 and "уже существует" in r.get_data(as_text=True)
    with app.app_context():
        cid = repo.get_category_by_name("Спорт")["id"]
    client.post(f"/admin/categories/{cid}/edit", data={"name": "Спорт и здоровье", "description": "d", "csrf_token": token})
    with app.app_context():
        assert repo.get_category(cid)["name"] == "Спорт и здоровье"
        repo.create_post(4, 1, "Заголовок", "x" * 30)
    # категория с постами не удаляется
    client.post("/admin/categories/1/delete", data={"csrf_token": token})
    with app.app_context():
        assert repo.get_category(1) is not None
    client.post(f"/admin/categories/{cid}/delete", data={"csrf_token": token})
    with app.app_context():
        assert repo.get_category(cid) is None


def test_error_pages_and_security_headers(client):
    r = client.get("/no/such/page")
    assert r.status_code == 404 and "не найдены" in r.get_data(as_text=True)
    assert r.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'self'" in r.headers["Content-Security-Policy"]


def test_upload_too_large(client, app):
    app.config["MAX_CONTENT_LENGTH"] = 1000
    login(client, "alice")
    from io import BytesIO
    r = client.post("/posts/new", data={"title": "x", "image": (BytesIO(b"0" * 5000), "a.png"),
                    "csrf_token": csrf(client, "/posts/new")}, content_type="multipart/form-data")
    assert r.status_code == 413

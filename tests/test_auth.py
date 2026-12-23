from conftest import csrf, login
from app import repositories as repo


def test_register_creates_user_and_logs_in(client, app):
    r = client.post("/register", data={"username": "newuser", "email": "n@example.com",
                                       "password": "Passw0rd1", "password2": "Passw0rd1",
                                       "csrf_token": csrf(client, "/register")})
    assert r.status_code == 302
    with app.app_context():
        user = repo.get_user_by_username("newuser")
        assert user["role"] == "user"
        assert user["password_hash"] != "Passw0rd1"          # пароль хранится только в виде хэша
    assert client.get("/my/posts").status_code == 200


def test_register_validation_errors(client):
    r = client.post("/register", data={"username": "a!", "email": "bad", "password": "123",
                                       "password2": "456", "csrf_token": csrf(client, "/register")})
    html = r.get_data(as_text=True)
    assert r.status_code == 400
    assert "латиница" in html and "корректный адрес" in html and "минимум 8" in html


def test_register_duplicate_username(client):
    r = client.post("/register", data={"username": "ALICE", "email": "x@example.com",
                                       "password": "Passw0rd1", "password2": "Passw0rd1",
                                       "csrf_token": csrf(client, "/register")})
    assert r.status_code == 400 and "уже занято" in r.get_data(as_text=True)


def test_login_wrong_password(client):
    r = client.post("/login", data={"username": "alice", "password": "wrong",
                                    "csrf_token": csrf(client)})
    assert r.status_code == 401 and "Неверное имя" in r.get_data(as_text=True)


def test_login_blocked_user(client, app):
    with app.app_context():
        repo.set_user_active(repo.get_user_by_username("alice")["id"], False)
    r = login(client, "alice")
    assert r.status_code == 401 and "заблокирована" in r.get_data(as_text=True)


def test_logout_requires_post_and_clears_session(client):
    login(client, "alice")
    assert client.get("/logout").status_code == 405
    client.post("/logout", data={"csrf_token": csrf(client, "/")})
    assert client.get("/my/posts").status_code == 302


def test_open_redirect_is_blocked(client):
    token = csrf(client)
    r = client.post("/login", data={"username": "alice", "password": "Alice12345",
                                    "csrf_token": token, "next": "https://evil.example/"})
    assert r.headers["Location"] == "/"


def test_post_without_csrf_token_rejected(client):
    login(client, "alice")
    r = client.post("/posts/new", data={"title": "x"})
    assert r.status_code == 400

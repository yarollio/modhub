import re
from io import BytesIO

import pytest
from PIL import Image
from werkzeug.security import generate_password_hash

from app import create_app, db, repositories as repo


@pytest.fixture()
def app(tmp_path):
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-secret",
        "DATABASE": str(tmp_path / "test.sqlite3"),
        "UPLOAD_FOLDER": str(tmp_path / "uploads"),
    })
    with app.app_context():
        db.init_db()
        for name, role in (("admin", "admin"), ("moder", "moderator"), ("moder2", "moderator"),
                           ("alice", "user"), ("bob", "user")):
            repo.create_user(name, f"{name}@example.com",
                             generate_password_hash(f"{name.capitalize()}12345"), role)
        repo.create_category("Новости", "")
        repo.create_category("Учёба", "")
    return app


@pytest.fixture()
def client(app):
    return app.test_client()


def csrf(client, url="/login"):
    html = client.get(url).get_data(as_text=True)
    return re.search(r'name="csrf_token" value="([0-9a-f]+)"', html).group(1)


def login(client, name):
    token = csrf(client)
    return client.post("/login", data={"username": name, "password": f"{name.capitalize()}12345",
                                       "csrf_token": token})


def make_png(size=(200, 150), fmt="PNG", color=(10, 120, 200)):
    buf = BytesIO()
    Image.new("RGB", size, color).save(buf, fmt)
    buf.seek(0)
    return buf


def new_post(client, title="Тестовая публикация", body="Достаточно длинный текст публикации для проверки.",
             category_id=1, image=None, url="/posts/new"):
    data = {"title": title, "body": body, "category_id": str(category_id),
            "csrf_token": csrf(client, url)}
    if image is not None:
        data["image"] = (image, "pic.png")
    return client.post(url, data=data, content_type="multipart/form-data")


def api_token(client, name):
    r = client.post("/api/token", json={"username": name, "password": f"{name.capitalize()}12345"})
    return {"Authorization": "Bearer " + r.get_json()["token"]}

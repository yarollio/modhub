from io import BytesIO

from conftest import csrf, login, make_png, new_post
from app import repositories as repo


def test_create_post_goes_to_moderation(client, app):
    login(client, "alice")
    r = new_post(client)
    assert r.status_code == 302
    with app.app_context():
        post = repo.get_post(1)
        assert post["status"] == "pending" and post["author_name"] == "alice"
    assert "Тестовая публикация" not in client.get("/").get_data(as_text=True)  # в ленте не видна


def test_create_post_validation(client):
    login(client, "alice")
    r = new_post(client, title="abc", body="коротко", category_id=999)
    html = r.get_data(as_text=True)
    assert r.status_code == 400
    assert "Заголовок" in html and "Текст публикации" in html and "Выберите категорию" in html


def test_anonymous_cannot_create_post(client):
    r = client.get("/posts/new")
    assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_image_upload_is_reencoded_and_resized(client, app):
    login(client, "alice")
    new_post(client, image=make_png(size=(3000, 2000)))
    with app.app_context():
        name = repo.get_post(1)["image_filename"]
    from PIL import Image
    from pathlib import Path
    path = Path(app.config["UPLOAD_FOLDER"]) / name
    with Image.open(path) as img:
        assert img.format == "JPEG" and max(img.size) == 1280
    assert (Path(app.config["UPLOAD_FOLDER"]) / "thumbs" / name).exists()


def test_fake_image_rejected(client):
    login(client, "alice")
    r = new_post(client, image=BytesIO(b"<?php echo 'not an image'; ?>"))
    assert r.status_code == 400 and "не является корректным изображением" in r.get_data(as_text=True)


def test_exif_is_stripped(client, app):
    from PIL import Image
    buf = BytesIO()
    img = Image.new("RGB", (300, 300), "red")
    exif = Image.Exif()
    exif[0x010F] = "SecretCameraMaker"
    img.save(buf, "JPEG", exif=exif)
    buf.seek(0)
    login(client, "alice")
    new_post(client, image=buf)
    from pathlib import Path
    with app.app_context():
        name = repo.get_post(1)["image_filename"]
    with Image.open(Path(app.config["UPLOAD_FOLDER"]) / name) as out:
        assert not out.getexif()


def test_edit_returns_post_to_pending(client, app):
    login(client, "alice")
    new_post(client)
    with app.app_context():
        moder = repo.get_user_by_username("moder")
        from app import services
        services.moderate_post(repo.get_post(1), moder, "approved")
    token = csrf(client, "/posts/1/edit")
    r = client.post("/posts/1/edit", data={"title": "Обновлённый заголовок",
                    "body": "Новый достаточно длинный текст публикации.", "category_id": "2",
                    "csrf_token": token}, content_type="multipart/form-data")
    assert r.status_code == 302
    with app.app_context():
        post = repo.get_post(1)
        assert post["status"] == "pending" and post["title"] == "Обновлённый заголовок"


def test_user_cannot_edit_or_delete_foreign_post(client):
    login(client, "alice")
    new_post(client)
    client.post("/logout", data={"csrf_token": csrf(client, "/")})
    login(client, "bob")
    assert client.get("/posts/1/edit").status_code == 403
    r = client.post("/posts/1/delete", data={"csrf_token": csrf(client, "/")})
    assert r.status_code == 403


def test_author_deletes_own_post_with_image(client, app):
    from pathlib import Path
    login(client, "alice")
    new_post(client, image=make_png())
    with app.app_context():
        name = repo.get_post(1)["image_filename"]
    client.post("/posts/1/delete", data={"csrf_token": csrf(client, "/")})
    with app.app_context():
        assert repo.get_post(1) is None
    assert not (Path(app.config["UPLOAD_FOLDER"]) / name).exists()


def test_pending_post_and_image_hidden_from_others(client, app):
    login(client, "alice")
    new_post(client, image=make_png())
    with app.app_context():
        name = repo.get_post(1)["image_filename"]
    assert client.get("/posts/1").status_code == 200
    assert client.get(f"/media/{name}").status_code == 200
    client.post("/logout", data={"csrf_token": csrf(client, "/")})
    assert client.get("/posts/1").status_code == 404
    assert client.get(f"/media/{name}").status_code == 404
    login(client, "bob")
    assert client.get("/posts/1").status_code == 403
    assert client.get(f"/media/thumbs/{name}").status_code == 404


def test_search_and_pagination(client, app):
    with app.app_context():
        moder = repo.get_user_by_username("moder")
        alice = repo.get_user_by_username("alice")
        from app import services
        for i in range(12):
            pid = repo.create_post(alice["id"], 1, f"Запись номер {i}", "x" * 30)
            services.moderate_post(repo.get_post(pid), moder, "approved")
    html = client.get("/").get_data(as_text=True)
    assert "Страница 1 из 2" in html
    assert "Запись номер 11" in client.get("/?q=номер 11").get_data(as_text=True)
    assert "Запись номер 3" not in client.get("/?q=номер 11").get_data(as_text=True)


def test_xss_is_escaped(client):
    login(client, "alice")
    new_post(client, title="<script>alert(1)</script>", body="<img src=x onerror=alert(1)> текст текст текст")
    html = client.get("/posts/1").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html

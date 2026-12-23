"""REST API (JSON). Аутентификация — заголовок Authorization: Bearer <token>."""
from flask import Blueprint, current_app, g, jsonify, request
from werkzeug.security import check_password_hash

from .. import forms, images, repositories as repo, services
from ..security import api_auth_required, api_error, api_user_from_request, has_role

bp = Blueprint("api", __name__, url_prefix="/api")


def post_to_dict(post, full=True):
    data = {
        "id": post["id"],
        "title": post["title"],
        "author": post["author_name"],
        "category": {"id": post["category_id"], "name": post["category_name"],
                     "slug": post["category_slug"]},
        "status": post["status"],
        "image_url": f"/media/{post['image_filename']}" if post["image_filename"] else None,
        "created_at": post["created_at"],
        "published_at": post["published_at"],
    }
    if full:
        data["body"] = post["body"]
    return data


def _json_body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


def _paging():
    try:
        page = max(int(request.args.get("page", 1)), 1)
        per_page = min(max(int(request.args.get("per_page", 10)), 1), 50)
    except ValueError:
        page, per_page = 1, 10
    return page, per_page


# --------------------------------------------------------------- токен
@bp.post("/token")
def issue_token():
    data = _json_body()
    if data is None:
        return api_error("invalid_json", "Ожидается JSON-объект.", 400)
    user = repo.get_user_by_username(str(data.get("username", "")))
    if not user or not user["is_active"] or not check_password_hash(
            user["password_hash"], str(data.get("password", ""))):
        return api_error("invalid_credentials", "Неверное имя пользователя или пароль.", 401)
    token = repo.issue_api_token(user["id"])
    return jsonify({"token": token, "token_type": "Bearer", "role": user["role"]})


@bp.delete("/token")
@api_auth_required()
def revoke_token():
    repo.revoke_api_token(g.api_user["id"])
    return "", 204


# ---------------------------------------------------------- категории
@bp.get("/categories")
def categories():
    return jsonify({"items": [
        {"id": c["id"], "name": c["name"], "slug": c["slug"], "description": c["description"]}
        for c in repo.list_categories()]})


# ------------------------------------------------------------- посты
@bp.get("/posts")
def list_posts():
    page, per_page = _paging()
    slug = request.args.get("category", "")
    category = repo.get_category_by_slug(slug) if slug else None
    if slug and category is None:
        return jsonify({"items": [], "page": page, "per_page": per_page, "total": 0})
    rows, total = repo.list_posts(status="approved", category_id=category["id"] if category else None,
                                  q=(request.args.get("q") or "").strip() or None,
                                  page=page, per_page=per_page)
    return jsonify({"items": [post_to_dict(p, full=False) for p in rows],
                    "page": page, "per_page": per_page, "total": total})


@bp.get("/posts/<int:post_id>")
def get_post(post_id):
    post = repo.get_post(post_id)
    user = api_user_from_request()
    if post is None or not services.can_view_post(user, post):
        return api_error("not_found", "Публикация не найдена.", 404)
    return jsonify(post_to_dict(post))


@bp.post("/posts")
@api_auth_required()
def create_post():
    data = _json_body()
    if data is None:
        return api_error("invalid_json", "Ожидается JSON-объект.", 400)
    clean, errors = forms.validate_post(data)
    if errors:
        return api_error("validation_error", "Данные не прошли проверку.", 422, errors)
    post_id = repo.create_post(g.api_user["id"], clean["category_id"], clean["title"], clean["body"])
    response = jsonify(post_to_dict(repo.get_post(post_id)))
    response.status_code = 201
    response.headers["Location"] = f"/api/posts/{post_id}"
    return response


@bp.delete("/posts/<int:post_id>")
@api_auth_required()
def delete_post(post_id):
    post = repo.get_post(post_id)
    if post is None or not services.can_view_post(g.api_user, post):
        return api_error("not_found", "Публикация не найдена.", 404)
    if not services.can_delete_post(g.api_user, post):
        return api_error("forbidden", "Удалять можно только свои публикации.", 403)
    images.delete_image(post["image_filename"], current_app.config["UPLOAD_FOLDER"])
    repo.delete_post(post_id)
    return "", 204


@bp.post("/posts/<int:post_id>/reports")
@api_auth_required()
def create_report(post_id):
    post = repo.get_post(post_id)
    if post is None or not services.can_view_post(g.api_user, post):
        return api_error("not_found", "Публикация не найдена.", 404)
    data = _json_body()
    if data is None:
        return api_error("invalid_json", "Ожидается JSON-объект.", 400)
    clean, errors = forms.validate_report(data)
    if errors:
        return api_error("validation_error", "Данные не прошли проверку.", 422, errors)
    report_id = services.file_report(post, g.api_user, clean["reason_code"], clean["details"])
    return jsonify({"id": report_id, "post_id": post_id, "status": "open"}), 201


# -------------------------------------------------------- модерация
@bp.get("/moderation/queue")
@api_auth_required("moderator")
def moderation_queue():
    page, per_page = _paging()
    rows, total = repo.list_posts(status="pending", page=page, per_page=per_page, oldest_first=True)
    return jsonify({"items": [post_to_dict(p) for p in rows],
                    "page": page, "per_page": per_page, "total": total})


@bp.post("/moderation/posts/<int:post_id>/decision")
@api_auth_required("moderator")
def moderation_decision(post_id):
    post = repo.get_post(post_id)
    if post is None:
        return api_error("not_found", "Публикация не найдена.", 404)
    data = _json_body()
    if data is None:
        return api_error("invalid_json", "Ожидается JSON-объект.", 400)
    services.moderate_post(post, g.api_user, str(data.get("decision", "")),
                           str(data.get("reason", "")))
    return jsonify(post_to_dict(repo.get_post(post_id)))


@bp.get("/moderation/stats")
@api_auth_required("moderator")
def moderation_stats():
    return jsonify({
        "posts_by_status": repo.count_posts_by_status(),
        "open_reports": repo.count_open_reports(),
        "decisions_by_moderator": {r["moderator_name"]: r["n"] for r in repo.decisions_by_moderator()},
    })

"""Публичная лента и CRUD публикаций пользователя."""
from pathlib import Path

from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template,
                   request, send_from_directory, url_for)

from .. import forms, images, repositories as repo, services
from ..security import has_role, login_required

bp = Blueprint("posts", __name__)


def _page() -> int:
    try:
        return max(int(request.args.get("page", 1)), 1)
    except ValueError:
        return 1


@bp.route("/")
def index():
    q = request.args.get("q", "").strip()[:100]
    slug = request.args.get("category", "")
    category = repo.get_category_by_slug(slug) if slug else None
    per_page = current_app.config["PER_PAGE"]
    rows, total = repo.list_posts(status="approved", category_id=category["id"] if category else None,
                                  q=q or None, page=_page(), per_page=per_page)
    pages = max((total + per_page - 1) // per_page, 1)
    return render_template("posts/index.html", posts=rows, total=total, q=q, category=category,
                           categories=repo.list_categories(), page=_page(), pages=pages)


@bp.route("/posts/<int:post_id>")
def detail(post_id):
    post = repo.get_post(post_id) or abort(404)
    if not services.can_view_post(g.user, post):
        abort(404 if g.user is None else 403)
    decisions = []
    reports = []
    already_reported = False
    if g.user:
        if g.user["id"] == post["author_id"] or has_role(g.user, "moderator"):
            decisions = repo.list_decisions_for_post(post_id)
        if has_role(g.user, "moderator"):
            reports = repo.list_reports_for_post(post_id)
        already_reported = repo.get_report_by_pair(post_id, g.user["id"]) is not None
    return render_template("posts/detail.html", post=post, decisions=decisions, reports=reports,
                           already_reported=already_reported, errors={}, values={},
                           can_edit=services.can_edit_post(g.user, post),
                           can_delete=services.can_delete_post(g.user, post))


def _upload_dir() -> str:
    return current_app.config["UPLOAD_FOLDER"]


def _handle_image(errors):
    file = request.files.get("image")
    if file is None or not file.filename:
        return None
    try:
        return images.process_upload(file, _upload_dir())
    except images.ImageError as exc:
        errors["image"] = str(exc)
        return None


@bp.route("/posts/new", methods=["GET", "POST"])
@login_required
def create():
    if request.method == "POST":
        data, errors = forms.validate_post(request.form)
        filename = _handle_image(errors)
        if not errors:
            post_id = repo.create_post(g.user["id"], data["category_id"], data["title"],
                                       data["body"], filename)
            flash("Публикация отправлена на модерацию.", "success")
            return redirect(url_for("posts.detail", post_id=post_id))
        images.delete_image(filename, _upload_dir())
        return render_template("posts/form.html", post=None, errors=errors, values=request.form,
                               categories=repo.list_categories()), 400
    return render_template("posts/form.html", post=None, errors={}, values={},
                           categories=repo.list_categories())


@bp.route("/posts/<int:post_id>/edit", methods=["GET", "POST"])
@login_required
def edit(post_id):
    post = repo.get_post(post_id) or abort(404)
    if post["author_id"] != g.user["id"]:
        abort(403)
    if not services.can_edit_post(g.user, post):
        flash("Эту публикацию редактировать нельзя.", "warning")
        return redirect(url_for("posts.detail", post_id=post_id))
    if request.method == "POST":
        data, errors = forms.validate_post(request.form)
        filename = _handle_image(errors)
        if not errors:
            new_image = post["image_filename"]
            if filename:
                images.delete_image(post["image_filename"], _upload_dir())
                new_image = filename
            elif request.form.get("remove_image"):
                images.delete_image(post["image_filename"], _upload_dir())
                new_image = None
            repo.update_post(post_id, data["category_id"], data["title"], data["body"], new_image)
            flash("Изменения сохранены. Публикация отправлена на повторную модерацию.", "success")
            return redirect(url_for("posts.detail", post_id=post_id))
        images.delete_image(filename, _upload_dir())
        return render_template("posts/form.html", post=post, errors=errors, values=request.form,
                               categories=repo.list_categories()), 400
    return render_template("posts/form.html", post=post, errors={}, values={},
                           categories=repo.list_categories())


@bp.route("/posts/<int:post_id>/delete", methods=["POST"])
@login_required
def delete(post_id):
    post = repo.get_post(post_id) or abort(404)
    if not services.can_delete_post(g.user, post):
        abort(403)
    images.delete_image(post["image_filename"], _upload_dir())
    repo.delete_post(post_id)
    flash("Публикация удалена.", "info")
    return redirect(url_for("posts.my_posts"))


@bp.route("/my/posts")
@login_required
def my_posts():
    rows, _total = repo.list_posts(author_id=g.user["id"], page=1, per_page=200)
    history = {p["id"]: repo.list_decisions_for_post(p["id"]) for p in rows}
    return render_template("posts/my_posts.html", posts=rows, history=history)


@bp.route("/posts/<int:post_id>/report", methods=["POST"])
@login_required
def report(post_id):
    post = repo.get_post(post_id) or abort(404)
    if not services.can_view_post(g.user, post):
        abort(404)
    data, errors = forms.validate_report(request.form)
    if errors:
        return render_template(
            "posts/detail.html", post=post, decisions=[], reports=[], already_reported=False,
            errors=errors, values=request.form, can_edit=False, can_delete=False,
            open_report_form=True), 400
    services.file_report(post, g.user, data["reason_code"], data["details"])
    flash("Жалоба отправлена модераторам. Спасибо!", "success")
    return redirect(url_for("posts.detail", post_id=post_id))


@bp.route("/media/<path:filename>")
def media(filename):
    """Выдача изображений с контролем доступа: изображения публикаций,
    не прошедших модерацию, видны только автору и модераторам."""
    thumb = filename.startswith("thumbs/")
    name = Path(filename).name
    post = repo.get_post_by_image(name) or abort(404)
    if not services.can_view_post(g.user, post):
        abort(404)
    folder = Path(_upload_dir()) / ("thumbs" if thumb else "")
    return send_from_directory(folder, name, max_age=3600 if post["status"] == "approved" else 0)

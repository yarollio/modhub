"""Административный интерфейс: пользователи, роли, категории."""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from .. import forms, repositories as repo, services
from ..security import role_required

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.route("/")
@role_required("admin")
def dashboard():
    users = repo.list_users()
    return render_template(
        "admin/dashboard.html", users_total=len(users),
        blocked=sum(1 for u in users if not u["is_active"]),
        stats=repo.count_posts_by_status(), open_reports=repo.count_open_reports(),
        categories_total=len(repo.list_categories()))


@bp.route("/users")
@role_required("admin")
def users():
    return render_template("admin/users.html", users=repo.list_users(), roles=repo.ROLES)


@bp.route("/users/<int:user_id>/role", methods=["POST"])
@role_required("admin")
def set_role(user_id):
    target = repo.get_user(user_id) or abort(404)
    services.change_role(g.user, target, request.form.get("role", ""))
    flash(f"Роль пользователя {target['username']} изменена.", "success")
    return redirect(url_for("admin.users"))


@bp.route("/users/<int:user_id>/toggle", methods=["POST"])
@role_required("admin")
def toggle(user_id):
    target = repo.get_user(user_id) or abort(404)
    now_active = services.toggle_active(g.user, target)
    flash(f"Пользователь {target['username']} "
          f"{'разблокирован' if now_active else 'заблокирован'}.", "success")
    return redirect(url_for("admin.users"))


@bp.route("/categories", methods=["GET", "POST"])
@role_required("admin")
def categories():
    errors, values = {}, {}
    if request.method == "POST":
        data, errors = forms.validate_category(request.form)
        if not errors:
            repo.create_category(data["name"], data["description"])
            flash("Категория создана.", "success")
            return redirect(url_for("admin.categories"))
        values = request.form
    return render_template("admin/categories.html", categories=repo.list_categories(),
                           errors=errors, values=values), (400 if errors else 200)


@bp.route("/categories/<int:category_id>/edit", methods=["POST"])
@role_required("admin")
def edit_category(category_id):
    category = repo.get_category(category_id) or abort(404)
    data, errors = forms.validate_category(request.form, current_id=category_id)
    if errors:
        flash(next(iter(errors.values())), "danger")
    else:
        repo.update_category(category["id"], data["name"], data["description"])
        flash("Категория обновлена.", "success")
    return redirect(url_for("admin.categories"))


@bp.route("/categories/<int:category_id>/delete", methods=["POST"])
@role_required("admin")
def delete_category(category_id):
    category = repo.get_category(category_id) or abort(404)
    if _count(category["id"]):
        flash("Нельзя удалить категорию, в которой есть публикации.", "danger")
    else:
        repo.delete_category(category_id)
        flash("Категория удалена.", "info")
    return redirect(url_for("admin.categories"))


def _count(category_id: int) -> int:
    rows, total = repo.list_posts(category_id=category_id, page=1, per_page=1)
    return total

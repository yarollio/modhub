"""Регистрация, вход и выход."""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from .. import forms, repositories as repo, security

bp = Blueprint("auth", __name__)

# Хэш для сравнения, когда пользователь не найден: выравнивает время ответа.
_DUMMY_HASH = generate_password_hash("dummy-password-1")


@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        data, errors = forms.validate_registration(request.form)
        if not errors:
            user_id = repo.create_user(data["username"], data["email"],
                                       generate_password_hash(data["password"]))
            security.login_user(repo.get_user(user_id))
            flash("Регистрация прошла успешно. Добро пожаловать!", "success")
            return redirect(url_for("posts.index"))
        return render_template("auth/register.html", errors=errors, values=request.form), 400
    return render_template("auth/register.html", errors={}, values={})


@bp.route("/login", methods=["GET", "POST"])
def login():
    next_url = request.args.get("next") or request.form.get("next", "")
    if request.method == "POST":
        user = repo.get_user_by_username(request.form.get("username", "").strip())
        password = request.form.get("password", "")
        valid = check_password_hash(user["password_hash"] if user else _DUMMY_HASH, password)
        if user and valid and user["is_active"]:
            security.login_user(user)
            flash(f"Вы вошли как {user['username']}.", "success")
            return redirect(security.safe_next_url(next_url, url_for("posts.index")))
        if user and valid and not user["is_active"]:
            error = "Учётная запись заблокирована администратором."
        else:
            error = "Неверное имя пользователя или пароль."
        return render_template("auth/login.html", error=error, next=next_url,
                               values=request.form), 401
    return render_template("auth/login.html", error=None, next=next_url, values={})


@bp.route("/logout", methods=["POST"])
def logout():
    security.logout_user()
    flash("Вы вышли из системы.", "info")
    return redirect(url_for("posts.index"))

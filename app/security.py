"""Аутентификация, роли, CSRF-защита и заголовки безопасности."""
import functools
import hmac
import secrets
from urllib.parse import urlparse

from flask import abort, flash, g, jsonify, redirect, request, session, url_for

from . import repositories as repo
from .repositories import ROLE_RANK


# --------------------------------------------------------------- роли
def has_role(user, role: str) -> bool:
    """Иерархия ролей: admin ⊃ moderator ⊃ user."""
    return bool(user) and ROLE_RANK[user["role"]] >= ROLE_RANK[role]


def login_required(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash("Для этого действия необходимо войти в систему.", "warning")
            return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
        return view(*args, **kwargs)
    return wrapped


def role_required(role: str):
    def decorator(view):
        @functools.wraps(view)
        def wrapped(*args, **kwargs):
            if g.user is None:
                flash("Для этого действия необходимо войти в систему.", "warning")
                return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
            if not has_role(g.user, role):
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


def safe_next_url(target, default="/"):
    """Защита от open redirect: допускаются только относительные адреса."""
    if not target:
        return default
    parsed = urlparse(target)
    if parsed.scheme or parsed.netloc or not target.startswith("/") or target.startswith("//"):
        return default
    return target


# ---------------------------------------------------------- сессия
def load_current_user():
    g.user = None
    user_id = session.get("user_id")
    if user_id is not None:
        user = repo.get_user(user_id)
        if user is not None and user["is_active"]:
            g.user = user
        else:
            session.clear()


def login_user(user):
    session.clear()  # против session fixation
    session["user_id"] = user["id"]
    session["csrf_token"] = secrets.token_hex(16)


def logout_user():
    session.clear()


# ------------------------------------------------------------ CSRF
def get_csrf_token() -> str:
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)
    return session["csrf_token"]


def csrf_protect():
    """before_request: проверка CSRF-токена для всех небезопасных методов
    браузерных форм. REST API (/api/*) использует Bearer-токен, а не cookie."""
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return None
    if request.path.startswith("/api/"):
        return None
    sent = request.form.get("csrf_token", "")
    expected = session.get("csrf_token", "")
    if not expected or not hmac.compare_digest(sent, expected):
        abort(400, description="Недействительный CSRF-токен. Обновите страницу и повторите.")
    return None


# ------------------------------------------------- заголовки ответов
def add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
        "frame-ancestors 'none'; form-action 'self'",
    )
    return response


# -------------------------------------------------------------- API
def api_error(code: str, message: str, status: int, details=None):
    body = {"error": {"code": code, "message": message}}
    if details:
        body["error"]["details"] = details
    return jsonify(body), status


def api_user_from_request():
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return None
    user = repo.get_user_by_token(header[7:].strip())
    if user is None or not user["is_active"]:
        return None
    return user


def api_auth_required(role: str = "user"):
    def decorator(view):
        @functools.wraps(view)
        def wrapped(*args, **kwargs):
            user = api_user_from_request()
            if user is None:
                return api_error("unauthorized", "Требуется действительный Bearer-токен.", 401)
            if not has_role(user, role):
                return api_error("forbidden", "Недостаточно прав для этого действия.", 403)
            g.api_user = user
            return view(*args, **kwargs)
        return wrapped
    return decorator

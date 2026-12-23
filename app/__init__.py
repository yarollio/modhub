"""Фабрика приложения Flask: «Система модерации пользовательского контента»."""
from datetime import datetime

from flask import Flask, g, jsonify, render_template, request

from . import db, repositories as repo, security
from .config import load_config
from .forms import REPORT_REASONS
from .services import ServiceError

STATUS_LABELS = {
    "pending": "На модерации",
    "approved": "Опубликовано",
    "rejected": "Отклонено",
    "removed": "Удалено модератором",
}
DECISION_LABELS = {"approved": "Одобрено", "rejected": "Отклонено", "removed": "Удалено"}
ROLE_LABELS = {"user": "Пользователь", "moderator": "Модератор", "admin": "Администратор"}
REPORT_STATUS_LABELS = {"open": "Открыта", "resolved": "Принята", "dismissed": "Отклонена"}


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=False)
    app.config.from_mapping(load_config() if test_config is None else {})
    if test_config:
        app.config.from_mapping(
            {"PER_PAGE": 9, "MAX_CONTENT_LENGTH": 5 * 1024 * 1024,
             "SESSION_COOKIE_HTTPONLY": True, "SESSION_COOKIE_SAMESITE": "Lax"})
        app.config.update(test_config)

    app.json.ensure_ascii = False
    db.init_app(app)

    from .blueprints import admin, api, auth, moderation, posts
    for bp in (auth.bp, posts.bp, moderation.bp, admin.bp, api.bp):
        app.register_blueprint(bp)

    app.before_request(security.load_current_user)
    app.before_request(security.csrf_protect)
    app.after_request(security.add_security_headers)

    # ---------------------------------------------------------- шаблоны
    @app.context_processor
    def inject_globals():
        open_reports = 0
        pending = 0
        if g.get("user") is not None and security.has_role(g.user, "moderator"):
            open_reports = repo.count_open_reports()
            pending = repo.count_posts_by_status()["pending"]
        return {
            "csrf_token": security.get_csrf_token,
            "has_role": security.has_role,
            "nav_open_reports": open_reports,
            "nav_pending": pending,
        }

    app.jinja_env.globals.update(
        STATUS_LABELS=STATUS_LABELS, DECISION_LABELS=DECISION_LABELS, ROLE_LABELS=ROLE_LABELS,
        REPORT_REASONS=REPORT_REASONS, REPORT_STATUS_LABELS=REPORT_STATUS_LABELS)

    @app.template_filter("dt")
    def format_dt(value):
        if not value:
            return "—"
        try:
            return datetime.fromisoformat(value).strftime("%d.%m.%Y %H:%M")
        except ValueError:
            return value

    # --------------------------------------------------------- ошибки
    def wants_json() -> bool:
        return request.path.startswith("/api/")

    def error_response(status: int, title: str, message: str):
        if wants_json():
            return jsonify({"error": {"code": title, "message": message}}), status
        return render_template("errors/error.html", status=status, title=title,
                               message=message), status

    @app.errorhandler(400)
    def bad_request(e):
        return error_response(400, "bad_request", getattr(e, "description", "Некорректный запрос."))

    @app.errorhandler(403)
    def forbidden(_e):
        return error_response(403, "forbidden", "У вас нет прав для просмотра этой страницы.")

    @app.errorhandler(404)
    def not_found(_e):
        return error_response(404, "not_found", "Запрошенная страница или ресурс не найдены.")

    @app.errorhandler(405)
    def method_not_allowed(_e):
        return error_response(405, "method_not_allowed", "Метод не поддерживается для этого адреса.")

    @app.errorhandler(413)
    def too_large(_e):
        return error_response(413, "payload_too_large", "Файл слишком большой (максимум 5 МБ).")

    @app.errorhandler(500)
    def server_error(_e):
        return error_response(500, "server_error", "Внутренняя ошибка сервера. Попробуйте позже.")

    @app.errorhandler(ServiceError)
    def service_error(e: ServiceError):
        if wants_json():
            return jsonify({"error": {"code": e.code, "message": e.message}}), e.status
        return error_response(e.status, e.code, e.message)

    # ------------------------------------------------------------ CLI
    @app.cli.command("init-db")
    def init_db_command():
        """Создать таблицы базы данных."""
        db.init_db()
        print("База данных инициализирована.")

    @app.cli.command("seed")
    def seed_command():
        """Заполнить базу демонстрационными данными."""
        from .seed import seed
        db.init_db()
        seed()
        print("Демонстрационные данные добавлены.")

    return app

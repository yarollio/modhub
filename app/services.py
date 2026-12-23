"""Бизнес-логика модерации. Используется и веб-интерфейсом, и REST API.

Слои приложения:  blueprints (HTTP)  →  services (правила)  →  repositories (SQL).
"""
from sqlite3 import IntegrityError

from . import repositories as repo
from .db import get_db
from .security import has_role


class ServiceError(Exception):
    """Нарушение бизнес-правила. code — машинный код, message — текст для пользователя."""

    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


# ----------------------------------------------------------- права
def can_view_post(user, post) -> bool:
    if post["status"] == "approved":
        return True
    if user is None:
        return False
    return user["id"] == post["author_id"] or has_role(user, "moderator")


def can_edit_post(user, post) -> bool:
    return (
        user is not None
        and user["id"] == post["author_id"]
        and post["status"] in ("pending", "rejected", "approved")
    )


def can_delete_post(user, post) -> bool:
    return user is not None and (user["id"] == post["author_id"] or has_role(user, "admin"))


# ------------------------------------------------------- модерация
VALID_TRANSITIONS = {
    "approved": {"pending"},
    "rejected": {"pending"},
    "removed": {"approved"},
}


def moderate_post(post, moderator, decision: str, reason: str = ""):
    """Выносит решение по публикации и записывает его в историю.

    Правила: модератор не может модерировать собственные публикации;
    «одобрить»/«отклонить» применимо к ожидающим, «удалить» — к опубликованным;
    для отклонения и удаления обязательна причина.
    """
    if not has_role(moderator, "moderator"):
        raise ServiceError("forbidden", "Недостаточно прав для модерации.", 403)
    if decision not in VALID_TRANSITIONS:
        raise ServiceError("invalid_decision", "Неизвестное решение модератора.")
    if post["author_id"] == moderator["id"]:
        raise ServiceError("conflict_of_interest",
                           "Нельзя модерировать собственную публикацию.", 403)
    if post["status"] not in VALID_TRANSITIONS[decision]:
        raise ServiceError("invalid_state",
                           f"Решение «{decision}» неприменимо к статусу «{post['status']}».", 409)
    reason = (reason or "").strip()
    if decision in ("rejected", "removed") and len(reason) < 5:
        raise ServiceError("reason_required", "Для отклонения или удаления укажите причину.")
    db = get_db()
    try:
        repo.set_post_status(post["id"], decision, published=(decision == "approved"))
        repo.add_decision(post["id"], moderator["id"], decision, reason)
        if decision == "removed":
            repo.close_open_reports_for_post(
                post["id"], "resolved", moderator["id"], reason or "Публикация удалена")
        db.commit()
    except Exception:
        db.rollback()
        raise


# --------------------------------------------------------- жалобы
def file_report(post, reporter, reason_code: str, details: str):
    if post["status"] != "approved":
        raise ServiceError("invalid_state", "Жаловаться можно только на опубликованные материалы.", 409)
    if post["author_id"] == reporter["id"]:
        raise ServiceError("own_post", "Нельзя пожаловаться на собственную публикацию.", 403)
    try:
        return repo.create_report(post["id"], reporter["id"], reason_code, details)
    except IntegrityError:
        get_db().rollback()
        raise ServiceError("duplicate_report", "Вы уже отправляли жалобу на эту публикацию.", 409)


def resolve_report(report, moderator, action: str, note: str = ""):
    """action: 'dismiss' — жалоба необоснованна; 'remove' — публикация удаляется."""
    if not has_role(moderator, "moderator"):
        raise ServiceError("forbidden", "Недостаточно прав.", 403)
    if report["status"] != "open":
        raise ServiceError("invalid_state", "Жалоба уже рассмотрена.", 409)
    if report["post_author_id"] == moderator["id"]:
        raise ServiceError("conflict_of_interest",
                           "Нельзя рассматривать жалобы на собственную публикацию.", 403)
    note = (note or "").strip()
    if action == "dismiss":
        repo.close_report(report["id"], "dismissed", moderator["id"], note)
        get_db().commit()
    elif action == "remove":
        post = repo.get_post(report["post_id"])
        moderate_post(post, moderator, "removed", note or "Удалено по жалобе пользователя")
    else:
        raise ServiceError("invalid_action", "Неизвестное действие.")


# ------------------------------------------------------ администрирование
def change_role(actor, target, new_role: str):
    if new_role not in repo.ROLES:
        raise ServiceError("invalid_role", "Неизвестная роль.")
    if actor["id"] == target["id"]:
        raise ServiceError("self_change", "Нельзя изменить собственную роль.", 403)
    repo.set_user_role(target["id"], new_role)


def toggle_active(actor, target):
    if actor["id"] == target["id"]:
        raise ServiceError("self_change", "Нельзя заблокировать собственную учётную запись.", 403)
    repo.set_user_active(target["id"], not target["is_active"])
    if target["is_active"]:  # был активен → блокируем, токен отзываем
        repo.revoke_api_token(target["id"])
    return not target["is_active"]

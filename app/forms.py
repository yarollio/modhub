"""Серверная валидация входных данных (форм и JSON).

Каждая функция возвращает кортеж (очищенные_данные, словарь_ошибок).
Одни и те же правила используются и веб-формами, и REST API.
"""
import re

from . import repositories as repo

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,30}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")

TITLE_MIN, TITLE_MAX = 5, 120
BODY_MIN, BODY_MAX = 20, 5000
REASON_MIN = 5

REPORT_REASONS = {
    "spam": "Спам или реклама",
    "abuse": "Оскорбления",
    "inappropriate": "Неприемлемый контент",
    "copyright": "Нарушение авторских прав",
    "other": "Другое",
}


def _text(data, key):
    value = data.get(key, "")
    return value.strip() if isinstance(value, str) else ""


def validate_registration(data):
    username, email = _text(data, "username"), _text(data, "email")
    password, confirm = data.get("password", ""), data.get("password2", "")
    errors = {}
    if not USERNAME_RE.match(username):
        errors["username"] = "3–30 символов: латиница, цифры, «_», «.», «-»."
    elif repo.get_user_by_username(username):
        errors["username"] = "Это имя пользователя уже занято."
    if not EMAIL_RE.match(email):
        errors["email"] = "Введите корректный адрес электронной почты."
    elif repo.get_user_by_email(email):
        errors["email"] = "Пользователь с таким e-mail уже зарегистрирован."
    if len(password) < 8 or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        errors["password"] = "Пароль: минимум 8 символов, должен содержать буквы и цифры."
    elif password != confirm:
        errors["password2"] = "Пароли не совпадают."
    return {"username": username, "email": email, "password": password}, errors


def _category(data):
    raw = data.get("category_id")
    try:
        category = repo.get_category(int(raw))
    except (TypeError, ValueError):
        category = None
    return category


def validate_post(data):
    title, body = _text(data, "title"), _text(data, "body")
    errors = {}
    if not (TITLE_MIN <= len(title) <= TITLE_MAX):
        errors["title"] = f"Заголовок: от {TITLE_MIN} до {TITLE_MAX} символов."
    if not (BODY_MIN <= len(body) <= BODY_MAX):
        errors["body"] = f"Текст публикации: от {BODY_MIN} до {BODY_MAX} символов."
    category = _category(data)
    if category is None:
        errors["category_id"] = "Выберите категорию из списка."
    return {"title": title, "body": body, "category_id": category["id"] if category else None}, errors


def validate_reason(data, required: bool):
    reason = _text(data, "reason")
    errors = {}
    if required and len(reason) < REASON_MIN:
        errors["reason"] = f"Укажите причину (минимум {REASON_MIN} символов)."
    elif len(reason) > 500:
        errors["reason"] = "Причина не должна превышать 500 символов."
    return reason, errors


def validate_report(data):
    code, details = _text(data, "reason_code"), _text(data, "details")
    errors = {}
    if code not in REPORT_REASONS:
        errors["reason_code"] = "Выберите причину жалобы из списка."
    if len(details) > 500:
        errors["details"] = "Пояснение не должно превышать 500 символов."
    if code == "other" and len(details) < REASON_MIN:
        errors["details"] = "Для причины «Другое» опишите проблему подробнее."
    return {"reason_code": code, "details": details}, errors


def validate_category(data, current_id=None):
    name, description = _text(data, "name"), _text(data, "description")
    errors = {}
    if not (2 <= len(name) <= 40):
        errors["name"] = "Название: от 2 до 40 символов."
    else:
        existing = repo.get_category_by_name(name)
        slug_owner = repo.get_category_by_slug(repo.slugify(name))
        if (existing and existing["id"] != current_id) or (slug_owner and slug_owner["id"] != current_id):
            errors["name"] = "Категория с таким названием уже существует."
    if len(description) > 200:
        errors["description"] = "Описание не должно превышать 200 символов."
    return {"name": name, "description": description}, errors

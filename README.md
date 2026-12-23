# ModHub — система модерации пользовательского контента

Курсовая работа по дисциплине «Проектирование и реализация серверной архитектуры (Django и Flask)».
Автор: Галаев Ярослав, группа ПОВТ-1-24. Тема № 20. Стек: Flask, Pillow, SQLite (sqlite3), pytest.

## Возможности
- Регистрация, вход, выход; роли `user`, `moderator`, `admin` (иерархия).
- Публикации с изображением (Pillow: проверка, перекодирование, миниатюры, удаление EXIF).
- Премодерация: очередь, решения «одобрить / отклонить / удалить», причины, журнал решений.
- Жалобы пользователей и их обработка модератором.
- Админ-панель: роли, блокировка, категории.
- REST API (Bearer-токен): лента, создание/удаление публикаций, жалобы, очередь и решения модерации.
- Защита: CSRF, хэширование паролей (scrypt), экранирование вывода, CSP и другие заголовки,
  параметризованные SQL, контроль доступа к изображениям, секреты вне кода.

## Запуск
```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env  (необязательно)
flask --app run init-db            # создать таблицы
flask --app run seed               # демонстрационные данные
python run.py                      # http://127.0.0.1:5000
```
Тесты: `python -m pytest -v` (48 тестов).

## Демонстрационные учётные записи (только для локального запуска)
| Логин | Пароль | Роль |
|---|---|---|
| admin | Admin12345 | администратор |
| moder, moder2 | Moder12345 | модераторы |
| alice | Alice12345 | пользователь |
| bob | Bobby12345 | пользователь |
| carol | Carol12345 | пользователь |

## REST API (кратко)
```bash
curl -X POST localhost:5000/api/token -H "Content-Type: application/json" \
     -d '{"username":"moder","password":"Moder12345"}'
curl localhost:5000/api/posts
curl localhost:5000/api/moderation/queue -H "Authorization: Bearer <token>"
```
Эндпоинты: `POST/DELETE /api/token`, `GET /api/categories`, `GET/POST /api/posts`,
`GET/DELETE /api/posts/<id>`, `POST /api/posts/<id>/reports`, `GET /api/moderation/queue`,
`POST /api/moderation/posts/<id>/decision`, `GET /api/moderation/stats`.

## Структура
`app/` — приложение (blueprints, services, repositories, security, forms, images, templates, static),
`tests/` — pytest, `run.py` — запуск, `instance/` — БД, загрузки и секретный ключ (не в git).

## Примечание
Слой данных реализован на стандартном `sqlite3` (паттерн «Репозиторий», `app/repositories.py`)
вместо SQLAlchemy; перенос на SQLAlchemy затрагивает только этот модуль.

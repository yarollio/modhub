"""Слой доступа к данным (паттерн Repository).

Все запросы параметризованы (плейсхолдеры ?), что исключает SQL-инъекции.
Функции возвращают sqlite3.Row, к полям которых можно обращаться по имени.
"""
import hashlib
import re
import secrets

from .db import get_db, utcnow

ROLES = ("user", "moderator", "admin")
ROLE_RANK = {"user": 0, "moderator": 1, "admin": 2}

POST_SELECT = """
SELECT p.*, u.username AS author_name, c.name AS category_name, c.slug AS category_slug
FROM posts p
JOIN users u ON u.id = p.author_id
JOIN categories c ON c.id = p.category_id
"""


def _like(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


# ---------------------------------------------------------------- users
def create_user(username, email, password_hash, role="user"):
    db = get_db()
    cur = db.execute(
        "INSERT INTO users (username, email, password_hash, role, created_at) VALUES (?,?,?,?,?)",
        (username, email.lower(), password_hash, role, utcnow()),
    )
    db.commit()
    return cur.lastrowid


def get_user(user_id):
    return get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def get_user_by_username(username):
    return get_db().execute(
        "SELECT * FROM users WHERE username = ? COLLATE NOCASE", (username,)
    ).fetchone()


def get_user_by_email(email):
    return get_db().execute("SELECT * FROM users WHERE email = ?", (email.lower(),)).fetchone()


def list_users():
    return get_db().execute(
        """SELECT u.*, (SELECT COUNT(*) FROM posts p WHERE p.author_id = u.id) AS posts_count
           FROM users u ORDER BY u.id"""
    ).fetchall()


def set_user_role(user_id, role):
    db = get_db()
    db.execute("UPDATE users SET role = ? WHERE id = ?", (role, user_id))
    db.commit()


def set_user_active(user_id, active):
    db = get_db()
    db.execute("UPDATE users SET is_active = ? WHERE id = ?", (1 if active else 0, user_id))
    db.commit()


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def issue_api_token(user_id) -> str:
    """Создаёт новый API-токен; в БД хранится только его SHA-256 хэш."""
    token = secrets.token_urlsafe(32)
    db = get_db()
    db.execute("UPDATE users SET api_token_hash = ? WHERE id = ?", (hash_token(token), user_id))
    db.commit()
    return token


def revoke_api_token(user_id):
    db = get_db()
    db.execute("UPDATE users SET api_token_hash = NULL WHERE id = ?", (user_id,))
    db.commit()


def get_user_by_token(token):
    return get_db().execute(
        "SELECT * FROM users WHERE api_token_hash = ?", (hash_token(token),)
    ).fetchone()


# ----------------------------------------------------------- categories
def slugify(name: str) -> str:
    table = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
                     ["a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "y", "k", "l", "m", "n",
                      "o", "p", "r", "s", "t", "u", "f", "h", "ts", "ch", "sh", "sch", "", "y", "",
                      "e", "yu", "ya"]))
    out = "".join(table.get(ch, ch) for ch in name.lower())
    out = re.sub(r"[^a-z0-9]+", "-", out).strip("-")
    return out or "category"


def list_categories():
    return get_db().execute(
        """SELECT c.*, (SELECT COUNT(*) FROM posts p WHERE p.category_id = c.id) AS posts_count
           FROM categories c ORDER BY c.name"""
    ).fetchall()


def get_category(category_id):
    return get_db().execute("SELECT * FROM categories WHERE id = ?", (category_id,)).fetchone()


def get_category_by_slug(slug):
    return get_db().execute("SELECT * FROM categories WHERE slug = ?", (slug,)).fetchone()


def get_category_by_name(name):
    return get_db().execute(
        "SELECT * FROM categories WHERE name = ? COLLATE NOCASE", (name,)
    ).fetchone()


def create_category(name, description=""):
    db = get_db()
    cur = db.execute(
        "INSERT INTO categories (name, slug, description) VALUES (?,?,?)",
        (name, slugify(name), description),
    )
    db.commit()
    return cur.lastrowid


def update_category(category_id, name, description):
    db = get_db()
    db.execute(
        "UPDATE categories SET name = ?, slug = ?, description = ? WHERE id = ?",
        (name, slugify(name), description, category_id),
    )
    db.commit()


def delete_category(category_id):
    db = get_db()
    db.execute("DELETE FROM categories WHERE id = ?", (category_id,))
    db.commit()


# ---------------------------------------------------------------- posts
def create_post(author_id, category_id, title, body, image_filename=None):
    db = get_db()
    now = utcnow()
    cur = db.execute(
        """INSERT INTO posts (author_id, category_id, title, body, image_filename,
                              status, created_at, updated_at)
           VALUES (?,?,?,?,?, 'pending', ?, ?)""",
        (author_id, category_id, title, body, image_filename, now, now),
    )
    db.commit()
    return cur.lastrowid


def get_post(post_id):
    return get_db().execute(POST_SELECT + " WHERE p.id = ?", (post_id,)).fetchone()


def get_post_by_image(filename):
    return get_db().execute(
        POST_SELECT + " WHERE p.image_filename = ?", (filename,)
    ).fetchone()


def update_post(post_id, category_id, title, body, image_filename, status="pending"):
    """Правка поста автором: пост всегда возвращается на повторную модерацию."""
    db = get_db()
    db.execute(
        """UPDATE posts SET category_id = ?, title = ?, body = ?, image_filename = ?,
                            status = ?, updated_at = ?, published_at = NULL
           WHERE id = ?""",
        (category_id, title, body, image_filename, status, utcnow(), post_id),
    )
    db.commit()


def delete_post(post_id):
    db = get_db()
    db.execute("DELETE FROM posts WHERE id = ?", (post_id,))
    db.commit()


def list_posts(status=None, category_id=None, q=None, author_id=None,
               page=1, per_page=9, oldest_first=False):
    where, params = [], []
    if status:
        where.append("p.status = ?")
        params.append(status)
    if category_id:
        where.append("p.category_id = ?")
        params.append(category_id)
    if author_id:
        where.append("p.author_id = ?")
        params.append(author_id)
    if q:
        where.append("(p.title LIKE ? ESCAPE '\\' OR p.body LIKE ? ESCAPE '\\')")
        params.extend([_like(q), _like(q)])
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    db = get_db()
    total = db.execute(
        "SELECT COUNT(*) FROM posts p" + clause, params
    ).fetchone()[0]
    order = "ASC" if oldest_first else "DESC"
    rows = db.execute(
        POST_SELECT + clause + f" ORDER BY p.created_at {order}, p.id {order} LIMIT ? OFFSET ?",
        params + [per_page, (max(page, 1) - 1) * per_page],
    ).fetchall()
    return rows, total


def set_post_status(post_id, status, published=False):
    db = get_db()
    db.execute(
        "UPDATE posts SET status = ?, updated_at = ?, published_at = ? WHERE id = ?",
        (status, utcnow(), utcnow() if published else None, post_id),
    )


def count_posts_by_status():
    rows = get_db().execute("SELECT status, COUNT(*) AS n FROM posts GROUP BY status").fetchall()
    result = {"pending": 0, "approved": 0, "rejected": 0, "removed": 0}
    result.update({r["status"]: r["n"] for r in rows})
    return result


# ------------------------------------------------------------ decisions
def add_decision(post_id, moderator_id, decision, reason):
    db = get_db()
    db.execute(
        """INSERT INTO moderation_decisions (post_id, moderator_id, decision, reason, created_at)
           VALUES (?,?,?,?,?)""",
        (post_id, moderator_id, decision, reason, utcnow()),
    )


def list_decisions_for_post(post_id):
    return get_db().execute(
        """SELECT d.*, u.username AS moderator_name FROM moderation_decisions d
           JOIN users u ON u.id = d.moderator_id
           WHERE d.post_id = ? ORDER BY d.id DESC""",
        (post_id,),
    ).fetchall()


def list_decisions(page=1, per_page=20):
    db = get_db()
    total = db.execute("SELECT COUNT(*) FROM moderation_decisions").fetchone()[0]
    rows = db.execute(
        """SELECT d.*, u.username AS moderator_name, p.title AS post_title
           FROM moderation_decisions d
           JOIN users u ON u.id = d.moderator_id
           JOIN posts p ON p.id = d.post_id
           ORDER BY d.id DESC LIMIT ? OFFSET ?""",
        (per_page, (max(page, 1) - 1) * per_page),
    ).fetchall()
    return rows, total


def decisions_by_moderator():
    return get_db().execute(
        """SELECT u.username AS moderator_name, COUNT(*) AS n
           FROM moderation_decisions d JOIN users u ON u.id = d.moderator_id
           GROUP BY u.id ORDER BY n DESC"""
    ).fetchall()


# -------------------------------------------------------------- reports
REPORT_SELECT = """
SELECT r.*, p.title AS post_title, p.status AS post_status, p.author_id AS post_author_id,
       u.username AS reporter_name
FROM reports r
JOIN posts p ON p.id = r.post_id
JOIN users u ON u.id = r.reporter_id
"""


def create_report(post_id, reporter_id, reason_code, details):
    db = get_db()
    cur = db.execute(
        """INSERT INTO reports (post_id, reporter_id, reason_code, details, created_at)
           VALUES (?,?,?,?,?)""",
        (post_id, reporter_id, reason_code, details, utcnow()),
    )
    db.commit()
    return cur.lastrowid


def get_report(report_id):
    return get_db().execute(REPORT_SELECT + " WHERE r.id = ?", (report_id,)).fetchone()


def get_report_by_pair(post_id, reporter_id):
    return get_db().execute(
        "SELECT * FROM reports WHERE post_id = ? AND reporter_id = ?", (post_id, reporter_id)
    ).fetchone()


def list_reports(status=None):
    sql = REPORT_SELECT
    params = []
    if status:
        sql += " WHERE r.status = ?"
        params.append(status)
    return get_db().execute(sql + " ORDER BY r.id DESC", params).fetchall()


def list_reports_for_post(post_id):
    return get_db().execute(
        REPORT_SELECT + " WHERE r.post_id = ? ORDER BY r.id DESC", (post_id,)
    ).fetchall()


def close_report(report_id, status, moderator_id, note):
    db = get_db()
    db.execute(
        """UPDATE reports SET status = ?, resolved_by = ?, resolution_note = ?, resolved_at = ?
           WHERE id = ?""",
        (status, moderator_id, note, utcnow(), report_id),
    )


def close_open_reports_for_post(post_id, status, moderator_id, note):
    db = get_db()
    db.execute(
        """UPDATE reports SET status = ?, resolved_by = ?, resolution_note = ?, resolved_at = ?
           WHERE post_id = ? AND status = 'open'""",
        (status, moderator_id, note, utcnow(), post_id),
    )


def count_open_reports():
    return get_db().execute("SELECT COUNT(*) FROM reports WHERE status = 'open'").fetchone()[0]

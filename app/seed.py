"""Демонстрационные данные (только для локальной разработки)."""
import random
from io import BytesIO
from pathlib import Path

from flask import current_app
from PIL import Image, ImageDraw
from werkzeug.datastructures import FileStorage
from werkzeug.security import generate_password_hash

from . import images, repositories as repo, services

DEMO_PASSWORDS = {
    "admin": "Admin12345", "moder": "Moder12345", "moder2": "Moder12345",
    "alice": "Alice12345", "bob": "Bobby12345", "carol": "Carol12345",
}

CATEGORIES = [
    ("Новости", "Новости колледжа и города"),
    ("Учёба", "Учебные материалы и вопросы"),
    ("Творчество", "Фото, рисунки, тексты"),
    ("Объявления", "Покупка, продажа, поиск"),
]

PALETTES = [((79, 70, 229), (236, 72, 153)), ((16, 185, 129), (59, 130, 246)),
            ((245, 158, 11), (239, 68, 68)), ((14, 165, 233), (99, 102, 241)),
            ((34, 197, 94), (234, 179, 8)), ((168, 85, 247), (244, 114, 182))]


def _demo_image(seed: int) -> FileStorage:
    rnd = random.Random(seed)
    c1, c2 = PALETTES[seed % len(PALETTES)]
    w, h = 960, 600
    img = Image.new("RGB", (w, h))
    px = img.load()
    for y in range(h):
        for x in range(w):
            t = (x / w + y / h) / 2
            px[x, y] = tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))
    draw = ImageDraw.Draw(img, "RGBA")
    for _ in range(9):
        x, y, r = rnd.randint(0, w), rnd.randint(0, h), rnd.randint(40, 170)
        draw.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, rnd.randint(25, 70)))
    buf = BytesIO()
    img.save(buf, "PNG")
    buf.seek(0)
    return FileStorage(stream=buf, filename=f"demo{seed}.png", content_type="image/png")


POSTS = [
    # (автор, категория, заголовок, текст, с картинкой, итоговое решение, причина)
    ("alice", "Новости", "Открытие нового компьютерного класса",
     "В колледже открылся компьютерный класс на 24 рабочих места. В нём будут проходить занятия по "
     "программированию, веб-разработке и информационной безопасности. Занятия начнутся со следующей недели.",
     True, "approved", ""),
    ("bob", "Учёба", "Шпаргалка по Flask: маршруты и шаблоны",
     "Краткий конспект: декоратор @app.route задаёт маршрут, render_template подставляет данные в шаблон "
     "Jinja2, а blueprint позволяет разделить приложение на независимые модули.",
     False, "approved", ""),
    ("carol", "Творчество", "Фотоподборка: осенний Бишкек",
     "Несколько кадров осеннего Бишкека — дубовый парк, бульвар Эркиндик и вид на Ала-Тоо с крыши "
     "общежития. Снимки сделаны на телефон, без обработки.",
     True, "approved", ""),
    ("alice", "Объявления", "Ищу напарника для хакатона",
     "Планирую участвовать в студенческом хакатоне по веб-разработке. Нужен напарник, который знает "
     "JavaScript и немного дизайн. Пишите в комментариях к этой публикации.",
     False, "approved", ""),
    ("bob", "Объявления", "Дёшево!!! Куплю курсовые, дипломы, любые работы",
     "ПИШИТЕ СРОЧНО!!! Куплю любые курсовые и дипломные работы, дорого, переходите по ссылке в профиле "
     "и получите бонус. Только сегодня, количество мест ограничено!!!",
     False, "approved", ""),   # потом на неё придёт жалоба
    ("carol", "Учёба", "Как подготовиться к защите курсовой работы",
     "Составьте план выступления на 5–10 минут, подготовьте демонстрацию основных сценариев и "
     "заранее продумайте ответы на вопросы по архитектуре, базе данных и безопасности проекта.",
     True, "pending", ""),
    ("alice", "Творчество", "Мой первый рисунок в графическом редакторе",
     "Выкладываю свой первый цифровой рисунок. Буду рада конструктивной критике и советам по "
     "композиции и цветам, ведь я только начинаю изучать графический дизайн.",
     True, "pending", ""),
    ("bob", "Новости", "Расписание консультаций на декабрь",
     "Консультации по курсовым работам пройдут по вторникам и четвергам с 15:00 до 17:00 в кабинете "
     "информатики. Просьба заранее записаться у куратора группы.",
     False, "pending", ""),
    ("carol", "Объявления", "Продам игровую приставку",
     "Продам приставку в хорошем состоянии. Звоните по телефону +996 000 000 000, цена договорная. "
     "Отправлю на проверку, если нужно.",
     False, "rejected", "Запрещено размещать коммерческие объявления с контактами в разделе без согласования."),
    ("alice", "Новости", "Взлом школьной сети — инструкция",
     "Пошаговая инструкция, как подобрать пароли к чужой сети и получить доступ к закрытым данным "
     "без разрешения владельца. Подробности ниже.",
     False, "rejected", "Материал призывает к нарушению закона и небезопасен."),
]


def seed():
    if repo.get_user_by_username("admin"):
        print("Демо-данные уже добавлены.")
        return
    for name, password in DEMO_PASSWORDS.items():
        role = {"admin": "admin", "moder": "moderator", "moder2": "moderator"}.get(name, "user")
        repo.create_user(name, f"{name}@example.com", generate_password_hash(password), role)
    for name, description in CATEGORIES:
        repo.create_category(name, description)

    upload_dir = current_app.config["UPLOAD_FOLDER"]
    Path(upload_dir).mkdir(parents=True, exist_ok=True)
    moder = repo.get_user_by_username("moder")
    moder2 = repo.get_user_by_username("moder2")
    spam_post_id = None
    for i, (author, cat, title, body, with_image, final, reason) in enumerate(POSTS):
        user = repo.get_user_by_username(author)
        category = repo.get_category_by_name(cat)
        filename = images.process_upload(_demo_image(i), upload_dir) if with_image else None
        post_id = repo.create_post(user["id"], category["id"], title, body, filename)
        if final in ("approved", "rejected"):
            services.moderate_post(repo.get_post(post_id), moder if i % 2 == 0 else moder2,
                                   final, reason)
        if title.startswith("Дёшево"):
            spam_post_id = post_id

    for reporter, code, details in (("alice", "spam", "Рекламное сообщение со ссылкой"),
                                    ("carol", "abuse", "")):
        services.file_report(repo.get_post(spam_post_id), repo.get_user_by_username(reporter),
                             code, details)
    # жалоба на обычный пост — её модератор отклонит
    services.file_report(repo.get_post(2), repo.get_user_by_username("carol"), "other",
                         "Кажется, текст скопирован из учебника")
    services.resolve_report(repo.get_report(3), moder, "dismiss", "Конспект составлен автором, жалоба необоснованна")

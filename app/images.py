"""Безопасная обработка загружаемых изображений средствами Pillow.

Файл не доверяется по расширению или заголовку Content-Type: изображение
открывается и проверяется Pillow, затем перекодируется «с нуля». Это удаляет
EXIF-метаданные (в том числе GPS) и любой посторонний код, дописанный в файл.
"""
import uuid
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

Image.MAX_IMAGE_PIXELS = 25_000_000  # защита от «бомб декомпрессии»

ALLOWED_FORMATS = {"JPEG", "PNG", "GIF", "WEBP"}
MAX_SIDE = 1280
THUMB_SIDE = 400
MIN_SIDE = 64


class ImageError(ValueError):
    """Ошибка проверки изображения; сообщение пригодно для показа пользователю."""


def _to_rgb(img: Image.Image) -> Image.Image:
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        background = Image.new("RGB", img.size, (255, 255, 255))
        background.paste(img, mask=img.split()[-1])
        return background
    return img.convert("RGB")


def process_upload(file_storage, upload_dir) -> str:
    """Проверяет и сохраняет изображение. Возвращает имя основного файла."""
    try:
        img = Image.open(file_storage.stream)
        fmt = img.format
        img.verify()  # проверка целостности; после verify объект нужно открыть заново
        file_storage.stream.seek(0)
        img = Image.open(file_storage.stream)
        img.load()
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
        raise ImageError("Файл не является корректным изображением.") from None

    if fmt not in ALLOWED_FORMATS:
        raise ImageError("Допустимые форматы: JPEG, PNG, GIF, WEBP.")
    if min(img.size) < MIN_SIDE:
        raise ImageError(f"Изображение слишком маленькое (минимум {MIN_SIDE}×{MIN_SIDE} px).")

    img = ImageOps.exif_transpose(img)  # учитываем ориентацию до удаления EXIF
    img = _to_rgb(img)
    img.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)

    upload_dir = Path(upload_dir)
    (upload_dir / "thumbs").mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}.jpg"
    img.save(upload_dir / name, "JPEG", quality=85, optimize=True)  # без EXIF

    thumb = img.copy()
    thumb.thumbnail((THUMB_SIDE, THUMB_SIDE), Image.Resampling.LANCZOS)
    thumb.save(upload_dir / "thumbs" / name, "JPEG", quality=80, optimize=True)
    return name


def delete_image(filename, upload_dir) -> None:
    if not filename:
        return
    for path in (Path(upload_dir) / filename, Path(upload_dir) / "thumbs" / filename):
        try:
            path.unlink()
        except FileNotFoundError:
            pass

"""Local-disk media storage with content validation. Private files are never served publicly."""
import logging
import secrets
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import BadRequest, NotFound
from app.models import Media

logger = logging.getLogger("nestmate.storage")

ROOT = Path(settings.STORAGE_DIR).resolve()
PUBLIC_DIR = ROOT / "public"
PRIVATE_DIR = ROOT / "private"
for _d in (PUBLIC_DIR, PRIVATE_DIR):
    _d.mkdir(parents=True, exist_ok=True)

SIGNATURES = {
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/webp": (b"RIFF",),
    "application/pdf": (b"%PDF",),
}
EXTENSIONS = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "application/pdf": ".pdf"}


def _detect(content: bytes) -> str:
    for mime, sigs in SIGNATURES.items():
        if any(content.startswith(sig) for sig in sigs):
            if mime == "image/webp" and content[8:12] != b"WEBP":
                continue
            return mime
    raise BadRequest("Unsupported file type. Upload a JPEG, PNG or WebP image (PDF allowed only for ID documents).", code="unsupported_media")


def save_upload(db: Session, owner_id: int, upload: UploadFile, entity_type: str, entity_id: int | None,
                private: bool = False, allow_pdf: bool = False) -> Media:
    content = upload.file.read(settings.MAX_UPLOAD_MB * 1024 * 1024 + 1)
    if not content:
        raise BadRequest("Empty file", code="empty_file")
    if len(content) > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise BadRequest(f"File too large (max {settings.MAX_UPLOAD_MB} MB)", code="file_too_large")
    mime = _detect(content)
    if mime == "application/pdf" and not allow_pdf:
        raise BadRequest("PDF files are not allowed here", code="unsupported_media")
    name = f"{entity_type}-{owner_id}-{secrets.token_hex(12)}{EXTENSIONS[mime]}"
    directory = PRIVATE_DIR if private else PUBLIC_DIR
    (directory / name).write_bytes(content)
    media = Media(owner_id=owner_id, entity_type=entity_type, entity_id=entity_id, path=name,
                  content_type=mime, size_bytes=len(content), is_private=private)
    db.add(media)
    db.flush()
    return media


def media_url(media: Media) -> str | None:
    return None if media.is_private else f"{settings.MEDIA_URL_PATH}/{media.path}"


def delete_media(db: Session, media: Media) -> None:
    path = (PRIVATE_DIR if media.is_private else PUBLIC_DIR) / media.path
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.warning("Could not delete file %s", path)
    db.delete(media)


def private_file_path(media: Media) -> Path:
    path = PRIVATE_DIR / media.path
    if not path.is_file():
        raise NotFound("File not found")
    return path


def photos_for(db: Session, entity_type: str, entity_id: int) -> list[dict]:
    rows = db.query(Media).filter(Media.entity_type == entity_type, Media.entity_id == entity_id).order_by(Media.id).all()
    return [{"id": m.id, "url": media_url(m)} for m in rows]

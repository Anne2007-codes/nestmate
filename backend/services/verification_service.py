"""College-email and ID-document verification (the 'verified' badge)."""
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import BadRequest, Conflict, NotFound
from app.core.timeutils import now_utc
from app.models import IdentityDocument, Media, User
from app.services import notification_service, otp_service, storage_service


def request_college_email(db: Session, user: User, email: str) -> dict:
    kind, value = otp_service.normalize_identifier(email)
    if kind != "email":
        raise BadRequest("A college email address is required", code="invalid_identifier")
    if not any(value.endswith(suffix) for suffix in settings.college_suffixes):
        raise BadRequest(f"Email domain not recognised as an educational institution ({', '.join(settings.college_suffixes)})", code="not_college_email")
    if user.college_email_verified:
        raise Conflict("College email already verified", code="already_verified")
    taken = db.query(User).filter(User.college_email == value, User.college_email_verified.is_(True), User.id != user.id).first()
    if taken:
        raise Conflict("This college email is already verified on another account", code="identifier_taken")
    user.college_email = value
    db.commit()
    return otp_service.request_otp(db, value, "college_email")


def confirm_college_email(db: Session, user: User, email: str, code: str) -> User:
    value = otp_service.verify_otp(db, email, "college_email", code)
    if user.college_email != value:
        raise BadRequest("This email does not match the one you requested verification for", code="email_mismatch")
    user.college_email_verified = True
    db.commit()
    return user


def submit_id_document(db: Session, user: User, doc_type: str, upload) -> IdentityDocument:
    if user.id_verification_status == "verified":
        raise Conflict("Your ID is already verified", code="already_verified")
    pending = db.query(IdentityDocument).filter(IdentityDocument.user_id == user.id, IdentityDocument.status == "pending").first()
    if pending:
        raise Conflict("You already have a document waiting for review", code="review_pending")
    media = storage_service.save_upload(db, user.id, upload, "id_document", None, private=True, allow_pdf=True)
    doc = IdentityDocument(user_id=user.id, doc_type=doc_type, media_id=media.id, status="pending")
    db.add(doc)
    user.id_verification_status = "pending"
    db.commit()
    return doc


def list_documents(db: Session, user_id: int):
    return db.query(IdentityDocument).filter(IdentityDocument.user_id == user_id).order_by(IdentityDocument.id.desc()).all()


def delete_document(db: Session, user: User, doc_id: int) -> None:
    doc = db.query(IdentityDocument).filter(IdentityDocument.id == doc_id, IdentityDocument.user_id == user.id).first()
    if not doc:
        raise NotFound("Document not found")
    media = db.get(Media, doc.media_id)
    db.delete(doc)
    db.flush()
    if media:
        storage_service.delete_media(db, media)
    if user.id_verification_status in ("pending", "rejected") or not db.query(IdentityDocument).filter(IdentityDocument.user_id == user.id, IdentityDocument.status == "approved").count():
        user.id_verification_status = "unverified"
    db.commit()


def review_document(db: Session, admin: User, doc_id: int, approve: bool, reason: str | None) -> IdentityDocument:
    doc = db.get(IdentityDocument, doc_id)
    if not doc:
        raise NotFound("Document not found")
    if doc.status != "pending":
        raise Conflict("This document has already been reviewed", code="already_reviewed")
    user = db.get(User, doc.user_id)
    doc.status = "approved" if approve else "rejected"
    doc.rejection_reason = None if approve else (reason or "Document could not be verified")
    doc.reviewed_by, doc.reviewed_at = admin.id, now_utc()
    user.id_verification_status = "verified" if approve else "rejected"
    notification_service.notify(
        db, user.id, "verification",
        "ID verified" if approve else "ID verification rejected",
        "Your Nestmate verified badge is now active." if approve else (doc.rejection_reason or "Please upload a clearer document."),
        {"document_id": doc.id, "approved": approve},
    )
    db.commit()
    return doc
